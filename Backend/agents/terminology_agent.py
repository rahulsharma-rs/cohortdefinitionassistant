"""Find catalog evidence for approved criteria and attach recorded source codes."""
from services.retrieval_service import RetrievalService, normalize_domain


def _criteria(cohort_definition):
    for field, prefix in (("inclusion_criteria", "I"), ("exclusion_criteria", "E")):
        for index, criterion in enumerate(cohort_definition.get(field) or [], 1):
            fields = criterion if isinstance(criterion, dict) else {"description": criterion}
            yield f"{prefix}{index}", {**fields, "id": fields.get("id") or f"{prefix}{index}"}
    index_event = cohort_definition.get("index_event")
    if isinstance(index_event, dict) and index_event.get("description"):
        yield "INDEX", {**index_event, "id": "INDEX"}


def ground(cohort_definition, retrieval_service: RetrievalService, *, review_options=False, approved_choices=None):
    """Resolve each approved term without changing any part of the draft."""
    approved_choices = approved_choices or {}
    grounded = []
    for criterion_key, criterion in _criteria(cohort_definition):
        domain = normalize_domain(criterion.get("domain"))
        description = criterion.get("description", "")
        mapping = {
            "criterion_id": criterion["id"],
            "criterion_description": description,
            "domain": criterion.get("domain", ""),
            "catalog_domain": domain,
            "catalog_terms": [],
            "mapped_concepts": [],
            "issues": [],
            "is_mapped": False,
        }
        if review_options:
            mapping["catalog_review"] = []
        grounded.append(mapping)
        if domain == "demographics":
            _record_issue(mapping, criterion_key, "", "Requires person-level demographic data. The aggregate catalog cannot evaluate eligibility.")
            continue
        if domain == "temporal":
            _record_issue(mapping, criterion_key, "", "Requires patient-level dates and observation periods.")
            continue
        if domain is None:
            _record_issue(mapping, criterion_key, "", "Review which catalog domain applies to this criterion.")
            continue

        # Older drafts may contain a concept name as the entire criterion.
        # Match that name exactly when the approved search-term field is absent.
        terms = criterion.get("catalog_terms", [description])
        if isinstance(terms, str):
            terms = [terms]
        terms = dict.fromkeys(
            " ".join(term.split()) for term in (terms or [])
            if isinstance(term, str) and term.strip()
        ) if isinstance(terms, list) else {}
        mapping["catalog_terms"] = list(terms)
        if not terms:
            _record_issue(mapping, criterion_key, "", "Review the catalog search terms for this criterion.")
            continue

        matched = {}
        for term_index, term in enumerate(terms):
            choice_key = f"{criterion_key}:{term_index}"
            matches = retrieval_service.resolve_term(term, domain)
            if choice_key not in approved_choices and len(matches) == 1:
                matched.setdefault(matches[0]["concept_id"], matches[0])
                continue
            options = (
                retrieval_service.suggest_term(term, domain, matches)
                if review_options or choice_key in approved_choices else []
            )
            if choice_key in approved_choices:
                selection = next((option for option in options if option["can_approve"]
                                  and option["concept_id"] == approved_choices[choice_key]), None)
                if selection:
                    matched[selection["concept_id"]] = {
                        **{field: value for field, value in selection.items() if field != "can_approve"},
                        "match_type": "reviewed",
                    }
                else:
                    _record_issue(mapping, choice_key, term, f'The approved mapping for “{term}” is no longer available.')
            elif matches:
                _record_issue(mapping, choice_key, term, f'Multiple catalog concepts match “{term}”.', options)
            else:
                _record_issue(mapping, choice_key, term, f'No exact catalog match for “{term}”.', options)
        mapping["mapped_concepts"] = list(matched.values())
        mapping["is_mapped"] = not mapping["issues"]
    return grounded


def _record_issue(mapping, issue_id, term, message, options=()):
    mapping["issues"].append(message)
    if "catalog_review" in mapping:
        mapping["catalog_review"].append({
            "id": issue_id,
            "criterion_id": mapping["criterion_id"],
            "criterion_description": mapping["criterion_description"],
            "domain": mapping["catalog_domain"],
            "term": term,
            "reason": message,
            "options": list(options),
        })


def run(cohort_definition, retrieval_service: RetrievalService, *, grounded=None):
    """Add ICD source codes and i2b2 paths to the verified OMOP concepts."""
    if grounded is None:
        grounded = ground(cohort_definition, retrieval_service)

    catalog = retrieval_service.catalog
    condition_ids = {
        concept["concept_id"]
        for mapping in grounded if mapping["catalog_domain"] == "conditions"
        for concept in mapping["mapped_concepts"]
    }
    condition_codes = catalog.read_condition_icd_codes(condition_ids)
    mappings = []
    for mapping in grounded:
        domain = mapping["catalog_domain"]
        mapped_concepts = []
        for concept in mapping["mapped_concepts"]:
            source_codes = (
                condition_codes.get(concept["concept_id"], {}) if domain == "conditions" else {}
            )
            icd10 = source_codes.get("ICD10CM", [])
            vocabulary, code = concept["vocabulary_id"], concept["concept_code"]
            mapped_concepts.append({
                **concept,
                "icd10cm_source_codes": icd10,
                "icd9cm_source_codes": [] if icd10 else source_codes.get("ICD9CM", []),
                "i2b2_mapping": catalog.i2b2.match(domain, vocabulary, code, source_codes),
                "match_type": concept.get("match_type", "exact"),
                "patient_count": concept["distinct_persons"],
            })
        mappings.append({**mapping, "mapped_concepts": mapped_concepts})

    return {
        "terminology_mappings": mappings,
        "total_criteria_mapped": len(mappings),
        "fully_mapped": sum(mapping["is_mapped"] for mapping in mappings),
    }
