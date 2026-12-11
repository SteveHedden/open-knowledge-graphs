"""Deterministic, network-free classifier for KG Jobs.

Loads match terms and strengths from vocabularies/kg-jobs.ttl -- the
vocabulary is never duplicated as source-code constants -- and
classifies job-posting records as qualified / review / not_match with
field-level, explainable evidence.

Rules:
  qualified  -- at least one unnegated "strong" concept match. A match on
                a term marked kgjobs:requiresCorroboration counts as strong
                only when another concept also has unnegated evidence in
                the record; otherwise it is contextual.
  review     -- no strong match, but at least two distinct unnegated
                "contextual" concept matches.
  not_match  -- otherwise.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

from rdf_context import analyze_rdf

from rdflib import RDF, Graph, Namespace

KGJOBS = Namespace("https://openknowledgegraphs.com/jobs/ontology#")
SKOS = Namespace("http://www.w3.org/2004/02/skos/core#")

FIELD_ORDER = ("title", "description", "qualifications", "responsibilities")

# Negation cue words checked in the clause immediately preceding a match.
NEGATION_CUES = (
    "no", "not", "without", "excluding", "except", "never",
    "n't", "isn't", "aren't", "don't", "doesn't", "won't", "wasn't",
)

_SENTENCE_BOUNDARY = re.compile(r"[.!?;\n]")
_NEGATION_WINDOW_CHARS = 60


@dataclass(frozen=True)
class MatchTerm:
    text: str
    case_sensitive: bool
    concept_uri: str
    concept_label: str
    concept_scheme: str
    strength: str  # "strong" or "contextual"
    requires_corroboration: bool = False
    fields: tuple[str, ...] = ()  # empty: every field in FIELD_ORDER


@dataclass(frozen=True)
class Evidence:
    concept_uri: str
    concept_label: str
    concept_scheme: str
    strength: str
    matched_phrase: str
    source_field: str
    negated: bool


def normalize(text: str | None) -> str:
    """Deterministic text normalization: Unicode NFC, collapsed whitespace."""
    text = unicodedata.normalize("NFC", text or "")
    return re.sub(r"\s+", " ", text).strip()


def load_match_terms(vocab_path: Path) -> list[MatchTerm]:
    graph = Graph()
    graph.parse(vocab_path, format="turtle")

    scheme_labels: dict[str, str] = {}
    for scheme in graph.subjects(RDF.type, SKOS.ConceptScheme):
        label = graph.value(scheme, SKOS.prefLabel)
        scheme_labels[str(scheme)] = str(label) if label is not None else str(scheme)

    terms: list[MatchTerm] = []
    for concept in graph.subjects(RDF.type, SKOS.Concept):
        pref_label = graph.value(concept, SKOS.prefLabel)
        strength = graph.value(concept, KGJOBS.matchStrength)
        scheme = graph.value(concept, SKOS.inScheme)
        if pref_label is None or strength is None or scheme is None:
            continue
        scheme_label = scheme_labels.get(str(scheme), str(scheme))
        for term_node in graph.objects(concept, KGJOBS.hasMatchTerm):
            term_text = graph.value(term_node, KGJOBS.termText)
            case_sensitive = graph.value(term_node, KGJOBS.caseSensitive)
            if term_text is None or case_sensitive is None:
                continue
            corroboration = graph.value(term_node, KGJOBS.requiresCorroboration)
            fields = tuple(sorted(str(f) for f in graph.objects(term_node, KGJOBS.matchField)))
            unknown = set(fields) - set(FIELD_ORDER)
            if unknown:
                raise ValueError(f"unknown kgjobs:matchField {sorted(unknown)} on term {term_text!r}")
            terms.append(
                MatchTerm(
                    text=str(term_text),
                    case_sensitive=bool(case_sensitive),
                    concept_uri=str(concept),
                    concept_label=str(pref_label),
                    concept_scheme=scheme_label,
                    strength=str(strength),
                    requires_corroboration=bool(corroboration is not None and corroboration.toPython()),
                    fields=fields,
                )
            )

    # Sort by (concept URI, term text) so match order never depends on
    # rdflib's internal graph iteration order -- required for
    # deterministic evidence output.
    terms.sort(key=lambda t: (t.concept_uri, t.text))
    return terms


def _term_pattern(term: MatchTerm) -> re.Pattern:
    flags = 0 if term.case_sensitive else re.IGNORECASE
    return re.compile(r"\b" + re.escape(term.text) + r"\b", flags)


def _is_negated(text: str, match_start: int) -> bool:
    window_start = max(0, match_start - _NEGATION_WINDOW_CHARS)
    window = text[window_start:match_start]
    boundaries = [m.end() for m in _SENTENCE_BOUNDARY.finditer(window)]
    clause_start = boundaries[-1] if boundaries else 0
    clause = window[clause_start:].lower()
    return any(re.search(r"\b" + re.escape(cue) + r"\b", clause) for cue in NEGATION_CUES)


def find_evidence(record: dict, terms: Iterable[MatchTerm]) -> list[Evidence]:
    evidence: list[Evidence] = []
    uncorroborated: set[int] = set()
    terms = list(terms)
    normalized = {field: normalize(record.get(field)) for field in FIELD_ORDER}
    decisions = analyze_rdf(record)
    senses = {}
    for field in FIELD_ORDER:
        rows = [d for d in decisions if d['field'] == field]
        if rows:
            # Whitespace normalization keeps occurrence order but changes offsets.
            # Analyze original clause boundaries, then map each occurrence separately.
            for match, decision in zip(re.finditer(r'\bRDF\b', normalized[field]), rows, strict=True):
                senses[(field, match.start(), match.end())] = decision['sense']
    for field in FIELD_ORDER:
        raw = record.get(field)
        if not raw:
            continue
        text = normalized[field]
        for term in terms:
            if term.fields and field not in term.fields:
                continue
            pattern = _term_pattern(term)
            for m in pattern.finditer(text):
                sense = senses.get((field, m.start(), m.end())) if term.concept_label == 'RDF' else None
                if sense in ('robotics', 'fuel'):
                    continue
                if term.requires_corroboration:
                    uncorroborated.add(len(evidence))
                evidence.append(
                    Evidence(
                        concept_uri=term.concept_uri,
                        concept_label=term.concept_label,
                        concept_scheme=term.concept_scheme,
                        strength='contextual' if sense == 'ambiguous' else term.strength,
                        matched_phrase=text[m.start():m.end()],
                        source_field=field,
                        negated=_is_negated(normalized[field], m.start()),
                    )
                )
    if uncorroborated:
        evidence = _apply_corroboration(evidence, uncorroborated)
    evidence.sort(key=lambda e: (FIELD_ORDER.index(e.source_field), e.concept_uri, e.matched_phrase))
    return evidence


def _apply_corroboration(evidence: list[Evidence], flagged: set[int]) -> list[Evidence]:
    """Downgrade corroboration-required matches when nothing else supports them.

    Support is any unnegated evidence from a term that does not itself require
    corroboration: another concept, or another term of the same concept (for
    example "Web Ontology Language" alongside "OWL").
    """
    if any(i not in flagged and not e.negated for i, e in enumerate(evidence)):
        return evidence
    return [
        Evidence(e.concept_uri, e.concept_label, e.concept_scheme, "contextual",
                 e.matched_phrase, e.source_field, e.negated)
        if i in flagged else e
        for i, e in enumerate(evidence)
    ]


def classify(evidence: list[Evidence]) -> str:
    positive = [e for e in evidence if not e.negated]
    strong_concepts = {e.concept_uri for e in positive if e.strength == "strong"}
    if strong_concepts:
        return "qualified"
    contextual_concepts = {e.concept_uri for e in positive if e.strength == "contextual"}
    if len(contextual_concepts) >= 2:
        return "review"
    return "not_match"


def matched_concept_names(evidence: list[Evidence], vocab_base: str) -> list[str]:
    """Distinct unnegated concept local names, for comparing against fixture expectations."""
    names = {
        e.concept_uri[len(vocab_base):]
        for e in evidence
        if not e.negated and e.concept_uri.startswith(vocab_base)
    }
    return sorted(names)
