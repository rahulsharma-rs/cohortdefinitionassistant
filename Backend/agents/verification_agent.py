"""Report what exact OMOP catalog coverage establishes about an approved draft."""


def run(terminology_mappings):
    criteria = []
    for mapping in terminology_mappings.get("terminology_mappings", []):
        concepts = mapping["mapped_concepts"]
        issues = list(mapping["issues"])
        if any(concept.get("concept_class_id") == "Ingredient" for concept in concepts):
            issues.append("The ingredient is in the catalog. Confirm qualifying drug products through OMOP vocabulary relationships before counting exposures.")

        if mapping["is_mapped"]:
            status = "SUPPORTED"
        elif concepts or mapping["catalog_domain"] in ("demographics", "temporal"):
            status = "PARTIALLY_SUPPORTED"
        else:
            status = "NEEDS_MODIFICATION"

        criteria.append({
            "criterion_id": mapping["criterion_id"],
            "criterion_description": mapping["criterion_description"],
            "status": status,
            "issues": issues,
            "matched_concepts": concepts,
        })

    return {
        "criteria_verification": criteria,
        "overall_status": "PARTIALLY_SUPPORTED" if criteria else "NOT_SUPPORTED",
        "summary": (
            "Supported criteria have exact concepts with records in the catalog. "
            "Catalog patient counts are per concept. Evaluating eligibility, event order, "
            "follow-up, and the combined cohort size requires a patient-level OMOP query."
        ),
    }
