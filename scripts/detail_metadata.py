"""Statement-scoped Wikidata metadata for individual catalog pages.

The table's existing flattened fields are unchanged. Preserve statement identity,
rank and qualifiers so a license applying to one version is never presented as
an unqualified license for the entire resource.
"""
import json
from collections import defaultdict
from html import escape
from urllib.parse import urlsplit
from rdflib import Literal, URIRef
from rdflib.namespace import RDF
from semantic_config import OKG

FIELDS = {'P348': 'Versions', 'P275': 'Licenses', 'P155': 'Predecessors', 'P156': 'Successors', 'P629': 'Edition of',
          'P6216': 'Copyright status', 'P7510': 'Namespace identifiers',
          'P856': 'Official websites', 'P1324': 'Source repositories'}
WB = 'http://wikiba.se/ontology#'


_HEAD = """PREFIX wd: <http://www.wikidata.org/entity/>
PREFIX wikibase: <http://wikiba.se/ontology#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
"""
_LABELS = """ OPTIONAL { ?property rdfs:label ?propertyLabel . FILTER(LANG(?propertyLabel) = "en") }
 OPTIONAL { ?value rdfs:label ?valueLabel . FILTER(LANG(?valueLabel) = "en") }
"""
_QUALIFIERS = """   ?qualifier wikibase:qualifier ?qualifierPredicate .
   ?statement ?qualifierPredicate ?qualifierValue .
   OPTIONAL { ?qualifier rdfs:label ?qualifierLabel . FILTER(LANG(?qualifierLabel) = "en") }
   OPTIONAL { ?qualifierValue rdfs:label ?qualifierValueLabel . FILTER(LANG(?qualifierValueLabel) = "en") }
   OPTIONAL {
     ?qualifier wikibase:qualifierValue ?qualifierNodePredicate .
     ?statement ?qualifierNodePredicate ?timeNode .
     ?timeNode wikibase:timeValue ?qualifierValue ; wikibase:timePrecision ?precision ; wikibase:timeCalendarModel ?calendar .
   }
"""


def _statements(qids):
    values = ' '.join('wd:' + q for q in qids)
    return f''' VALUES ?item {{ {values} }}
 {{ VALUES ?property {{ wd:P275 wd:P155 wd:P156 wd:P629 wd:P6216 wd:P7510 wd:P856 wd:P1324 }} }}
 UNION {{ ?property wikibase:propertyType wikibase:ExternalId . }}
 UNION {{ BIND(wd:P348 AS ?property) }}
 ?property wikibase:claim ?claim ; wikibase:statementProperty ?statementProperty .
 ?item ?claim ?statement .
 ?statement ?statementProperty ?value ; wikibase:rank ?rank .
 FILTER(?rank != wikibase:DeprecatedRank)
 FILTER(?property != wd:P348 || EXISTS {{
   ?statement <http://www.wikidata.org/prop/qualifier/P275> ?versionLicense .
 }})
'''


def query(qids):
    return (_HEAD + """SELECT DISTINCT ?item ?statement ?property ?propertyLabel ?value ?valueLabel ?rank
                ?qualifier ?qualifierLabel ?qualifierValue ?qualifierValueLabel
                ?precision ?calendar
WHERE {
""" + _statements(qids) + _LABELS + " OPTIONAL {\n" + _QUALIFIERS + " }\n}")


def queries(qids):
    """The rows of query(), split into statements and qualifiers for WDQS v2 (QLever).

    QLever evaluates an OPTIONAL body on its own before joining, so the
    variable-predicate qualifier block in query() times out on
    query-next.wikidata.org. As a required join in its own query it runs.
    Statement rows come first, so parse() builds each entry (with its labels)
    from them and then adds qualifiers; the result equals parse() of query() rows.
    """
    statements = _statements(qids)
    return [
        _HEAD + "SELECT DISTINCT ?item ?statement ?property ?propertyLabel ?value ?valueLabel ?rank\nWHERE {\n"
        + statements + _LABELS + "}",
        _HEAD + """SELECT DISTINCT ?item ?statement ?property ?value ?rank
                ?qualifier ?qualifierLabel ?qualifierValue ?qualifierValueLabel
                ?precision ?calendar
WHERE {
""" + statements + _QUALIFIERS + "}",
    ]


def parse(rows):
    grouped = {}
    for row in rows:
        v = lambda k: row.get(k, {}).get('value')
        if not all(v(k) for k in ('item', 'statement', 'property', 'value', 'rank')):
            raise ValueError('Incomplete detail metadata statement')
        if v('rank') == WB + 'DeprecatedRank':
            continue
        entry = grouped.setdefault((v('item'), v('statement')), {
            'statement': v('statement'), 'property': v('property'),
            'propertyLabel': v('propertyLabel') or v('property').rsplit('/', 1)[-1],
            'value': dict(row['value']), 'label': v('valueLabel') or v('value'),
            'rank': v('rank'), 'qualifiers': []})
        if v('qualifier') and v('qualifierValue'):
            q = {'property': v('qualifier'), 'propertyLabel': v('qualifierLabel') or v('qualifier').rsplit('/', 1)[-1],
                 'value': dict(row['qualifierValue']), 'label': v('qualifierValueLabel') or v('qualifierValue')}
            if v('precision'):
                q.update(precision=int(v('precision')), calendar=v('calendar'))
            if q not in entry['qualifiers']:
                entry['qualifiers'].append(q)
    result = defaultdict(list)
    for (item, _), entry in sorted(grouped.items()):
        entry['qualifiers'].sort(key=lambda q: json.dumps(q, sort_keys=True))
        result[item].append(entry)
    return dict(result)


def add_to_graph(graph, subject, entries):
    for entry in entries:
        node = URIRef(entry['statement'])
        graph.add((subject, OKG.detailStatement, node))
        graph.add((node, RDF.type, RDF.Statement))
        graph.add((node, RDF.subject, subject))
        graph.add((node, RDF.predicate, URIRef(entry['property'])))
        binding = entry['value']
        obj = URIRef(binding['value']) if binding['type'] == 'uri' else Literal(
            binding['value'], lang=binding.get('xml:lang'), datatype=binding.get('datatype'))
        graph.add((node, RDF.object, obj))
        graph.add((node, OKG.statementMetadata, Literal(json.dumps(entry, sort_keys=True), datatype=RDF.JSON)))


def projection(graph, subject):
    return sorted([json.loads(str(payload)) for node in graph.objects(subject, OKG.detailStatement)
                   for payload in graph.objects(node, OKG.statementMetadata)], key=lambda e: e['statement'])


def safe_url(value):
    try:
        u = urlsplit(value)
        return u.scheme in ('http', 'https') and bool(u.netloc)
    except ValueError:
        return False


def license_display_name(label):
    """Use the familiar MIT name without changing imported source labels."""
    return 'MIT License' if label == 'Expat license' else label


def entry_display_name(entry):
    if entry.get('property', '').endswith('/P275'):
        return license_display_name(entry['label'])
    return entry['label']


def display_value(entry, unavailable_urls=()):
    text = entry_display_name(entry)
    if entry.get('precision') is not None:
        from release_metadata import normalized_date
        date = normalized_date(entry['value']['value'], entry['precision'], entry.get('calendar'))
        text = date or text + ' (source date; calendar or precision not supported)'
    escaped = escape(text)
    value = entry['value']
    if value.get('type') == 'uri' and value['value'] in unavailable_urls:
        return escaped + ' (unavailable)'
    if value.get('type') == 'uri' and safe_url(value['value']):
        return f'<a href="{escape(value["value"], quote=True)}" target="_blank" rel="noopener noreferrer">{escaped}</a>'
    return escaped


def render(entries, primary_urls=(), unavailable_urls=()):
    groups = defaultdict(list)
    for entry in entries:
        prop = entry['property'].rsplit('/', 1)[-1]
        if prop in ('P856', 'P1324') and entry['value']['value'] in primary_urls and not entry['qualifiers']:
            continue
        heading = FIELDS.get(prop, 'Catalog identifiers')
        text = display_value(entry, unavailable_urls)
        if heading == 'Catalog identifiers':
            text = escape(entry['propertyLabel']) + ': ' + text
        if entry['qualifiers']:
            text += '<ul class="detail-qualifiers">' + ''.join('<li>' + escape(q['propertyLabel']) + ': ' + display_value(q, unavailable_urls) + '</li>' for q in entry['qualifiers']) + '</ul>'
        if entry['rank'] == WB + 'PreferredRank':
            text += ' <span class="detail-tag">Preferred statement</span>'
        if safe_url(entry['statement']):
            text += ' <a class="detail-statement-source" href="' + escape(entry['statement'], quote=True) + '">Wikidata statement</a>'
        groups[heading].append(text)
    return '<dl class="detail-properties">' + '\n'.join('<div class="detail-property"><dt>' + escape(heading) + '</dt><dd><ul>' +
                     ''.join('<li>' + text + '</li>' for text in groups[heading]) + '</ul></dd></div>'
                     for heading in sorted(groups)) + '</dl>' if groups else ''


def selected_version_licenses(item):
    """Project license qualifiers only from the exact selected release statement."""
    release = item.get('latestRelease') or {}
    if not release.get('statement') or release.get('selectionIssue'):
        return []
    result = []
    for entry in item.get('detailStatements', []):
        if (not entry['property'].endswith('/P348')
                or entry['statement'] != release['statement']
                or entry['value']['value'] != release.get('version')
                or entry.get('rank') == WB + 'DeprecatedRank'):
            continue
        for qualifier in entry.get('qualifiers', []):
            if not qualifier['property'].endswith('/P275'):
                continue
            scope = [{'property': entry['property'], 'propertyLabel': 'version',
                      'value': entry['value'], 'label': release['version']}]
            scope.extend(q for q in entry.get('qualifiers', [])
                         if not q['property'].endswith('/P275'))
            result.append({**qualifier, 'statement': entry['statement'],
                           'rank': entry['rank'], 'qualifiers': scope,
                           'selectedVersionLicense': True})
    return result


def summary_licenses(item):
    """Use the best statement rank before deciding how to display its scope.

    Normal-rank history remains in Sources and details. A preferred scoped
    statement must not cause an older unqualified statement to become the
    prominent license or the resource-wide Schema.org license.
    """
    version_licenses = selected_version_licenses(item)
    if version_licenses:
        return version_licenses
    statements = [e for e in item.get('detailStatements', []) if e['property'].endswith('/P275')]
    if statements:
        current = [e for e in statements if e.get('rank') != WB + 'DeprecatedRank']
        preferred = [e for e in current if e.get('rank') == WB + 'PreferredRank']
        return preferred or current
    return [{'label': name, 'value': {'type': 'literal', 'value': name}}
            for name in item.get('licenses', []) if isinstance(name, str) and name.strip()]


def license_summary_text(item):
    """Plain text for the facts panel, retaining explicit qualifier labels."""
    result = []
    for entry in summary_licenses(item):
        # Keep ordinary scoped history in the detailed evidence panel. Only an
        # explicitly preferred scoped claim belongs in the prominent summary.
        if (entry.get('qualifiers') and entry.get('rank') != WB + 'PreferredRank'
                and not entry.get('selectedVersionLicense')):
            continue
        text = license_display_name(entry['label'])
        scope = '; '.join(q['propertyLabel'] + ': ' + q['label']
                          for q in entry.get('qualifiers', []))
        if scope:
            text += ' (' + scope + ')'
        if text not in result:
            result.append(text)
    return ', '.join(result)


def unqualified_licenses(item):
    """Only best-rank, unscoped statements can license the whole resource."""
    return [e for e in summary_licenses(item) if not e.get('qualifiers')]


def enrich_schema(ld, item, dataset, unavailable_urls=()):
    """Schema.org projection; statement evidence stays on the describing page.

    Qualifiers without a precise Schema.org mapping remain in the cited statement
    description, rather than being flattened into unsupported resource facts.
    """
    licenses = []
    for entry in unqualified_licenses(item):
        value = entry['value']['value']
        license_work = {'@type': 'CreativeWork', 'name': license_display_name(entry['label'])}
        if entry['value'].get('type') == 'uri' and safe_url(value):
            license_work['sameAs'] = value
        licenses.append(license_work)
    if licenses:
        ld['license'] = licenses[0] if len(licenses) == 1 else licenses

    date = item.get('releaseDate')
    if isinstance(date, str) and date.strip():
        event = {'@type': 'PublicationEvent', 'startDate': date}
        if item.get('latestVersion'):
            event['name'] = 'Release ' + item['latestVersion']
        ld['releasedEvent'] = event

    downloads = sorted({u for u in item.get('downloads', []) if safe_url(u)})
    if downloads:
        # An .owl suffix does not establish the RDF serialization/MIME type.
        ld['encoding'] = [{'@type': 'MediaObject', 'contentUrl': u} for u in downloads]
    documentation = [{'@type': 'WebPage', 'url': u, 'about': {'@id': item['canonicalUrl']}}
                     for u in sorted({u for u in item.get('documentation', []) if safe_url(u)})]
    if documentation:
        ld['softwareHelp' if dataset == 'software' else 'subjectOf'] = documentation

    evidence = []
    sites = []
    repositories = set()
    identifiers = []
    copyright_notices = []
    for entry in item.get('detailStatements', []):
        prop = entry['property'].rsplit('/', 1)[-1]
        value = entry['value']['value']
        qualifiers = entry.get('qualifiers', [])
        if safe_url(entry['statement']):
            text = entry['propertyLabel'] + ': ' + entry_display_name(entry)
            if qualifiers:
                text += '; ' + '; '.join(q['propertyLabel'] + ': ' + q['label'] for q in qualifiers)
            evidence.append({'@type': 'WebPage', 'url': entry['statement'], 'description': text})
        if prop == 'P6216' and not qualifiers:
            copyright_notices.append(entry['label'])
        elif prop == 'P856' and value not in unavailable_urls and safe_url(value) and all(q['property'].endswith('/P407') for q in qualifiers):
            site = {'@type': 'WebSite', 'url': value, 'about': {'@id': item['canonicalUrl']}}
            languages = [{'@type': 'Language', 'name': q['label'], 'sameAs': q['value']['value']}
                         for q in qualifiers if q['value'].get('type') == 'uri' and safe_url(q['value']['value'])]
            if languages:
                site['inLanguage'] = languages
            sites.append(site)
        elif prop == 'P1324' and safe_url(value) and all(q['property'].rsplit('/', 1)[-1] in ('P8423', 'P10627') for q in qualifiers):
            repositories.add(value)
        elif (prop == 'P7510' or prop not in FIELDS) and not qualifiers:
            identifiers.append({'@type': 'PropertyValue', 'propertyID': entry['property'],
                                'name': entry['propertyLabel'], 'value': value})
    if not any(e['property'].endswith('/P1324') for e in item.get('detailStatements', [])):
        source = item.get('sourceRepo', '')
        if safe_url(source):
            repositories.add(source)
    if dataset == 'software' and repositories:
        ld['hasPart'] = [{'@type': 'SoftwareSourceCode', 'codeRepository': u} for u in sorted(repositories)]
    else:
        sites.extend({'@type': 'WebPage', 'url': u, 'name': 'Source repository',
                      'about': {'@id': item['canonicalUrl']}} for u in sorted(repositories))
    if sites:
        ld.setdefault('subjectOf', []).extend(sites)
    if copyright_notices:
        ld['copyrightNotice'] = copyright_notices[0] if len(copyright_notices) == 1 else copyright_notices
    if identifiers:
        ld['identifier'] = identifiers
    page = {'@type': 'WebPage', '@id': item['canonicalUrl'] + '#webpage',
            'url': item['canonicalUrl'], 'mainEntity': {'@id': item['canonicalUrl']}}
    if evidence:
        page['citation'] = evidence
    ld['mainEntityOfPage'] = page
