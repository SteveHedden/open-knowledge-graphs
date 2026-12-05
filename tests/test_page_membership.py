import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"

import sys

sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(ROOT / "jobs" / "scripts"))

import generate_pages  # noqa: E402
import validate_catalog  # noqa: E402
from catalog_mentions import add_catalog_mentions, load_match_index  # noqa: E402


def item(qid, slug, homepage, *, description="A complete catalog resource for testing."):
    return {
        "canonicalUrl": f"https://openknowledgegraphs.com/resource/{slug}/",
        "title": slug.replace("-", " ").title(),
        "description": description,
        "homepage": homepage,
        "wikidataId": f"https://www.wikidata.org/wiki/{qid}",
        "types": ["ControlledVocabulary"],
    }


def software_item(qid, slug, title, homepage, *, description=None):
    return {
        "canonicalUrl": f"https://openknowledgegraphs.com/software/{slug}/",
        "title": title,
        "description": description or f"{title} is graph software with a complete test description.",
        "homepage": homepage,
        "wikidataId": f"https://www.wikidata.org/wiki/{qid}",
        "types": ["Software"],
        "softwareType": "Graph Database",
        "aliases": [],
    }


def write_json(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")


class PageMembershipBaselineTests(unittest.TestCase):
    def test_detail_tags_link_only_to_generated_catalog_pages(self):
        rdf = "https://openknowledgegraphs.com/resource/rdf/"
        absent = "https://openknowledgegraphs.com/software/absent/"
        record = {"sharedTags": {
            "tools": [
                {"label": "RDF", "catalogPages": [rdf], "evidence": {"phrase": "private evidence"}},
                {"label": "Absent", "catalogPages": [absent]},
                {"label": "Uncataloged", "catalogPages": []},
            ],
            "activities": [{"label": "Graph reasoning", "catalogPages": [rdf]}],
        }}
        record.update(item("Q1", "example", "https://example.test"))
        rendered = generate_pages.make_page(record, "resource", "example", page_urls={rdf})
        self.assertNotIn('aria-label="Related tools and resources"', rendered)
        for hidden in ("Absent", "Uncataloged", "Graph reasoning", "private evidence", "<details", "/tags/"):
            self.assertNotIn(hidden, rendered)

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.candidate = self.root / "candidate"
        self.baseline = self.root / "baseline"
        (self.candidate / "data").mkdir(parents=True)
        (self.candidate / "site").mkdir()
        self.coverage_policy = self.candidate / "coverage-policy.json"
        write_json(
            self.coverage_policy,
            {
                "maximumEmptyShare": 1.0,
                "maximumUnreviewedCoverageDecline": 1.0,
                "acceptedDeclines": [],
                "acceptedShortfalls": [],
            },
        )

    def tearDown(self):
        self.temporary.cleanup()

    def write_candidate(self, resources):
        write_json(self.candidate / "data/ontologies.json", {"items": resources})
        write_json(self.candidate / "data/software.json", {"items": []})

    def write_baseline(self, resources, registry):
        write_json(self.baseline / "data/ontologies.json", {"items": resources})
        write_json(self.baseline / "data/software.json", {"items": []})
        write_json(
            self.baseline / "data/page_qids.json",
            {"resource": registry, "software": {}},
        )

    def run_generator(self, *arguments, good_urls=()):
        async def fake_check_links(_items, health=None):
            return set(good_urls)

        with (
            mock.patch.object(generate_pages, "DATA_DIR", str(self.candidate / "data")),
            mock.patch.object(generate_pages, "SITE_DIR", str(self.candidate / "site")),
            mock.patch.object(generate_pages, "COVERAGE_POLICY_PATH", self.coverage_policy),
            mock.patch.object(
                generate_pages,
                "RELATED_DIAGNOSTICS_PATH",
                self.candidate / "related-resources.json",
            ),
            mock.patch.object(generate_pages, "check_links", side_effect=fake_check_links) as checker,
        ):
            generate_pages.main(list(arguments))
        return checker

    def page_registry(self):
        return json.loads(
            (self.candidate / "data/page_qids.json").read_text(encoding="utf-8")
        )

    def test_merged_identity_redirect_waits_for_catalog_refresh(self):
        target = item("Q1", "retained", "https://example.test/stato")
        source = item("Q2", "duplicate", "https://example.test/stato")
        row = {"dataset":"resource", "qid":"Q1", "fromQid":"Q2",
               "from":"duplicate", "to":"retained"}
        write_json(self.candidate / "validation/uri-migrations.json", [row])
        write_json(self.candidate / "data/uri_registry.json",
                   {"resource":{"Q1":"retained", "Q2":"duplicate"}, "software":{}})
        self.write_candidate([target, source])
        self.run_generator(good_urls=[target["homepage"]])
        old_page = self.candidate / "site/resource/duplicate/index.html"
        self.assertNotIn('http-equiv="refresh"', old_page.read_text())
        self.assertEqual(len(self.page_registry()["resource"]), 2)
        self.write_candidate([target])
        self.run_generator(good_urls=[target["homepage"]])
        self.assertEqual(self.page_registry()["resource"], {"Q1":"retained"})
        self.assertIn('http-equiv="refresh"', old_page.read_text())
        self.assertIn('https://openknowledgegraphs.com/resource/retained/', old_page.read_text())
        self.assertNotIn('/resource/duplicate/', (self.candidate / "site/sitemap.xml").read_text())

    def test_verified_repository_or_documentation_generates_page_without_homepage(self):
        for field, value in (("sourceRepo", "https://github.com/example/ontology"),
                             ("documentation", ["https://example.test/docs"])):
            with self.subTest(field=field):
                record = item("Q1", "no-homepage", "")
                del record["homepage"]
                record[field] = value
                url = value[0] if isinstance(value, list) else value
                self.write_candidate([record])
                self.run_generator(good_urls=[url])
                self.assertEqual(self.page_registry()["resource"], {"Q1": "no-homepage"})
                rendered = (self.candidate / "site/resource/no-homepage/index.html").read_text()
                self.assertIn(url, rendered)
                self.assertNotIn('data-link-type="homepage"', rendered)
                self.assertNotIn("homepage", record)

    def test_unverified_fallback_does_not_generate_page(self):
        record = item("Q1", "unverified", "")
        record["sourceRepo"] = "https://example.test/repository"
        self.write_candidate([record])
        self.run_generator()
        self.assertEqual(self.page_registry()["resource"], {})

    def test_changed_fallback_requires_reverification(self):
        record = item("Q1", "repository", "")
        record["sourceRepo"] = "https://example.test/old"
        self.write_baseline([record], {"Q1": "repository"})
        membership = generate_pages.load_verified_page_membership(self.baseline)
        unchanged, pending = generate_pages.split_membership_candidates([("resource", record)], membership)
        self.assertEqual(unchanged, {("resource", "Q1")})
        changed = {**record, "sourceRepo": "https://example.test/new"}
        unchanged, pending = generate_pages.split_membership_candidates([("resource", changed)], membership)
        self.assertEqual(unchanged, set())
        self.assertEqual(pending, [changed])

    def test_homepage_precedes_fallback_and_invalid_fallbacks_are_rejected(self):
        record = item("Q1", "priority", "https://example.test/home")
        record["sourceRepo"] = "https://example.test/repo"
        self.assertEqual(generate_pages.publication_access_url(record), record["homepage"])
        record.update(homepage="", sourceRepo="javascript:alert(1)", documentation=["relative/path"])
        self.assertFalse(generate_pages.passes_content_filter(record))

    def test_unavailable_baseline_link_is_retried_and_hidden_without_losing_page(self):
        record = item("Q1", "existing", "https://example.test/broken")
        self.write_candidate([record])
        self.write_baseline([record], {"Q1": "existing"})
        registry = self.baseline / "data/page_qids.json"
        data = json.loads(registry.read_text())
        data["homepageHealth"] = {record["homepage"]: {"status": "unavailable"}}
        write_json(registry, data)
        checker = self.run_generator("--membership-baseline", str(self.baseline))
        self.assertEqual(len(checker.call_args.args[0]), 1)
        self.assertEqual(self.page_registry()["resource"], {"Q1": "existing"})
        self.assertEqual(self.page_registry()["homepageHealth"][record["homepage"]]["status"], "unavailable")
        rendered = (self.candidate / "site/resource/existing/index.html").read_text()
        self.assertNotIn('href="https://example.test/broken"', rendered)
        self.assertIn(record["wikidataId"], rendered)

    def test_reviewed_uri_migration_generates_only_one_canonical_page(self):
        resource = item("Q123", "new-name", "https://example.test/resource")
        self.write_candidate([resource])
        row = {"dataset": "resource", "qid": "Q123", "from": "old-name", "to": "new-name"}
        write_json(self.candidate / "validation/uri-migrations.json", [row])
        write_json(self.candidate / "data/uri_registry.json",
                   {"resource": {"Q123": "new-name"}, "software": {}})
        self.run_generator(good_urls=[resource["homepage"]])
        self.assertEqual(self.page_registry()["resource"], {"Q123": "new-name"})
        old = (self.candidate / "site/resource/old-name/index.html").read_text()
        self.assertIn('http-equiv="refresh"', old)
        sitemap = (self.candidate / "site/sitemap.xml").read_text()
        self.assertIn("/resource/new-name/", sitemap)
        self.assertNotIn("/resource/old-name/", sitemap)
        report = validate_catalog.ValidationReport()
        validate_catalog.validate_page_contracts(
            self.candidate, {"resource": {"items": [resource]}, "software": {"items": []}},
            None, report, [row])
        self.assertFalse(report.errors, report.errors)

    def test_unchanged_verified_page_survives_failed_checks_for_new_candidates(self):
        stable = item("Q1", "stable", "https://example.test/stable")
        new = item("Q2", "new", "https://example.test/new")
        self.write_baseline([stable], {"Q1": "stable"})
        self.write_candidate([stable, new])

        checker = self.run_generator(
            "--membership-baseline",
            str(self.baseline),
            good_urls=(),
        )

        self.assertEqual(self.page_registry()["resource"], {"Q1": "stable"})
        self.assertTrue((self.candidate / "site/resource/stable/index.html").is_file())
        checked_items = checker.call_args.args[0]
        self.assertEqual({entry["wikidataId"] for entry in checked_items}, {new["wikidataId"], stable["wikidataId"]})

    def test_removed_or_ineligible_baseline_records_disappear(self):
        stable = item("Q1", "stable", "https://example.test/stable")
        removed = item("Q2", "removed", "https://example.test/removed")
        ineligible = item(
            "Q3",
            "ineligible",
            "https://example.test/ineligible",
            description="ontology",
        )
        self.write_baseline(
            [stable, removed, {**ineligible, "description": "Previously eligible description."}],
            {"Q1": "stable", "Q2": "removed", "Q3": "ineligible"},
        )
        self.write_candidate([stable, ineligible])
        stale_page = self.candidate / "site/resource/removed/index.html"
        stale_page.parent.mkdir(parents=True)
        stale_page.write_text("stale", encoding="utf-8")

        self.run_generator(
            "--membership-baseline",
            str(self.baseline),
            "--skip-link-check",
        )

        self.assertEqual(self.page_registry()["resource"], {"Q1": "stable"})
        self.assertFalse(stale_page.exists())
        self.assertFalse((self.candidate / "site/resource/ineligible/index.html").exists())

    def test_new_and_homepage_changed_candidates_require_successful_verification(self):
        former = item("Q1", "changed", "https://example.test/old")
        changed = item("Q1", "changed", "https://example.test/new-homepage")
        new = item("Q2", "new", "https://example.test/new")
        self.write_baseline([former], {"Q1": "changed"})
        self.write_candidate([changed, new])

        self.run_generator(
            "--membership-baseline",
            str(self.baseline),
            good_urls={new["homepage"]},
        )

        self.assertEqual(self.page_registry()["resource"], {"Q2": "new"})

    def test_baseline_skip_mode_admits_only_unchanged_verified_pages(self):
        stable = item("Q1", "stable", "https://example.test/stable")
        former = item("Q2", "changed", "https://example.test/old")
        changed = item("Q2", "changed", "https://example.test/changed")
        new = item("Q3", "new", "https://example.test/new")
        self.write_baseline([stable, former], {"Q1": "stable", "Q2": "changed"})
        self.write_candidate([stable, changed, new])

        checker = self.run_generator(
            "--membership-baseline",
            str(self.baseline),
            "--skip-link-check",
        )

        self.assertEqual(self.page_registry()["resource"], {"Q1": "stable"})
        checker.assert_not_called()

    def test_legacy_skip_mode_without_baseline_still_admits_all_candidates(self):
        first = item("Q1", "first", "https://example.test/first")
        second = item("Q2", "second", "https://example.test/second")
        self.write_candidate([first, second])

        checker = self.run_generator("--skip-link-check")

        self.assertEqual(
            self.page_registry()["resource"],
            {"Q1": "first", "Q2": "second"},
        )
        checker.assert_not_called()

    def test_task46_page_admission_gates_enable_linked_mentions(self):
        anzo = software_item(
            "Q124653370", "anzograph", "AnzoGraph",
            "https://docs.cambridgesemantics.com/anzograph/",
        )
        neptune = software_item(
            "Q48843359", "amazon-neptune", "Amazon Neptune",
            "https://aws.amazon.com/neptune/",
        )
        write_json(self.candidate / "data/ontologies.json", {"items": []})
        write_json(
            self.candidate / "data/software.json",
            {"items": [anzo, neptune]},
        )
        policy_path = self.candidate / "catalog-mention-policy.json"
        write_json(policy_path, {
            "schemaVersion": 1,
            "shortAcronymAllowlist": [],
            "denylist": [],
            "reviewedAliases": {},
            "disambiguationOverrides": {},
            "pageGatedAliases": {
                "AWS Neptune": {"dataset": "software", "qid": "Q48843359"},
                "Neptune": {"dataset": "software", "qid": "Q48843359"},
            },
            "contextRequiredAliases": ["Neptune"],
            "employerGuardAliases": [],
            "exactCaseVariants": {
                "AWS Neptune": ["AWS Neptune"],
                "Neptune": ["Neptune"],
            },
        })

        rejected_checker = self.run_generator(good_urls=set())
        self.assertEqual(self.page_registry()["software"], {})
        self.assertFalse((self.candidate / "site/software/anzograph/index.html").exists())
        self.assertFalse((self.candidate / "site/software/amazon-neptune/index.html").exists())
        rejected_index = load_match_index(self.candidate, policy_path)
        record = {
            "id": "generated-pages", "title": "Engineer",
            "description": "Use AnzoGraph and Amazon Neptune as graph database tools.",
        }
        self.assertEqual(
            add_catalog_mentions([record], rejected_index)[0]["catalogMentions"],
            [],
        )
        rejected_qids = {
            entry["wikidataId"].rsplit("/", 1)[-1]
            for entry in rejected_checker.call_args.args[0]
        }
        self.assertEqual(rejected_qids, {"Q124653370", "Q48843359"})

        checker = self.run_generator(
            good_urls={anzo["homepage"], neptune["homepage"]},
        )
        self.assertEqual(
            self.page_registry()["software"],
            {"Q124653370": "anzograph", "Q48843359": "amazon-neptune"},
        )
        checked_qids = {
            entry["wikidataId"].rsplit("/", 1)[-1]
            for entry in checker.call_args.args[0]
        }
        self.assertEqual(checked_qids, {"Q124653370", "Q48843359"})
        self.assertTrue((self.candidate / "site/software/anzograph/index.html").is_file())
        self.assertTrue((self.candidate / "site/software/amazon-neptune/index.html").is_file())

        report = validate_catalog.ValidationReport()
        validate_catalog.validate_page_contracts(
            self.candidate,
            {"resource": {"items": []}, "software": {"items": [anzo, neptune]}},
            None,
            report,
        )
        self.assertTrue(report.conforms, validate_catalog.render_report(report))

        match_index = load_match_index(self.candidate, policy_path)
        enriched = add_catalog_mentions([record], match_index)[0]
        self.assertEqual(
            [mention["qid"] for mention in enriched["catalogMentions"]],
            ["Q124653370", "Q48843359"],
        )


if __name__ == "__main__":
    unittest.main()
