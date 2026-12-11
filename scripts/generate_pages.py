#!/usr/bin/env python3
"""Generate individual HTML pages for page-worthy catalog items.

Criteria: English label + meaningful description + usable/access-restricted homepage, repository or documentation,
or an explicitly reviewed historical-resource exception.
Outputs pages to site/ontology/{slug}/ and site/software/{slug}/.
Also generates sitemap.xml and a QID-to-slug mapping for the frontend.
"""

import asyncio
import argparse
import detail_metadata
from historical_resources import historical_record
import json
import os
import re
import html
import hashlib
from html.parser import HTMLParser
import shutil
import ssl
import urllib.parse
from datetime import date, datetime, timezone
from pathlib import Path

import aiohttp
from rdflib import Graph

from semantic_config import (
    CATEGORIES_VOCAB_PATH,
    SOFTWARE_TYPES_VOCAB_PATH,
    load_controlled_vocabulary,
)
from recommendation_coverage import (
    RecommendationCoverageError,
    append_diagnostics,
    baseline_generation_id,
    baseline_survivors,
    coverage_by_catalog,
    evaluate_coverage,
    load_policy,
    qualifying_reasons_by_catalog,
)

from uri_migrations import active_redirects, load_migrations, write_redirects

ROOT_DIR = Path(
    os.environ.get("OKG_CATALOG_ROOT", Path(__file__).resolve().parent.parent)
).resolve()
SITE_DIR = str(ROOT_DIR / "site")
DATA_DIR = str(ROOT_DIR / "data")
BASE_URL = "https://openknowledgegraphs.com"
COVERAGE_POLICY_PATH = ROOT_DIR / "validation" / "recommendation-coverage-policy.json"
RELATED_DIAGNOSTICS_PATH = Path(
    os.environ.get("OKG_RELATED_DIAGNOSTICS_PATH", ROOT_DIR / "build" / "related-resources.json")
).resolve()

GENERIC_DESCRIPTIONS = {
    "ontology", "wikimedia glossary list article", "wikimedia list article",
    "ontology part of obofoundry", "glossary", "controlled vocabulary",
    "taxonomy", "vocabulary", "thesaurus", "classification scheme",
    "terminology", "nomenclature",
}

CATEGORY_SLUGS = {
    concept.label: concept.slug
    for concept in load_controlled_vocabulary(CATEGORIES_VOCAB_PATH).concepts
}

SOFTWARE_TYPE_SLUGS = {
    concept.label: concept.slug
    for concept in load_controlled_vocabulary(SOFTWARE_TYPES_VOCAB_PATH).concepts
}

PARKED_SIGNALS = [
    "buy this domain", "domain for sale", "this domain is for sale",
    "domain parking", "parked domain", "sedoparking", "hugedomains",
]

SOFT_404_SIGNALS = [
    "page not found", "404 not found", "not found</",
    "page doesn't exist", "page does not exist",
    "this page has been removed", "the page has been removed",
    "error 404",
]


# --- Quality filters ---

def access_url_candidates(item):
    """Ordered access URLs for an item: the homepage, else the source repository,
    else every valid documentation URL in recorded order."""
    homepage = (item.get("homepage") or "").strip()
    if homepage:
        return [homepage]
    documentation = item.get("documentation") or []
    if isinstance(documentation, str):
        documentation = [documentation]

    def valid(value):
        if not isinstance(value, str):
            return ""
        url = value.strip()
        try:
            parsed = urllib.parse.urlparse(url)
        except ValueError:
            return ""
        return url if parsed.scheme in {"http", "https"} and parsed.netloc else ""

    repository = valid(item.get("sourceRepo"))
    if repository:
        return [repository]  # A recorded repository keeps precedence over documentation.
    candidates = []
    for value in documentation:
        url = valid(value)
        if url and url not in candidates:
            candidates.append(url)
    return candidates


def publication_access_url(item, health=None):
    """Select an access URL without changing the imported homepage metadata.

    A supplied homepage keeps precedence (including its existing health policy).
    Repository/documentation fallbacks only apply when no homepage is recorded.
    Several documentation links are tried in order; with `health`, prefer the
    first successfully checked or access-restricted URL. Unknown or inconclusive
    URLs are only fallbacks when none has passed verification.
    Downloads are not checked here: the content verifier expects readable pages.
    """
    candidates = access_url_candidates(item)
    if health:
        for url in candidates:
            finding = health.get(url, {})
            if finding.get("status") in ("available", "restricted") and not finding.get("verificationError"):
                return url
        for url in candidates:
            if health.get(url, {}).get("status") != "unavailable":
                return url
    return candidates[0] if candidates else ""


def item_access_ok(item, good_urls):
    return any(url in good_urls for url in access_url_candidates(item))


def statement_urls(item):
    """Official-website (P856) statement values, which the detail page can link."""
    return {
        entry["value"]["value"]
        for entry in item.get("detailStatements", [])
        if entry.get("property", "").endswith("/P856") and entry.get("value", {}).get("type") == "uri"
    }


def page_display_item(item, health):
    """The item as its detail page shows it: link visibility applied from `health`.

    Shared by page generation and the committed-page regression test, so both
    render the same page.
    """
    display_item = item
    if health.get((item.get("homepage") or "").strip(), {}).get("status") == "unavailable":
        display_item = {**display_item, "homepageUnavailable": True}
    hidden = sorted(url for url in statement_urls(item) if health.get(url, {}).get("status") == "unavailable")
    if hidden:
        display_item = {**display_item, "unavailableUrls": hidden}
    if not item.get("homepage"):
        display_item = {**display_item, "accessUrl": publication_access_url(item, health)}
    return display_item


def passes_content_filter(item):
    """Label + meaningful description + access URL or reviewed historical evidence."""
    title = (item.get("title") or "").strip()
    if not title or re.fullmatch(r"Q[0-9]+", title):
        return False
    desc = (item.get("description") or "").strip().lower()
    if not desc or desc in GENERIC_DESCRIPTIONS or len(desc) < 15:
        return False
    if not publication_access_url(item) and not historical_record(item):
        return False
    return True


class _HomepageText(HTMLParser):
    """Read page text without treating link attributes as page-level errors."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.hidden = 0

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style"}:
            self.hidden += 1

    def handle_endtag(self, tag):
        if tag in {"script", "style"} and self.hidden:
            self.hidden -= 1

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


def usable_homepage_content(body, content_type="", url=""):
    """Recognize RDF documents before applying heuristic web-page error checks."""
    if len(body) < 100:
        return False
    media_type = content_type.partition(";")[0].strip().lower()
    suffix = Path(urllib.parse.urlsplit(url).path).suffix.lower()
    rdf_format = {
        "text/turtle": "turtle", "application/x-turtle": "turtle",
        "text/n3": "n3", "application/n-triples": "nt",
    }.get(media_type)
    if not rdf_format and media_type in ("", "text/plain", "application/octet-stream"):
        rdf_format = {".ttl": "turtle", ".n3": "n3", ".nt": "nt"}.get(suffix)
    if rdf_format:
        try:
            # Parse supplied bytes only; never dereference RDF identifiers.
            if len(Graph().parse(data=body, format=rdf_format, publicID=url)):
                return True
        except Exception:
            pass
    lowered = body.lower()
    if any(signal in lowered for signal in PARKED_SIGNALS):
        return False
    # Missing-page tooltips on unrelated wiki links do not describe this page.
    # Keep raw markup for parked-domain checks (including parking host names).
    page = _HomepageText()
    page.feed(body)
    visible = " ".join(page.parts).lower()
    signals = [signal for signal in SOFT_404_SIGNALS if signal != "not found</"]
    missing = any(signal in visible for signal in signals) or any(
        part.lower().endswith("not found") for part in page.parts
    )
    return not (len(body) < 50000 and missing)


LINK_TIMEOUTS = (12, 25, 40)
RETRYABLE_HTTP = {408, 425, 429, 500, 502, 503, 504}


HOMEPAGE_CHECK_MAX_AGE_DAYS = 7

# A reviewed finding that a URL answers, but no longer as the resource's own site
# (for example a squatted domain). A successful HTTP response cannot clear it.
UNRELATED_CONTENT = "unrelated content"


def is_unrelated_content(finding):
    return (finding or {}).get("reason") == UNRELATED_CONTENT


def blocked_finding(prior, reason, today):
    """Record a bot challenge on a URL already marked unavailable.

    The link stays hidden. The challenge and the date of this attempt become the
    current finding; the earlier observation is kept as `lastObserved`.
    """
    finding = {"status": "unavailable", "blocked": True,
               "reason": f"blocked by bot challenge ({reason})", "checkedAt": today}
    earlier = prior.get("lastObserved") if prior.get("blocked") else {
        key: prior[key] for key in ("reason", "checkedAt") if prior.get(key)}
    if earlier:
        finding["lastObserved"] = earlier
    return finding


def homepage_check_due(finding, today=None):
    """Expire successes weekly and back off repeated, observed failures."""
    today = today or datetime.now(timezone.utc).date()
    if is_unrelated_content(finding):
        return False  # Only an explicit review can overturn this finding.
    if finding.get("verificationError") or finding.get("status") not in ("available", "restricted", "unavailable"):
        return True
    try:
        checked = date.fromisoformat(finding.get("checkedAt", ""))
    except (TypeError, ValueError):
        return True
    interval = HOMEPAGE_CHECK_MAX_AGE_DAYS
    if finding.get('status') == 'unavailable':
        failures = finding.get('consecutiveFailures', 1)
        failures = failures if isinstance(failures, int) and failures > 0 else 1
        interval *= 2 ** min(failures - 1, 2)
    return not 0 <= (today - checked).days < interval


def cached_homepages_fresh(root, health):
    for dataset in ("ontologies", "software"):
        for item in _read_json(root / "data" / f"{dataset}.json")["items"]:
            if passes_content_filter(item) and not historical_record(item) and homepage_check_due(
                health.get(publication_access_url(item), {})
            ):
                return False
    return True


def admission_check_due(item, health):
    """Backoff cannot admit a page: it only postpones a known failed URL."""
    if historical_record(item):
        return False
    urls = access_url_candidates(item)
    return not (len(urls) == 1 and health.get(urls[0], {}).get('status') == 'unavailable'
                and not homepage_check_due(health[urls[0]]))


def membership_projection_needed(current, destination, assembled=False):
    return not assembled or any(current.get(kind, {}) != destination[kind]
                                for kind in ('resource', 'software'))


async def check_links(items, health=None):
    """Check selected access URLs; distinguish restrictions from broken links."""
    health = health if health is not None else {}
    chains = [access_url_candidates(i) for i in items if not historical_record(i)]
    chains = [chain for chain in chains if chain]
    print(f"  Checking {len({chain[0] for chain in chains})} URLs...")
    semaphore = asyncio.Semaphore(20)

    async def check(session, url):
        reason = "unverified"
        if is_unrelated_content(health.get(url)):
            print(f"    Reviewed as unrelated content, not requested: {url}")
            return None
        for attempt, timeout in enumerate(LINK_TIMEOUTS):
            delay = 2 ** attempt
            last = attempt == len(LINK_TIMEOUTS) - 1
            try:
                async with semaphore:
                    async with session.get(
                        url, timeout=aiohttp.ClientTimeout(total=timeout),
                        allow_redirects=True, ssl=False
                    ) as resp:
                        status = resp.status
                        reason = f"HTTP {status}"
                        if status == 403 or (status == 429 and last) or (
                            status == 202 and resp.headers.get("x-amzn-waf-action") == "challenge"
                        ):
                            # A known failure may sit behind the challenge: keep the link
                            # hidden, but record the challenge and today's attempt.
                            today = datetime.now(timezone.utc).date().isoformat()
                            if health.get(url, {}).get("status") == "unavailable":
                                health[url] = blocked_finding(health[url], reason, today)
                                print(f"    Homepage blocked by challenge: {url} ({reason}); link stays hidden")
                                return None
                            health[url] = {"status": "restricted", "checkedAt": today}
                            print(f"    Homepage access restricted: {url} ({reason}); retaining catalog page eligibility")
                            return url
                        if status in RETRYABLE_HTTP:
                            # Bound Retry-After waits so a remote server cannot stall publication.
                            retry_after = resp.headers.get("Retry-After", "")
                            if retry_after.isdigit():
                                delay = min(15, max(delay, int(retry_after)))
                        elif status >= 400:
                            break
                        else:
                            body = await resp.text(encoding="utf-8", errors="ignore")
                            if usable_homepage_content(body, resp.headers.get("Content-Type", ""), str(resp.url)):
                                health[url] = {"status": "available", "checkedAt": datetime.now(timezone.utc).date().isoformat()}
                                return url
                            reason = "empty, parked, or error-page content"
                            break
            except (asyncio.TimeoutError, aiohttp.ClientConnectionError, aiohttp.ClientPayloadError) as exc:
                reason = f"{type(exc).__name__}: {str(exc)[:200]}"
            except Exception as exc:
                reason = f"{type(exc).__name__}: {str(exc)[:200]}"
                break
            if not last:
                print(f"    Retrying homepage: {url} ({reason}; attempt {attempt + 2})")
                await asyncio.sleep(delay)
        # TLS/client protocol errors do not prove a browser link is broken.
        if "SSL" not in reason and "Certificate" not in reason:
            prior_failures = health.get(url, {}).get('consecutiveFailures', 0)
            prior_failures = prior_failures if isinstance(prior_failures, int) and prior_failures > 0 else 0
            health[url] = {"status": "unavailable", "reason": reason, "checkedAt": datetime.now(timezone.utc).date().isoformat(),
                           "consecutiveFailures": min(prior_failures + 1, 3)}
        else:
            # Preserve the last availability observation, but do not let an old
            # success outrank a fallback that actually passed this check.
            health[url] = {**health.get(url, {"status": "unverified"}),
                           "verificationError": reason,
                           "lastAttempted": datetime.now(timezone.utc).date().isoformat()}
        print(f"    Link check failed: {url} ({reason})")
        return None

    headers = {"User-Agent": "OKG-LinkChecker/1.0 (https://openknowledgegraphs.com)"}
    # Limit requests to the same host; allow WHO's large CSP header.
    connector = aiohttp.TCPConnector(limit_per_host=2)
    async with aiohttp.ClientSession(headers=headers, max_field_size=65536, connector=connector) as session:
        good = set()
        tried = set()
        # Documentation fallbacks: try the next link only while the earlier ones failed.
        for position in range(max(map(len, chains), default=0)):
            round_urls = sorted({chain[position] for chain in chains
                                 if len(chain) > position
                                 and not any(url in good for url in chain[:position])} - tried)
            if not round_urls:
                continue
            tried.update(round_urls)
            results = await asyncio.gather(*[check(session, url) for url in round_urls])
            good.update(url for url in results if url is not None)
    print(f"  {len(good)}/{len(tried)} URLs OK or access-restricted")
    return good


# --- HTML generation ---

def extract_qid(wikidata_url):
    return wikidata_url.split("/")[-1] if wikidata_url else ""


def slug_from_canonical_url(url, dataset):
    """Extract the slug fetch_data.py already assigned for this item, e.g.
    https://openknowledgegraphs.com/software/foops/ -> "foops". Returns None
    if the URL is missing or doesn't match this dataset's path prefix.
    """
    prefix = f"{BASE_URL}/{dataset}/"
    if not url or not url.startswith(prefix):
        return None
    return url[len(prefix):].rstrip("/") or None


def esc(text):
    return html.escape(text or "", quote=True)


def is_non_empty_string(value):
    return isinstance(value, str) and bool(value.strip())


def is_acronym_like(text):
    """Short, mostly-uppercase strings (e.g. "SKOS") read as real acronyms."""
    letters = [c for c in text if c.isalpha()]
    if not letters or len(text) > 10:
        return False
    upper_count = sum(1 for c in letters if c.isupper())
    return upper_count / len(letters) >= 0.6


def jobs_search_query(item):
    """Pick the best single search term for the Jobs tab's token-AND search.

    Prefers a short, acronym-looking candidate (from the title or its aliases)
    over a longer descriptive one -- e.g. "SKOS" over "Simple Knowledge
    Organization System" -- since a multi-word title over-filters the Jobs
    tab's token-AND search to zero results. Some Wikidata items already carry
    the acronym as their canonical title (SKOS itself is one), so the title
    is included in the candidate pool rather than assumed to always be the
    long form.
    """
    title = item.get("title", "") or ""
    aliases = item.get("aliases", []) or []
    candidates = [c for c in [title, *aliases] if is_non_empty_string(c)]
    if not candidates:
        return title
    acronym_candidates = [c for c in candidates if is_acronym_like(c)]
    pool = acronym_candidates or candidates
    return min(pool, key=len)


def require_json_ld_identity(item):
    """Reject page records whose required content or identity is missing."""
    required_fields = ("canonicalUrl", "title", "description", "homepage", "wikidataId")
    if historical_record(item) or publication_access_url(item):
        required_fields = tuple(field for field in required_fields if field != "homepage")
    missing = [field for field in required_fields if not is_non_empty_string(item.get(field))]
    if missing:
        raise ValueError(f"Cannot serialize JSON-LD without: {', '.join(missing)}")


def schema_type_for_canonical_page(url):
    """Return the Schema.org type for a canonical generated detail-page URL."""
    if not is_non_empty_string(url):
        return None
    for dataset, schema_type in (
        ("resource", "DefinedTermSet"),
        ("software", "SoftwareApplication"),
    ):
        slug = slug_from_canonical_url(url, dataset)
        if slug and "/" not in slug and url == f"{BASE_URL}/{dataset}/{slug}/":
            return schema_type
    return None


def project_related_tools(item):
    """Return valid related-page entries in their authoritative projection order.

    Full generation prunes this collection against the final survivor set before
    rendering. This final defensive projection keeps malformed or non-canonical
    values out of both visible HTML and embedded JSON-LD.
    """
    related_tools = item.get("relatedTools")
    if not isinstance(related_tools, list):
        return []
    projected = []
    for entry in related_tools:
        if not isinstance(entry, dict):
            continue
        canonical_url = entry.get("canonicalUrl")
        title = entry.get("title")
        schema_type = schema_type_for_canonical_page(canonical_url)
        if not schema_type or not is_non_empty_string(title):
            continue
        projected.append(
            {
                "canonicalUrl": canonical_url,
                "title": title,
                "schemaType": schema_type,
                **{k: entry[k] for k in ("reason", "rank", "recommendationId", "supportingReasons") if k in entry},
            }
        )
    return projected


def make_json_ld(item, dataset):
    require_json_ld_identity(item)
    schema_type = "SoftwareApplication" if dataset == "software" else "DefinedTermSet"
    ld = {
        "@context": "https://schema.org",
        "@type": schema_type,
        "@id": item["canonicalUrl"],
        "name": item["title"],
        "description": item["description"],
        "url": item["canonicalUrl"] if historical_record(item) or item.get("homepageUnavailable") else item.get("accessUrl") or publication_access_url(item),
        "sameAs": item["wikidataId"],
    }

    aliases = item.get("aliases")
    if isinstance(aliases, list):
        known_aliases = [value for value in aliases if is_non_empty_string(value)]
        if known_aliases:
            ld["alternateName"] = known_aliases[0] if len(known_aliases) == 1 else known_aliases

    ld["isPartOf"] = {
        "@type": "DataCatalog",
        "name": "Open Knowledge Graphs",
        "url": BASE_URL,
    }

    if is_non_empty_string(item.get("latestVersion")):
        ld["softwareVersion" if dataset == "software" else "version"] = item["latestVersion"]
    if is_non_empty_string(item.get("softwareType")):
        ld["applicationCategory"] = item["softwareType"]

    programming_languages = item.get("programmingLanguages")
    if isinstance(programming_languages, list):
        known_languages = [value for value in programming_languages if is_non_empty_string(value)]
        if known_languages:
            ld["programmingLanguage"] = known_languages[0] if len(known_languages) == 1 else known_languages

    creators = item.get("creators")
    if isinstance(creators, list):
        creator_entries = []
        for c in creators:
            if not isinstance(c, dict):
                continue
            if not is_non_empty_string(c.get("type")) or not is_non_empty_string(c.get("name")):
                continue
            entry = {"@type": c["type"], "name": c["name"]}
            same_as = [
                url
                for url in (c.get("wikidataId"), c.get("githubProfile"), c.get("googleScholarProfile"))
                if is_non_empty_string(url)
            ]
            if same_as:
                entry["sameAs"] = same_as[0] if len(same_as) == 1 else same_as
            creator_entries.append(entry)
        if creator_entries:
            ld["creator"] = creator_entries[0] if len(creator_entries) == 1 else creator_entries

    related_tools = project_related_tools(item)
    if related_tools:
        ld["mentions"] = [
            {
                "@type": entry["schemaType"],
                "@id": entry["canonicalUrl"],
                "name": entry["title"],
            }
            for entry in related_tools
        ]
    from related_resources import recommendation_jsonld, OKG
    if item.get('uses'):
        ld[str(OKG.uses)] = [{'@id':edge['id']} for edge in item['uses']]
    explanations = [recommendation_jsonld(e) for e in related_tools if 'reason' in e]
    if explanations:
        ld[str(OKG.recommendation)] = explanations
    detail_metadata.enrich_schema(ld, item, dataset, unavailable_urls=unavailable_homepages(item))
    return json.dumps(ld, indent=2).replace("<", "\\u003c")


def unavailable_homepages(item):
    urls = set(item.get("unavailableUrls") or ())
    if historical_record(item) or item.get("homepageUnavailable"):
        urls |= {(item.get("homepage") or "").strip()} - {""}
    return urls


def render_historical_notice(item):
    record = historical_record(item)
    if not record:
        return ""
    links = "".join(
        f'<li><a href="{esc(link["url"])}" target="_blank" rel="noopener noreferrer">{esc(link["label"])}</a></li>'
        for link in record["links"]
    )
    original = (f'<p>Former homepage (unavailable): <span style="overflow-wrap: anywhere">{esc(record["homepage"])}</span></p>'
                if record["homepage"] else "")
    return (f'<section class="historical-notice" aria-label="Historical resource" '
            f'style="border-left: 3px solid #94743b; padding: 1rem; margin: 1rem 0">'
            f'<h2>Historical resource</h2><p>{esc(record["notice"])}</p>'
            f'{original}<ul>{links}</ul>'
            f'<p>Availability reviewed {esc(record["reviewedAt"])}. These links do not guarantee a downloadable dataset.</p></section>')


def render_resource_links(item):
    """Supplementary links belong on detail pages, never catalog table rows."""
    groups = []
    for field, heading in (("downloads", "Downloads"), ("documentation", "Documentation")):
        links = []
        for url in sorted(set(item.get(field) or [])):
            try:
                parsed = urllib.parse.urlsplit(url)
            except ValueError:
                continue
            if parsed.scheme not in ("http", "https") or not parsed.netloc:
                continue
            label = ('Download ' + (Path(parsed.path).suffix[1:].upper() or 'file')) if field == 'downloads' else (parsed.hostname + parsed.path).rstrip('/')
            links.append(f'<li><a href="{esc(url)}" target="_blank" rel="noopener noreferrer">{esc(label)} &nearr;</a></li>')
        if links:
            groups.append(f'<section class="detail-resource-links"><h2>{heading}</h2><ul>' + "".join(links) + '</ul></section>')
    return "\n".join(groups)


def related_resource_card(entry):
    """Render a single link with its relationship first; preserve evidence wording."""
    reason = entry.get('reason', {}).get('text', '')
    label, separator, qualifier = reason.partition(': ')
    heading = f'<span class="detail-related-reason">{esc(label)}</span>' if reason else ''
    context = f'<span class="detail-related-context">{esc(qualifier)}</span>' if separator else ''
    return (
        f'<a class="detail-related-card" href="{esc(entry["canonicalUrl"])}">'
        + heading + f'<span class="detail-related-title">{esc(entry["title"])}</span>'
        + context + ''.join(f'<span class="detail-related-support">{esc(reason["text"])}</span>' for reason in entry.get('supportingReasons', [])) + '<span class="detail-related-arrow" aria-hidden="true">→</span></a>'
    )


def make_page(item, dataset, slug, *, page_urls=()):
    title = esc(item["title"])
    desc = esc(item.get("description", ""))
    homepage = "" if historical_record(item) or item.get("homepageUnavailable") else esc(item.get("homepage") or "")
    source_repo = esc(item.get("sourceRepo", ""))
    namespace_uri = esc(item.get("namespaceURI", ""))
    source_url = source_repo or namespace_uri
    wikidata_url = esc(item.get("wikidataId", ""))
    category = item.get("category", "")
    types = item.get("types", [])
    licenses = item.get("licenses", [])
    aliases = [a for a in item.get("aliases", []) if is_non_empty_string(a)]
    json_ld = make_json_ld(item, dataset)
    catalog_tags_html = ""  # Catalog technology links live in Related resources.
    resource_links_html = render_resource_links(item)
    if resource_links_html:
        resource_links_html += "\n      "

    css_path = "../../style.css"
    favicon_path = "../../favicon.svg"

    types_html = ""
    if types:
        types_html = " ".join(f'<span class="detail-tag">{esc(t)}</span>' for t in types)

    category_html = ""
    if category:
        category_slug = CATEGORY_SLUGS.get(category, "")
        category_html = f'<a href="{BASE_URL}/?category={category_slug}" class="detail-category">{esc(category)}</a>'

    software_type = item.get("softwareType", "")
    software_type_html = ""
    if software_type:
        software_type_slug = SOFTWARE_TYPE_SLUGS.get(software_type, "")
        software_type_html = (
            f'<a href="{BASE_URL}/?tab=software&softwareType={software_type_slug}" '
            f'class="detail-category">{esc(software_type)}</a>'
        )

    facts = []
    if item.get("latestVersion"):
        facts.append(("Latest version", item["latestVersion"] + (" (prerelease)" if item.get("releaseStatus") == "prerelease" else "")))
    if item.get("releaseDate"):
        facts.append(("Released", item["releaseDate"]))
    license_summary = detail_metadata.license_summary_text(item)
    if license_summary:
        facts.append(("License", license_summary))
    elif licenses:
        facts.append(("License", "See Sources and details"))
    facts_html = ('<dl class="detail-facts">' + ''.join(
        f'<div><dt>{esc(label)}</dt><dd>{esc(value)}</dd></div>' for label, value in facts
    ) + '</dl>') if facts else ''
    properties_html = detail_metadata.render(item.get("detailStatements", []), unavailable_urls=unavailable_homepages(item))
    sources_html = ('<details class="detail-sources"><summary>Sources and details</summary>'
                    + properties_html + '</details>') if properties_html else ''

    aliases_html = ""
    if aliases:
        aliases_html = (
            f'<p class="detail-field"><strong>Also known as:</strong> {esc(", ".join(aliases))}</p>'
        )

    related_tools_html = ""
    related_tools = project_related_tools(item)
    if related_tools:
        related_heading = "Related resources"
        related_links = " ".join(related_resource_card(entry) for entry in related_tools)
        related_tools_html = f"""
      <div class="detail-related">
        <h2 class="detail-related-heading">{related_heading}</h2>
        <div class="detail-related-links">
          {related_links}
        </div>
      </div>"""

    jobs_query = jobs_search_query(item)
    jobs_link_html = f"""
      <div class="detail-jobs-link">
        <a href="{BASE_URL}/?tab=jobs&amp;q={urllib.parse.quote(jobs_query)}">See job postings mentioning {title} &rarr;</a>
      </div>"""

    analytics_version = hashlib.sha256((Path(__file__).resolve().parents[1] / "site/detail-analytics.js").read_bytes()).hexdigest()[:12]
    catalog_tab = "software" if dataset == "software" else "ontologies"
    page = f"""<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8">
    <script defer src="https://cloud.umami.is/script.js" data-website-id="bd589265-f30a-4366-811a-3ce251da50a5"></script>
    <script defer src="../../detail-analytics.js?v={analytics_version}"></script>
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>{title} - Open Knowledge Graphs</title>
    <meta name="description" content="{desc}">
    <link rel="icon" type="image/svg+xml" href="{favicon_path}">
    <link rel="icon" type="image/png" sizes="192x192" href="../../favicon.png">
    <meta property="og:title" content="{title} - Open Knowledge Graphs">
    <meta property="og:description" content="{desc}">
    <meta property="og:type" content="website">
    <meta property="og:url" content="{BASE_URL}/{dataset}/{slug}/">
    <meta property="og:image" content="{BASE_URL}/og-image.png">
    <meta property="og:image:width" content="1200">
    <meta property="og:image:height" content="1200">
    <meta property="og:image:alt" content="Open Knowledge Graphs">
    <meta name="twitter:card" content="summary_large_image">
    <meta name="twitter:title" content="{title} - Open Knowledge Graphs">
    <meta name="twitter:description" content="{desc}">
    <meta name="twitter:image" content="{BASE_URL}/og-image.png">
    <meta name="twitter:image:alt" content="Open Knowledge Graphs">
    <link rel="stylesheet" href="{css_path}">
    <script type="application/ld+json">
    {json_ld}
    </script>
    <style>
      .detail-page {{
        max-width: 880px;
        margin: 2rem auto;
        padding: 0 1.5rem;
      }}
      .detail-back {{
        display: inline-block;
        margin-bottom: 1.5rem;
        color: var(--brand);
        text-decoration: none;
        font-size: 0.9rem;
      }}
      .detail-back:hover {{
        text-decoration: underline;
      }}
      .detail-title {{
        font-size: clamp(2rem, 5vw, 2.65rem);
        margin: 0 0 0.75rem;
        line-height: 1.3;
      }}
      .detail-description {{
        font-size: 1.05rem;
        line-height: 1.6;
        color: var(--text-secondary, #555);
        margin-bottom: 1.5rem;
      }}
      .detail-meta {{
        display: flex;
        flex-wrap: wrap;
        gap: 0.5rem;
        margin-bottom: 1.5rem;
      }}
      .detail-tag {{
        background: var(--bg-muted, #f0f0f0);
        padding: 0.25rem 0.75rem;
        border-radius: 999px;
        font-size: 0.85rem;
      }}
      .detail-category {{
        background: var(--highlight, #f6ca67);
        padding: 0.25rem 0.75rem;
        border-radius: 999px;
        font-size: 0.85rem;
        text-decoration: none;
        color: inherit;
      }}
      .detail-links {{
        display: flex;
        gap: 1rem;
        margin-bottom: 1.5rem;
        flex-wrap: wrap;
      }}
      .detail-links a {{
        display: inline-flex;
        align-items: center;
        gap: 0.4rem;
        padding: 0.5rem 1rem;
        border: 1px solid var(--brand);
        border-radius: 6px;
        text-decoration: none;
        color: var(--brand);
        font-size: 0.9rem;
        transition: background 0.15s, color 0.15s;
      }}
      .detail-links a:hover {{
        background: var(--brand);
        color: #fff;
      }}
      .detail-field {{
        margin: 0.5rem 0;
        font-size: 0.95rem;
      }}
      .detail-field strong {{
        color: var(--text-primary, #333);
      }}
      .detail-related {{
        margin-top: 2rem;
        padding-top: 1.5rem;
        border-top: 1px solid var(--bg-muted, #f0f0f0);
      }}
      .detail-related-heading {{
        font-size: 1.1rem;
        margin: 0 0 0.75rem;
      }}
.detail-related-links {{
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 12px;
  align-items: stretch;
}}
.detail-related-links a.detail-related-card {{
  display: flex;
  flex-direction: column;
  position: relative;
  min-width: 0;
  min-height: 0;
  padding: 13px 16px;
  border: 1px solid var(--line-soft);
  border-radius: 10px;
  background: var(--surface-strong);
  text-decoration: none;
  transition: border-color .15s, box-shadow .15s;
}}
.detail-related-card .detail-related-support {{
    display: block; font-size: 0.85em; font-weight: normal;
}}
.detail-related-card .detail-related-reason {{
  color: var(--text-muted);
  font-size: .78rem;
  font-weight: 400;
  line-height: 1.35;
  margin-bottom: 5px;
}}
.detail-related-card .detail-related-title {{
  color: var(--brand-strong);
  font-size: 1.05rem;
  font-weight: 500;
  line-height: 1.35;
  padding-right: 22px;
  overflow-wrap: anywhere;
}}
.detail-related-card .detail-related-context {{
  color: var(--text-muted);
  font-size: .78rem;
  line-height: 1.4;
  margin-top: 5px;
}}
.detail-related-card .detail-related-arrow {{
  position: absolute;
  right: 15px;
  top: 37px;
  color: var(--brand-strong);
  font-size: 1rem;
}}
.detail-related-links a.detail-related-card:hover {{
  background: var(--surface-strong);
  border-color: var(--brand);
  box-shadow: 0 3px 12px rgba(40,60,80,.07);
}}
.detail-related-links a.detail-related-card:focus-visible {{
  outline: 2px solid var(--brand-strong);
  outline-offset: 3px;
}}
@media (max-width: 740px) {{
  .detail-related-links {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }}
}}
@media (max-width: 460px) {{
  .detail-related-links {{ grid-template-columns: 1fr; }}
  .detail-related-links a.detail-related-card {{ min-height: 0; }}
}}
@media (prefers-reduced-motion: reduce) {{
  .detail-related-links a.detail-related-card {{ transition: none; }}
}}

      .detail-jobs-link {{
        margin-top: 1.5rem;
        padding-top: 1.5rem;
        border-top: 1px solid var(--bg-muted, #f0f0f0);
      }}
      .detail-jobs-link a {{
        color: var(--brand);
        text-decoration: none;
        font-size: 0.95rem;
      }}
      .detail-jobs-link a:hover {{
        text-decoration: underline;
      }}

      .detail-facts {{ display: flex; flex-wrap: wrap; gap: 1.5rem 2rem; margin: 2rem 0; padding: 1.25rem 0; border-block: 1px solid var(--line-soft); }}
      .detail-facts > div {{ flex: 1 1 160px; min-width: 0; }}
      .detail-facts dt {{ color: var(--text-muted); font-size: .85rem; margin-bottom: .35rem; }}
      .detail-facts dd {{ margin: 0; overflow-wrap: anywhere; }}
      .detail-resource-links {{ margin: 1.75rem 0; overflow-wrap: anywhere; }}
      .detail-resource-links h2, .detail-related-heading {{ font-family: inherit; font-size: 1.1rem; font-weight: 500; }}
      .detail-resource-links ul {{ list-style: none; padding: 0; margin: 0; }}
      .detail-resource-links li {{ margin: .5rem 0; }}
      .detail-resource-links a {{ color: var(--brand-strong); }}
      .detail-sources {{ margin-top: 2rem; border-block: 1px solid var(--line-soft); }}
      .detail-sources summary {{ padding: 1rem 0; cursor: pointer; font-size: .95rem; }}
      .detail-properties {{ margin: 0 0 1rem; }}
      .detail-property {{ display: grid; grid-template-columns: 160px minmax(0, 1fr); gap: 1rem; padding: 1rem 0; border-top: 1px solid var(--line-soft); font-size: .9rem; }}
      .detail-property dt {{ color: var(--text-muted); }}
      .detail-property dd {{ margin: 0; overflow-wrap: anywhere; }}
      .detail-property ul {{ list-style: none; margin: 0; padding: 0; }}
      .detail-property li + li {{ margin-top: .85rem; }}
      .detail-property a {{ color: var(--brand-strong); }}
      .detail-property .detail-qualifiers {{ margin: .4rem 0; color: var(--text-muted); font-size: .85rem; }}
      .detail-property .detail-qualifiers li + li {{ margin-top: .25rem; }}
      .detail-statement-source {{ display: block; margin-top: .4rem; font-size: .8rem; }}
      .detail-related {{ border: 0; padding-top: 0; }}
      .detail-jobs-link {{ border: 0; padding-top: 0; }}
      .detail-jobs-link a {{ display: inline-block; padding: .5rem 0; color: var(--brand-strong); }}
      @media (max-width: 540px) {{
        .detail-property {{ grid-template-columns: 1fr; gap: .4rem; }}
        .detail-facts {{ display: block; }}
        .detail-facts > div + div {{ margin-top: 1rem; }}
      }}
    </style>
  </head>
  <body>
    <main class="detail-page" data-catalog-tab="{catalog_tab}" data-resource-title="{title}">
      <a href="{BASE_URL}/" class="detail-back">&larr; Browse all resources</a>
      <h1 class="detail-title">{title}</h1>
      {aliases_html}
      <div class="detail-meta">
        {types_html}
        {category_html}
        {software_type_html}
      </div>
      <p class="detail-description">{desc}</p>
      {render_historical_notice(item)}
      {catalog_tags_html}
      <div class="detail-links">
        {"" if not homepage else f'<a href="{homepage}" data-link-type="homepage" target="_blank" rel="noopener noreferrer">Homepage &nearr;</a>'}
        <a href="{wikidata_url}" data-link-type="wikidata" target="_blank" rel="noopener noreferrer">Wikidata &nearr;</a>
        {"" if not source_url else f'<a href="{source_url}" data-link-type="source" target="_blank" rel="noopener noreferrer">Source &nearr;</a>'}
      </div>
      {facts_html}
      {resource_links_html}
      {related_tools_html}
      {jobs_link_html}
      {sources_html}
    </main>
  </body>
</html>"""
    return "\n".join(line.rstrip() for line in page.splitlines())


# --- Sitemap ---

def generate_sitemap(pages):
    """Generate sitemap.xml with all pages."""
    urls = [
        f'  <url>\n    <loc>{BASE_URL}/</loc>\n    <changefreq>daily</changefreq>\n    <priority>1.0</priority>\n  </url>',
        f'  <url>\n    <loc>{BASE_URL}/data/ontologies.json</loc>\n    <changefreq>daily</changefreq>\n    <priority>0.8</priority>\n  </url>',
        f'  <url>\n    <loc>{BASE_URL}/data/software.json</loc>\n    <changefreq>daily</changefreq>\n    <priority>0.8</priority>\n  </url>',
        f'  <url>\n    <loc>{BASE_URL}/data/ontologies.ttl</loc>\n    <changefreq>daily</changefreq>\n    <priority>0.7</priority>\n  </url>',
        f'  <url>\n    <loc>{BASE_URL}/data/software.ttl</loc>\n    <changefreq>daily</changefreq>\n    <priority>0.7</priority>\n  </url>',
        f'  <url>\n    <loc>{BASE_URL}/ontology.ttl</loc>\n    <changefreq>monthly</changefreq>\n    <priority>0.6</priority>\n  </url>',
        f'  <url>\n    <loc>{BASE_URL}/vocabularies/categories.ttl</loc>\n    <changefreq>monthly</changefreq>\n    <priority>0.6</priority>\n  </url>',
        f'  <url>\n    <loc>{BASE_URL}/vocabularies/software-types.ttl</loc>\n    <changefreq>monthly</changefreq>\n    <priority>0.6</priority>\n  </url>',
        f'  <url>\n    <loc>{BASE_URL}/sources.ttl</loc>\n    <changefreq>monthly</changefreq>\n    <priority>0.5</priority>\n  </url>',
        f'  <url>\n    <loc>{BASE_URL}/curation/classifications.ttl</loc>\n    <changefreq>daily</changefreq>\n    <priority>0.5</priority>\n  </url>',
        f'  <url>\n    <loc>{BASE_URL}/llms.txt</loc>\n    <changefreq>monthly</changefreq>\n    <priority>0.7</priority>\n  </url>',
    ]

    for dataset, qid in pages:
        urls.append(
            f'  <url>\n    <loc>{BASE_URL}/{dataset}/{qid}/</loc>\n    <changefreq>weekly</changefreq>\n    <priority>0.6</priority>\n  </url>'
        )

    sitemap = '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
    sitemap += "\n".join(urls)
    sitemap += "\n</urlset>\n"
    return sitemap


# --- Main ---

CATALOG_FILES = {
    "resource": "ontologies.json",
    "software": "software.json",
}


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--skip-link-check",
        action="store_true",
        help=(
            "Skip homepage requests. Without a membership baseline this retains the "
            "legacy admit-all behavior; with a baseline it admits only unchanged, "
            "previously verified pages."
        ),
    )
    parser.add_argument(
        "--membership-baseline",
        type=Path,
        help=(
            "Immutable catalog root whose page_qids.json and catalog JSON identify "
            "previously verified page membership. New or homepage-changed candidates "
            "still require a successful link check."
        ),
    )
    parser.add_argument('--refresh-shared-projections', action='store_true',
                        help='Project stored tags after final page membership is known')
    parser.add_argument('--reuse-assembled-projections', action='store_true',
                        help='After dataset assembly, reuse its projections if page membership is unchanged')
    return parser.parse_args(argv)


def _read_json(path):
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)


def load_verified_page_membership(baseline_root):
    """Return verified baseline pages keyed by (dataset, QID).

    An entirely empty baseline is valid for the first publication. Once a page
    registry exists, both catalog projections are required so verification is
    bound to the exact selected access URL that was previously published.
    """
    baseline_root = Path(baseline_root).resolve()
    registry_path = baseline_root / "data" / "page_qids.json"
    if not registry_path.is_file():
        return {}

    registry = _read_json(registry_path)
    membership = {}
    for dataset, catalog_filename in CATALOG_FILES.items():
        entries = registry.get(dataset)
        if not isinstance(entries, dict):
            raise ValueError(f"Baseline page registry lacks a {dataset!r} mapping.")

        catalog_path = baseline_root / "data" / catalog_filename
        if not catalog_path.is_file():
            raise ValueError(f"Baseline page registry requires {catalog_path}.")
        payload = _read_json(catalog_path)
        items = payload.get("items")
        if not isinstance(items, list):
            raise ValueError(f"Baseline catalog has no item list: {catalog_path}")

        items_by_qid = {
            extract_qid(item.get("wikidataId", "")): item
            for item in items
            if isinstance(item, dict) and extract_qid(item.get("wikidataId", ""))
        }
        for qid, slug in entries.items():
            item = items_by_qid.get(qid)
            if item is None:
                raise ValueError(
                    f"Baseline page registry contains {dataset} {qid}, but its catalog record is missing."
                )
            homepage = publication_access_url(item)
            if not homepage and not historical_record(item):
                raise ValueError(f"Baseline page {dataset} {qid} has no publication access URL.")
            membership[(dataset, qid)] = {
                "homepage": homepage,
                "slug": str(slug),
            }
    return membership


def split_membership_candidates(candidates, baseline_membership):
    """Separate unchanged verified pages from candidates needing live checks."""
    unchanged = set()
    needs_check = []
    for dataset, item in candidates:
        qid = extract_qid(item.get("wikidataId", ""))
        slug = slug_from_canonical_url(item.get("canonicalUrl", ""), dataset)
        homepage = publication_access_url(item)
        baseline = baseline_membership.get((dataset, qid))
        if (
            baseline is not None
            and baseline["homepage"] == homepage
            and baseline["slug"] == slug
        ):
            unchanged.add((dataset, qid))
        else:
            needs_check.append(item)
    return unchanged, needs_check


def main(argv=None):
    args = parse_args(argv)
    if args.refresh_shared_projections and args.membership_baseline is not None:
        from dataset_snapshots import page_code_digest
        from catalog_snapshot import normalized_artifact_fingerprint
        baseline = args.membership_baseline
        previous_inputs = baseline/'data/publication-inputs.json'
        reusable = ('data/ontologies.json', 'data/software.json', 'data/uri_registry.json',
                    'data/page_qids.json', 'vocabularies/categories.ttl',
                    'vocabularies/software-types.ttl', 'validation/uri-migrations.json',
                    'validation/recommendation-coverage-policy.json')
        prior_health = _read_json(ROOT_DIR/'data/page_qids.json').get('homepageHealth', {}) if (ROOT_DIR/'data/page_qids.json').exists() else {}
        if (cached_homepages_fresh(ROOT_DIR, prior_health)
            and previous_inputs.exists()
            and _read_json(previous_inputs).get('pageCodeDigest') == page_code_digest(Path(__file__).resolve().parents[1])
            and all((ROOT_DIR/path).exists() and (baseline/path).exists()
                    and normalized_artifact_fingerprint(ROOT_DIR,path) == normalized_artifact_fingerprint(baseline,path)
                    for path in reusable)):
            count = sum(len(_read_json(ROOT_DIR/'data/page_qids.json').get(kind, {})) for kind in ('resource', 'software'))
            print(f'Reused {count} validated catalog pages; zero rendering or homepage requests')
            return

    with open(os.path.join(DATA_DIR, "ontologies.json")) as f:
        ont = json.load(f)["items"]
    with open(os.path.join(DATA_DIR, "software.json")) as f:
        sw = json.load(f)["items"]

    # Exact-URL display status stays separate from imported Wikidata metadata.
    health = {}
    if args.membership_baseline is not None:
        registry = args.membership_baseline / "data/page_qids.json"
        if registry.exists():
            health.update(_read_json(registry).get("homepageHealth", {}))
    reviewed = Path(__file__).resolve().parents[1] / "validation/homepage-health.json"
    if reviewed.exists():
        for url, finding in _read_json(reviewed).items():
            if is_unrelated_content(finding):
                health[url] = finding  # Reviewed content findings override any HTTP success.
            else:
                health.setdefault(url, finding)

    # Step 1: Content filter
    candidates = []
    for dataset, items in [("resource", ont), ("software", sw)]:
        for item in items:
            if passes_content_filter(item):
                candidates.append((dataset, item))

    print(f"Content filter: {len(candidates)} candidates")

    # Step 2: Preserve unchanged pages from an immutable verified generation,
    # and recheck new, changed, failed, or expired homepage checks.
    baseline_membership = None
    unchanged_verified = set()
    if args.membership_baseline is not None:
        baseline_membership = load_verified_page_membership(args.membership_baseline)
        unchanged_verified, needs_check = split_membership_candidates(
            candidates,
            baseline_membership,
        )
        # A known failed URL cannot admit a new page. Respect its retry window;
        # new URLs and multi-URL fallback chains still receive admission checks.
        needs_check = [i for i in needs_check if admission_check_due(i, health)]
        scheduled = {publication_access_url(i) for i in needs_check}
        for _, item in candidates:
            if historical_record(item):
                continue
            url = publication_access_url(item)
            if homepage_check_due(health.get(url, {})) and url not in scheduled:
                needs_check.append(item)
                scheduled.add(url)
        print(
            f"Baseline membership: preserving {len(unchanged_verified)} unchanged "
            f"verified pages; {len(needs_check)} require verification"
        )
        if args.skip_link_check:
            print("Skipping new/changed link checks; no unverified pages will be admitted")
            good_urls = set()
        elif needs_check:
            good_urls = asyncio.run(check_links(needs_check, health))
        else:
            good_urls = set()
    elif args.skip_link_check:
        print("Skipping link check (--skip-link-check)")
        good_urls = None
    else:
        all_items = [item for _, item in candidates]
        good_urls = asyncio.run(check_links(all_items, health))

    active_homepages = {url for i in ont + sw for url in (*access_url_candidates(i), *statement_urls(i))}
    health = {url: value for url, value in health.items() if url in active_homepages}

    # Step 3: Determine the final page-worthy set (same checks as before), so we
    # know which canonicalUrls will actually have a page before rendering any
    # of them — needed to prune relatedTools down to links that won't 404.
    survivors = []
    skipped_no_canonical_url = 0
    for dataset, item in candidates:
        qid = extract_qid(item.get("wikidataId", ""))
        if not qid:
            continue

        slug = slug_from_canonical_url(item.get("canonicalUrl", ""), dataset)
        if not slug:
            skipped_no_canonical_url += 1
            continue

        if historical_record(item):
            pass  # Reviewed evidence supports a page without a working homepage.
        elif baseline_membership is not None:
            if (
                (dataset, qid) not in unchanged_verified
                and not item_access_ok(item, good_urls)
            ):
                continue
        elif good_urls is not None and not item_access_ok(item, good_urls):
            continue

        survivors.append((dataset, item, qid, slug))

    if skipped_no_canonical_url:
        print(f"Skipped {skipped_no_canonical_url} candidates with no canonicalUrl (stale data/*.json — rerun fetch_data.py)")

    survivor_urls = {item.get("canonicalUrl") for _, item, _, _ in survivors if item.get("canonicalUrl")}

    if args.refresh_shared_projections:
        from related_resources import refresh_recommendations, diagnostics_document, write_diagnostics_atomic
        refreshed_diagnostics = refresh_recommendations(ROOT_DIR, survivor_urls)
        write_diagnostics_atomic(diagnostics_document(refreshed_diagnostics), RELATED_DIAGNOSTICS_PATH)
        refreshed_items = {kind: {row['canonicalUrl']: row for row in _read_json(Path(DATA_DIR)/filename)['items']}
                           for kind, filename in CATALOG_FILES.items()}
        survivors = [(kind, refreshed_items[kind][item['canonicalUrl']], qid, slug)
                     for kind, item, qid, slug in survivors]

    # Step 4: Gate the exact post-content-filter, post-link-check page set before
    # deleting or publishing any generated page.
    candidate_coverage = coverage_by_catalog(survivors)
    existing_diagnostics = {}
    if RELATED_DIAGNOSTICS_PATH.is_file():
        existing_diagnostics = _read_json(RELATED_DIAGNOSTICS_PATH)
    reason_distributions = qualifying_reasons_by_catalog(survivors, existing_diagnostics)
    for dataset in ("resource", "software"):
        candidate_coverage[dataset]["qualifyingReasonDistribution"] = reason_distributions[dataset]
    baseline_coverage = None
    baseline_id = None
    if args.membership_baseline is not None:
        baseline_coverage = coverage_by_catalog(
            baseline_survivors(args.membership_baseline.resolve())
        )
        baseline_id = baseline_generation_id(args.membership_baseline.resolve())
    coverage_report = evaluate_coverage(
        candidate_coverage,
        baseline_coverage,
        load_policy(COVERAGE_POLICY_PATH),
        baseline_id,
    )
    append_diagnostics(RELATED_DIAGNOSTICS_PATH, coverage_report)
    for dataset in ("resource", "software"):
        row = candidate_coverage[dataset]
        print(
            f"Recommendation coverage ({dataset}): "
            f"{row['pagesWithRecommendations']}/{row['finalPageCount']} "
            f"({float(row['coverageShare']):.1%})"
        )
    if not coverage_report["gate"]["passed"]:
        raise RecommendationCoverageError(coverage_report)

    # Verify redirect destinations before deleting any existing pages.
    migrations = load_migrations(Path(DATA_DIR).parent)
    registry = _read_json(Path(DATA_DIR) / "uri_registry.json") if migrations else {}
    destination_pages = {"resource": {}, "software": {}}
    for dataset, _, qid, slug in survivors:
        destination_pages[dataset][qid] = slug
    catalog_qids = {kind: {extract_qid(item.get("wikidataId", "")) for item in items}
                    for kind, items in (("resource", ont), ("software", sw))}
    redirects = active_redirects(migrations, registry, destination_pages, catalog_qids)

    if args.refresh_shared_projections:
        from dataset_snapshots import reproject, KINDS
        from shared_tags import read, write_json
        current_pages = read(Path(DATA_DIR) / 'page_qids.json')
        if membership_projection_needed(current_pages, destination_pages, args.reuse_assembled_projections):
            write_json(Path(DATA_DIR) / 'page_qids.json', {**current_pages, **destination_pages})
            vocabulary = read(Path(DATA_DIR) / 'tag-vocabularies.json')
            reproject(ROOT_DIR, {kind: vocabulary for kind in KINDS})
        else:
            print('Page membership unchanged; reusing assembled shared projections')
        refreshed = {kind: {r['wikidataId']: r for r in read(Path(DATA_DIR)/filename)['items']}
                     for kind, filename in CATALOG_FILES.items()}
        survivors = [(kind, refreshed[kind][item['wikidataId']], qid, slug)
                     for kind, item, qid, slug in survivors]

    # Remove only pages absent from the validated final membership. Unchanged
    # pages retain their bytes and mtime; template/data changes regenerate them.
    expected_pages = {str(Path(SITE_DIR)/kind/slug/'index.html') for kind, _, _, slug in survivors}
    for kind in ('resource', 'software'):
        for path in (Path(SITE_DIR)/kind).glob('*/index.html'):
            if str(path) not in expected_pages:
                path.unlink()

    # Step 6: Generate pages, using the slug already assigned by fetch_data.py
    # (item["canonicalUrl"], e.g. https://openknowledgegraphs.com/software/foops/)
    # so a resource's URI never has to change once its page appears.
    generated = 0
    reused = 0
    pages = []
    page_slugs = {"resource": {}, "software": {}}  # QID -> slug mapping

    for dataset, item, qid, slug in survivors:
        related_tools = item.get("relatedTools")
        if related_tools:
            item = {**item, "relatedTools": [r for r in related_tools if r["canonicalUrl"] in survivor_urls]}

        page_dir = os.path.join(SITE_DIR, dataset, slug)
        os.makedirs(page_dir, exist_ok=True)

        display_item = page_display_item(item, health)
        page_html = make_page(display_item, dataset, slug, page_urls=survivor_urls)
        page_path = Path(page_dir)/'index.html'
        if page_path.exists() and page_path.read_text() == page_html:
            reused += 1
        else:
            page_path.write_text(page_html)

        pages.append((dataset, slug))
        page_slugs[dataset][qid] = slug
        generated += 1

    write_redirects(SITE_DIR, redirects)
    print(f"Generated {generated-reused} pages, reused {reused} unchanged pages and wrote {len(redirects)} redirects")

    # Step 7: Generate sitemap
    sitemap = generate_sitemap(pages)
    with open(os.path.join(SITE_DIR, "sitemap.xml"), "w") as f:
        f.write(sitemap)
    print(f"Sitemap: {len(pages) + 7} URLs")

    # Step 8: Save page membership and independently checked link visibility.
    page_slugs["homepageHealth"] = health
    page_slugs["historicalResources"] = {
        qid: {"homepage": historical_record(item)["homepage"]}
        for _, item, qid, _ in survivors if historical_record(item)
    }

    # Step 8: Save QID-to-slug mapping for frontend
    with open(os.path.join(DATA_DIR, "page_qids.json"), "w") as f:
        json.dump(page_slugs, f)
    print(f"Saved page_qids.json ({len(page_slugs['resource'])} resource, {len(page_slugs['software'])} software)")


if __name__ == "__main__":
    main()
