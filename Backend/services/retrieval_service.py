"""Resolve approved search terms with exact, domain-scoped catalog lookups."""
import re

from services.catalog_service import CatalogService


DOMAIN_ALIASES = {
    "conditions": ("condition", "conditions", "diagnosis", "diagnoses", "condition_occurrence"),
    "drugs": ("drug", "drugs", "medication", "medications", "drug_exposure"),
    "measurements": ("measurement", "measurements", "lab", "labs", "laboratory"),
    "procedures": ("procedure", "procedures", "procedure_occurrence"),
    "devices": ("device", "devices", "device_exposure"),
    "visits": ("visit", "visits", "encounter", "encounters", "visit_occurrence"),
    "demographics": ("demographic", "demographics", "age", "person"),
    "temporal": ("temporal", "timing", "follow-up", "observation_period"),
}
DOMAINS = {alias: name for name, aliases in DOMAIN_ALIASES.items() for alias in aliases}
VOCABULARIES = {
    "SNOMED CT": "SNOMED",
    "SNOMED": "SNOMED",
    "RXNORM": "RxNorm",
    "RXNORM EXTENSION": "RxNorm Extension",
    "LOINC": "LOINC",
    "ICD-10-CM": "ICD10CM",
    "ICD10CM": "ICD10CM",
    "ICD-9-CM": "ICD9CM",
    "ICD9CM": "ICD9CM",
    "CPT4": "CPT4",
    "HCPCS": "HCPCS",
    "OMOP": "OMOP",
}
VOCABULARY_CODE = re.compile(
    r"^(" + "|".join(re.escape(name) for name in VOCABULARIES) + r")[:\s]+([A-Z0-9.\-]+)$",
    re.IGNORECASE,
)
CONDITION_ALIASES = {
    "type 1 diabetes": "Type 1 diabetes mellitus",
    "type 2 diabetes": "Type 2 diabetes mellitus",
    "aki": "Acute kidney injury",
}
SEARCH_STOP_WORDS = {"a", "an", "and", "by", "for", "in", "of", "on", "the", "to", "with"}


def _normalized_label(label):
    return " ".join(re.sub(r"[-‐‑–]", " ", label).casefold().split())


def normalize_domain(domain):
    return DOMAINS.get(str(domain or "").strip().casefold())


class RetrievalService:
    def __init__(self, catalog_service: CatalogService):
        self.catalog = catalog_service

    def resolve_term(self, term, domain):
        """Return exact matches, leaving ambiguous or missing results for review."""
        explicit_code = VOCABULARY_CODE.fullmatch(term)
        if explicit_code:
            label, code = explicit_code.groups()
            vocabulary = VOCABULARIES[label.upper()]
            if vocabulary == "OMOP":
                return self.catalog.find_covered_concepts(domain, concept_id=int(code)) if code.isdecimal() else []
            matches = self.catalog.find_covered_concepts(domain, code=code, vocabulary=vocabulary)
            if matches:
                return matches
            return [
                concept
                for concept_id in self.catalog.find_source_concept_ids(domain, vocabulary, code)
                for concept in self.catalog.find_covered_concepts(domain, concept_id=concept_id)
            ]

        matches = self.catalog.find_covered_concepts(domain, name=term)
        if not matches and domain == "conditions":
            alias = CONDITION_ALIASES.get(term.casefold())
            if alias:
                matches = self.catalog.find_covered_concepts(domain, name=alias)
        return matches

    def suggest_term(self, term, domain, exact):
        """Find domain-scoped alternatives and label which preserve the wording."""
        if exact:
            return [{**concept, "can_approve": True} for concept in exact]
        if VOCABULARY_CODE.fullmatch(term):
            return []

        # Normalizing label formatting preserves the named concept. A word-overlap
        # search can also find other concepts, which need a separate criterion edit.
        label = _normalized_label(term)
        names = self.resolve_term(label, domain) if label != term.casefold() else []
        if names:
            return [{**concept, "can_approve": True} for concept in names]
        words = tuple(dict.fromkeys(
            word for word in re.findall(r"[a-z0-9]+", label) if word not in SEARCH_STOP_WORDS
        ))[:8]
        if not words:
            return []
        return [
            {**concept, "can_approve": _normalized_label(concept["concept_name"]) == label}
            for concept in self.catalog.find_covered_concepts(domain, search_words=words)
        ]
