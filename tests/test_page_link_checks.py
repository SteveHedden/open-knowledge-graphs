import asyncio
import contextlib
import io
import sys
import unittest
from unittest import mock
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import generate_pages


class HomepageContentTests(unittest.TestCase):
    def test_wiki_missing_link_tooltip_is_not_a_missing_homepage(self):
        body = ('<html><title>MIAPA</title><h1>MIAPA</h1>'
                '<p>Minimum information about a phylogenetic analysis. '
                'Ontology documentation and downloads.</p>'
                '<a class="new" title="Phylotastic I (page does not exist)" '
                'href="/w/index.php?title=Phylotastic_I&amp;redlink=1">Phylotastic I</a></html>')
        self.assertTrue(generate_pages.usable_homepage_content(body, "text/html"))
        missing = body.replace('<h1>MIAPA</h1>', '<h1>This page does not exist</h1>')
        self.assertFalse(generate_pages.usable_homepage_content(missing, "text/html"))

    def test_visible_error_text_remains_rejected(self):
        for message in ('Page not found', '404 not found', 'This page has been removed'):
            body = '<title>' + message + '</title><p>' + 'Try another address. ' * 20 + '</p>'
            self.assertFalse(generate_pages.usable_homepage_content(body, "text/html"))

    def test_valid_turtle_can_mention_parked_domains_and_missing_pages(self):
        body = '''@prefix ex: <https://example.org/> .
# An unrelated service is now a parked domain; its page does not exist.
ex:ontology ex:description "Documentation mentions buy this domain as an example." .
'''
        for content_type, url in (
            ("text/turtle; charset=utf-8", "https://example.org/ontology"),
            ("text/plain", "https://example.org/ontology.ttl"),
        ):
            with self.subTest(content_type=content_type):
                self.assertTrue(generate_pages.usable_homepage_content(body, content_type, url))

    def test_rdf_url_or_content_type_does_not_hide_real_error_pages(self):
        for body in (
            "<html><h1>Buy this domain</h1>" + "Domain parking. " * 20 + "</html>",
            "<html><h1>Page not found</h1>" + "Try another page. " * 20 + "</html>",
        ):
            for content_type in ("text/html", "text/turtle", "text/plain"):
                with self.subTest(content_type=content_type, body=body[:40]):
                    self.assertFalse(generate_pages.usable_homepage_content(
                        body, content_type, "https://example.org/ontology.ttl"))

    def test_ordinary_html_and_empty_responses_keep_existing_behavior(self):
        self.assertTrue(generate_pages.usable_homepage_content(
            "<html>Ontology documentation and download links. " * 10, "text/html"))
        self.assertFalse(generate_pages.usable_homepage_content("", "text/turtle"))


class HomepageExpiryTests(unittest.TestCase):
    def test_expiry_boundary_missing_dates_and_failure_retries(self):
        today = generate_pages.date(2026, 11, 3)
        for status in ("available", "restricted"):
            self.assertFalse(generate_pages.homepage_check_due({"status": status, "checkedAt": "2026-10-28"}, today))
            for stamp in ("2026-10-27", "bad", None, "2026-11-04"):
                self.assertTrue(generate_pages.homepage_check_due({"status": status, "checkedAt": stamp}, today))
        self.assertTrue(generate_pages.homepage_check_due({}, today))
        self.assertFalse(generate_pages.homepage_check_due({"status": "unavailable", "checkedAt": "2026-11-03"}, today))

    def test_full_page_reuse_requires_every_candidate_to_have_fresh_health(self):
        from tempfile import TemporaryDirectory
        import json
        with TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "data").mkdir()
            resource = {"title": "Example ontology", "description": "An ontology for examples", "homepage": "https://example.org/"}
            for dataset, items in (("ontologies", [resource]), ("software", [])):
                (root / "data" / f"{dataset}.json").write_text(json.dumps({"items": items}))
            self.assertFalse(generate_pages.cached_homepages_fresh(root, {}))
            health = {resource["homepage"]: {"status": "available", "checkedAt": generate_pages.datetime.now(generate_pages.timezone.utc).date().isoformat()}}
            self.assertTrue(generate_pages.cached_homepages_fresh(root, health))
            health[resource["homepage"]]["checkedAt"] = "2000-01-01"
            self.assertFalse(generate_pages.cached_homepages_fresh(root, health))


class HomepageHeaderTests(unittest.IsolatedAsyncioTestCase):
    async def test_large_headers_preserve_content_checks_and_bounded_limit(self):
        async def respond(reader, writer):
            request = await reader.readuntil(b"\r\n\r\n")
            path = request.split(b" ")[1]
            size = 70000 if path == b"/oversized" else 12000
            body = b"A substantive classification homepage. " * 20
            if path == b"/soft404":
                body = b"Page not found. " * 20
            elif path == b"/parked":
                body = b"Buy this domain. " * 20
            writer.write(
                b"HTTP/1.1 200 OK\r\nContent-Security-Policy: "
                + b"x" * size
                + b"\r\nContent-Length: " + str(len(body)).encode()
                + b"\r\nConnection: close\r\n\r\n" + body
            )
            await writer.drain()
            writer.close()
            await writer.wait_closed()

        server = await asyncio.start_server(respond, "127.0.0.1", 0)
        async with server:
            port = server.sockets[0].getsockname()[1]
            base = f"http://127.0.0.1:{port}"
            items = [{"homepage": base + path} for path in
                     ("/valid", "/soft404", "/parked", "/oversized")]
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                accepted = await generate_pages.check_links(items)
        self.assertEqual(accepted, {base + "/valid"})
        self.assertIn("Link check failed: " + base + "/oversized", output.getvalue())
        self.assertIn("ClientResponseError", output.getvalue())


class HomepageRetryTests(unittest.IsolatedAsyncioTestCase):
    async def test_transient_failures_retry_but_dead_pages_stay_excluded(self):
        counts = Counter()

        async def respond(reader, writer):
            request = await reader.readuntil(b"\r\n\r\n")
            path = request.split(b" ")[1].decode()
            counts[path] += 1
            status = 200
            if path in ("/rate-recover", "/server-recover") and counts[path] == 1:
                status = 429 if path == "/rate-recover" else 503
            elif path == "/rate-block":
                status = 429
            elif path in ("/challenge", "/known-broken-challenge"):
                status = 202
            elif path == "/forbidden":
                status = 403
            elif path == "/missing":
                status = 404
            elif path == "/server-down":
                status = 503
            body = b"Substantive resource documentation. " * 20
            if path == "/soft404":
                body = b"Page not found. " * 20
            if path == "/slow-recover" and counts[path] == 1:
                await asyncio.sleep(0.08)
            if path == "/timeout":
                await asyncio.sleep(0.2)
            extra = "x-amzn-waf-action: challenge\r\n" if status == 202 else ""
            writer.write(f"HTTP/1.1 {status} Response\r\n{extra}Content-Length: {len(body)}\r\nConnection: close\r\n\r\n".encode() + body)
            try:
                await writer.drain()
            except ConnectionError:
                pass
            finally:
                writer.close()

        server = await asyncio.start_server(respond, "127.0.0.1", 0)
        async with server:
            base = f"http://127.0.0.1:{server.sockets[0].getsockname()[1]}"
            paths = ["/rate-recover", "/server-recover", "/rate-block", "/missing", "/server-down", "/soft404", "/slow-recover", "/timeout", "/challenge", "/known-broken-challenge", "/forbidden"]
            output = io.StringIO()
            with mock.patch.object(generate_pages, "LINK_TIMEOUTS", (0.05, 0.1, 0.15)), contextlib.redirect_stdout(output):
                health = {base + path: {"status": "unavailable"} for path in ("/rate-recover", "/known-broken-challenge")}
                accepted = await generate_pages.check_links([{"homepage": base + p} for p in paths], health)
        self.assertEqual(accepted, {base + p for p in ("/rate-recover", "/server-recover", "/rate-block", "/slow-recover", "/challenge", "/forbidden")})
        self.assertEqual(health[base + "/challenge"]["status"], "restricted")
        self.assertEqual(health[base + "/known-broken-challenge"]["status"], "unavailable")
        self.assertEqual(health[base + "/missing"]["status"], "unavailable")
        self.assertEqual(health[base + "/timeout"]["status"], "unavailable")
        self.assertEqual(health[base + "/rate-block"]["status"], "restricted")
        self.assertEqual(health[base + "/rate-recover"]["status"], "available")
        self.assertEqual(health[base + "/missing"]["checkedAt"], generate_pages.datetime.now(generate_pages.timezone.utc).date().isoformat())
        self.assertIn("checkedAt", health[base + "/rate-recover"])
        self.assertIn("checkedAt", health[base + "/challenge"])
        self.assertEqual(counts["/missing"], 1)
        self.assertEqual(counts["/soft404"], 1)
        self.assertEqual(counts["/rate-block"], 3)
        self.assertEqual(counts["/server-down"], 3)
        self.assertIn("Homepage access restricted: " + base + "/rate-block", output.getvalue())
        self.assertIn("Link check failed: " + base + "/timeout", output.getvalue())


class _Server:
    """Tiny local HTTP server: path -> status; counts requests per path."""

    def __init__(self, statuses):
        self.statuses = statuses
        self.counts = Counter()

    async def __aenter__(self):
        async def respond(reader, writer):
            request = await reader.readuntil(b"\r\n\r\n")
            path = request.split(b" ")[1].decode()
            self.counts[path] += 1
            status = self.statuses.get(path, 200)
            body = b"Substantive resource documentation. " * 20
            writer.write(f"HTTP/1.1 {status} Response\r\nContent-Length: {len(body)}\r\nConnection: close\r\n\r\n".encode() + body)
            try:
                await writer.drain()
            except ConnectionError:
                pass
            finally:
                writer.close()
        self.server = await asyncio.start_server(respond, "127.0.0.1", 0)
        self.base = f"http://127.0.0.1:{self.server.sockets[0].getsockname()[1]}"
        return self

    async def __aexit__(self, *exc):
        self.server.close()
        await self.server.wait_closed()


async def _run_checks(items, health):
    with contextlib.redirect_stdout(io.StringIO()):
        return await generate_pages.check_links(items, health)


class BlockedChallengeTests(unittest.IsolatedAsyncioTestCase):
    async def test_challenge_on_known_failure_records_blocked_and_keeps_history(self):
        today = generate_pages.datetime.now(generate_pages.timezone.utc).date().isoformat()
        async with _Server({"/old": 403}) as server:
            url = server.base + "/old"
            health = {url: {"status": "unavailable", "reason": "HTTP 404", "checkedAt": "2026-11-04"}}
            accepted = await _run_checks([{"homepage": url}], health)
            self.assertEqual(accepted, set())
            finding = health[url]
            self.assertEqual(finding["status"], "unavailable")  # the link stays hidden
            self.assertTrue(finding["blocked"])
            self.assertEqual(finding["checkedAt"], today)
            self.assertIn("blocked", finding["reason"])
            self.assertNotIn("404", finding["reason"])
            self.assertEqual(finding["lastObserved"], {"reason": "HTTP 404", "checkedAt": "2026-11-04"})
            # A second blocked run refreshes the attempt date but keeps the real observation.
            finding["checkedAt"] = "2026-12-01"
            await _run_checks([{"homepage": url}], health)
            self.assertEqual(health[url]["checkedAt"], today)
            self.assertEqual(health[url]["lastObserved"]["reason"], "HTTP 404")

    async def test_unblocked_page_clears_the_blocked_finding(self):
        async with _Server({}) as server:
            url = server.base + "/back"
            health = {url: {"status": "unavailable", "blocked": True, "reason": "blocked by bot challenge (HTTP 403)",
                            "checkedAt": "2026-12-01", "lastObserved": {"reason": "HTTP 404", "checkedAt": "2026-11-04"}}}
            self.assertEqual(await _run_checks([{"homepage": url}], health), {url})
            self.assertEqual(health[url]["status"], "available")
            self.assertNotIn("blocked", health[url])

    async def test_challenge_without_prior_failure_is_still_restricted(self):
        async with _Server({"/walled": 403}) as server:
            url = server.base + "/walled"
            health = {}
            self.assertEqual(await _run_checks([{"homepage": url}], health), {url})
            self.assertEqual(health[url]["status"], "restricted")


class DocumentationFallbackTests(unittest.IsolatedAsyncioTestCase):
    async def test_later_documentation_links_are_tried_when_earlier_ones_fail(self):
        async with _Server({"/gone": 404, "/also-gone": 404}) as server:
            docs = [server.base + p for p in ("/gone", "/also-gone", "/works", "/never-needed")]
            item = {"documentation": docs}
            health = {}
            accepted = await _run_checks([item], health)
            self.assertEqual(accepted, {docs[2]})
            self.assertTrue(generate_pages.item_access_ok(item, accepted))
            self.assertEqual(generate_pages.publication_access_url(item, health), docs[2])
            self.assertEqual(generate_pages.publication_access_url(item), docs[0])
            self.assertEqual(server.counts["/never-needed"], 0)

    async def test_first_working_link_is_the_only_one_requested(self):
        async with _Server({}) as server:
            docs = [server.base + "/first", server.base + "/second"]
            await _run_checks([{"documentation": docs}], {})
            self.assertEqual(server.counts["/second"], 0)

    async def test_all_documentation_links_failing_stays_unavailable(self):
        async with _Server({"/a": 404, "/b": 404}) as server:
            docs = [server.base + "/a", server.base + "/b"]
            item, health = {"documentation": docs}, {}
            self.assertEqual(await _run_checks([item], health), set())
            self.assertFalse(generate_pages.item_access_ok(item, set()))
            self.assertEqual(generate_pages.publication_access_url(item, health), docs[0])


    def test_malformed_documentation_urls_are_skipped_in_any_position(self):
        good = "https://docs.example.org/works"
        for docs in ([good, "https://[bad"], ["https://[bad", good], ["https://[bad"]):
            with self.subTest(docs=docs):
                expected = [good] if good in docs else []
                self.assertEqual(generate_pages.access_url_candidates({"documentation": docs}), expected)
                self.assertEqual(generate_pages.publication_access_url({"documentation": docs}), good if expected else "")
        self.assertEqual(generate_pages.access_url_candidates({"sourceRepo": "https://[bad", "documentation": [good]}), [good])

    async def test_tls_failure_cannot_override_verified_documentation_fallback(self):
        import ssl
        import json
        async with _Server({}) as server:
            first, working = server.base + "/tls", server.base + "/working"
            item = {"title": "Example vocabulary", "description": "A reusable vocabulary with documentation.",
                    "canonicalUrl": "https://openknowledgegraphs.com/resource/example/",
                    "wikidataId": "https://www.wikidata.org/wiki/Q1",
                    "documentation": [first, working]}
            original_get = generate_pages.aiohttp.ClientSession.get
            def fail_tls(session, url, *args, **kwargs):
                if url == first:
                    raise ssl.SSLError("TLS handshake failed")
                return original_get(session, url, *args, **kwargs)
            for prior in (None, {"status": "available", "checkedAt": "2026-12-01"},
                          {"status": "unavailable", "reason": "HTTP 404", "checkedAt": "2026-12-01"}):
                with self.subTest(prior=prior):
                    health = {first: dict(prior)} if prior else {}
                    with mock.patch.object(generate_pages.aiohttp.ClientSession, "get", fail_tls):
                        accepted = await _run_checks([item], health)
                    self.assertEqual(accepted, {working})
                    self.assertTrue(generate_pages.item_access_ok(item, accepted))
                    self.assertEqual(generate_pages.publication_access_url(item, health), working)
                    display = generate_pages.page_display_item(item, health)
                    self.assertEqual(json.loads(generate_pages.make_json_ld(display, "resource"))["url"], working)
                    self.assertIn("verificationError", health[first])
                    self.assertTrue(generate_pages.homepage_check_due(health[first]))
                    if prior:
                        for key, value in prior.items():
                            self.assertEqual(health[first][key], value)
                    else:
                        self.assertNotEqual(health[first]["status"], "unavailable")
                    # The next successful check restores first-link preference.
                    self.assertEqual(await _run_checks([item], health), {first})
                    self.assertEqual(generate_pages.publication_access_url(item, health), first)
                    self.assertNotIn("verificationError", health[first])
                    self.assertNotIn("lastAttempted", health[first])

    def test_homepage_and_repository_keep_precedence_over_documentation(self):
        docs = ["https://docs.example.org/a", "https://docs.example.org/b"]
        health = {"https://repo.example.org/x": {"status": "unavailable"}}
        self.assertEqual(generate_pages.access_url_candidates({"homepage": "https://h.example.org/", "documentation": docs}), ["https://h.example.org/"])
        repo_item = {"sourceRepo": "https://repo.example.org/x", "documentation": docs}
        self.assertEqual(generate_pages.access_url_candidates(repo_item), ["https://repo.example.org/x"])
        self.assertEqual(generate_pages.publication_access_url(repo_item, health), "https://repo.example.org/x")
        self.assertEqual(generate_pages.access_url_candidates({"documentation": ["ftp://x/y", "not a url", docs[1], docs[1]]}), [docs[1]])


class UnrelatedContentTests(unittest.IsolatedAsyncioTestCase):
    async def test_reviewed_unrelated_content_is_not_cleared_by_a_successful_response(self):
        async with _Server({}) as server:
            url = server.base + "/squatted"
            finding = {"status": "unavailable", "reason": generate_pages.UNRELATED_CONTENT, "checkedAt": "2026-12-09"}
            health = {url: dict(finding)}
            accepted = await _run_checks([{"homepage": url}], health)
            self.assertEqual(accepted, set())
            self.assertEqual(health[url], finding)
            self.assertEqual(server.counts["/squatted"], 0)

    def test_reviewed_exceptions_cover_the_known_squatted_domains(self):
        import json
        reviewed = json.loads((Path(__file__).resolve().parents[1] / "validation/homepage-health.json").read_text())
        for url in ("http://www.clo-ontology.org", "http://titandb.io"):
            self.assertEqual(reviewed[url]["status"], "unavailable")
            self.assertTrue(generate_pages.is_unrelated_content(reviewed[url]))

    def test_alternative_official_website_statement_is_hidden_when_unavailable(self):
        def statement(url):
            return {"label": url, "property": "http://www.wikidata.org/entity/P856", "propertyLabel": "official website",
                    "qualifiers": [], "rank": "http://wikiba.se/ontology#NormalRank",
                    "statement": "http://www.wikidata.org/entity/statement/Q1-X", "value": {"type": "uri", "value": url}}
        item = {"homepage": "http://good.example.org/", "unavailableUrls": ["http://titandb.io"],
                "detailStatements": [statement("http://good.example.org/"), statement("http://titandb.io")]}
        self.assertEqual(generate_pages.statement_urls(item), {"http://good.example.org/", "http://titandb.io"})
        self.assertEqual(generate_pages.unavailable_homepages(item), {"http://titandb.io"})
        import detail_metadata
        html = detail_metadata.render(item["detailStatements"], unavailable_urls=generate_pages.unavailable_homepages(item))
        self.assertIn("http://titandb.io (unavailable)", html)
        self.assertNotIn('href="http://titandb.io"', html)
        self.assertIn('href="http://good.example.org/"', html)


if __name__ == "__main__":
    unittest.main()
