"""Review a cohort draft, then ground it in observed catalog evidence."""
import json
from pathlib import Path
from typing import TypedDict
from langgraph.graph import StateGraph, START, END

from agents import (
    inference_agent,
    expansion_agent,
    drafting_agent,
    terminology_agent,
    verification_agent,
)
from services.catalog_service import CatalogService
from services.retrieval_service import RetrievalService
from config import Config


# ── State Schema ──────────────────────────────────────────────────────────────

class CohortState(TypedDict):
    """State flowing through the cohort refinement graph."""
    user_input: str
    study_inference: dict
    expanded_criteria: dict
    cohort_definition: dict
    catalog_choices: dict[str, int]
    grounded_criteria: list
    terminology_mappings: dict
    verification_results: dict
    targeted_domains: list  # List of {domain, csv_id, reason}
    revision_history: list
    reasoning_steps: list
    status: str
    error: str


# ── Shared services (initialized once) ───────────────────────────────────────
import threading

_services = None
_services_lock = threading.Lock()


def set_catalog_services(catalog):
    """Reuse the app worker's catalog service."""
    global _services
    _services = (catalog, RetrievalService(catalog))


def _init_services():
    if _services is None:
        with _services_lock:
            if _services is None:
                catalog = CatalogService()
                set_catalog_services(catalog)
    return _services


# ── Node Functions ────────────────────────────────────────────────────────────

def inference_node(state: CohortState, *, review=None) -> dict:
    """Run study inference agent."""
    try:
        result = inference_agent.run(state["user_input"], review=review)
        # Build detailed summary
        parts = [f"Study type: {result.get('study_type', 'Unknown')}."]
        if result.get('target_population'):
            parts.append(f"Target population: {result['target_population']}.")
        if result.get('primary_outcome'):
            parts.append(f"Primary outcome: {result['primary_outcome']}.")
        if result.get('key_variables'):
            vars_list = result['key_variables'] if isinstance(result['key_variables'], list) else [result['key_variables']]
            parts.append(f"Key variables: {', '.join(str(v) for v in vars_list[:5])}.")
        return {
            "study_inference": result,
            "reasoning_steps": state["reasoning_steps"] + [{
                "step": "Study Inference",
                "status": "completed",
                "summary": " ".join(parts),
            }],
            "status": "inference_complete",
        }
    except Exception as e:
        return {
            "error": f"Inference failed: {str(e)}",
            "reasoning_steps": state["reasoning_steps"] + [{
                "step": "Study Inference",
                "status": "failed",
                "summary": str(e),
            }],
        }


def expansion_node(state: CohortState, *, review=None) -> dict:
    """Run criteria expansion agent."""
    catalog_svc, _ = _init_services()
    try:
        domain_summary = catalog_svc.get_domain_summary()
        catalog_desc = catalog_svc.get_catalog_description()
        source_files = ", ".join(sorted(path.name for path in Path(Config.CATALOG_DIR).glob("*.csv")))
        summary_text = (
            f"EHR Catalog Summary:\n{json.dumps(domain_summary[:10], indent=2)}\n\n"
            f"Catalog Description:\n{catalog_desc[:3000]}\n\n"
            f"Available catalog files:\n{source_files}"
        )

        result = expansion_agent.run(
            state["user_input"],
            state["study_inference"],
            summary_text,
            review=review,
        )
        # Build detailed summary of what was expanded
        targeted = result.get("targeted_csvs", [])
        domain_names = [t.get("dimension", t.get("csv_id", "unknown")) for t in targeted]
        summary_parts = []
        # List the dimensions that were identified
        if domain_names:
            summary_parts.append(f"Identified {len(domain_names)} EHR catalog domains: {', '.join(domain_names)}.")
        # Summarize expanded criteria dimensions
        dim_details = []
        if result.get("conditions", {}).get("inclusion"):
            dim_details.append(f"conditions ({len(result['conditions']['inclusion'])} inclusion)")
        if result.get("medications", {}).get("inclusion"):
            dim_details.append(f"medications ({len(result['medications']['inclusion'])} inclusion)")
        if result.get("measurements", {}).get("criteria"):
            dim_details.append(f"measurements ({len(result['measurements']['criteria'])})")
        if result.get("procedures", {}).get("inclusion"):
            dim_details.append(f"procedures ({len(result['procedures']['inclusion'])} inclusion)")
        if result.get("demographics"):
            demo = result["demographics"]
            demo_bits = []
            if demo.get("age_range"): demo_bits.append(f"age {demo['age_range']}")
            if demo.get("gender"): demo_bits.append(f"gender: {demo['gender']}")
            if demo_bits:
                dim_details.append(f"demographics ({', '.join(demo_bits)})")
        if result.get("outcomes", {}).get("primary"):
            dim_details.append(f"primary outcome: {result['outcomes']['primary']}")
        if dim_details:
            summary_parts.append(f"Expanded criteria across: {'; '.join(dim_details)}.")
        return {
            "expanded_criteria": result,
            "targeted_domains": targeted,
            "reasoning_steps": state["reasoning_steps"] + [{
                "step": "Criteria Expansion",
                "status": "completed",
                "summary": " ".join(summary_parts) if summary_parts else f"Expanded criteria across {len(targeted)} domains.",
            }],
            "status": "expansion_complete",
        }
    except Exception as e:
        return {
            "error": f"Expansion failed: {str(e)}",
            "reasoning_steps": state["reasoning_steps"] + [{
                "step": "Criteria Expansion",
                "status": "failed",
                "summary": str(e),
            }],
        }


def drafting_node(state: CohortState, *, review=None) -> dict:
    """Run cohort drafting agent."""
    try:
        result = drafting_agent.run(
            state["user_input"],
            state["study_inference"],
            state["expanded_criteria"],
            review=review,
        )
        # Build detailed summary of the draft
        inc = result.get("inclusion_criteria", [])
        exc = result.get("exclusion_criteria", [])
        summary_parts = []
        summary_parts.append(f"Drafted cohort with {len(inc)} inclusion and {len(exc)} exclusion criteria.")
        # List the criteria names
        inc_names = [c.get('description', c.get('id', str(c)))[:80] if isinstance(c, dict) else str(c)[:80] for c in inc[:6]]
        if inc_names:
            summary_parts.append(f"Inclusion: {'; '.join(inc_names)}.")
        exc_names = [c.get('description', c.get('id', str(c)))[:80] if isinstance(c, dict) else str(c)[:80] for c in exc[:4]]
        if exc_names:
            summary_parts.append(f"Exclusion: {'; '.join(exc_names)}.")
        if result.get("index_event", {}).get("description"):
            summary_parts.append(f"Index event: {result['index_event']['description'][:100]}.")
        if result.get("study_objective"):
            summary_parts.append(f"Objective: {result['study_objective'][:120]}.")
        return {
            "cohort_definition": result,
            "reasoning_steps": state["reasoning_steps"] + [{
                "step": "Initial Draft",
                "status": "completed",
                "summary": " ".join(summary_parts),
            }],
            "status": "drafting_complete",
        }
    except Exception as e:
        return {
            "error": f"Drafting failed: {str(e)}",
            "reasoning_steps": state["reasoning_steps"] + [{
                "step": "Cohort Drafting",
                "status": "failed",
                "summary": str(e),
            }],
        }


def build_catalog_review(cohort_definition):
    """Check a draft for unresolved terms before final approval."""
    _, retrieval = _init_services()
    mappings = terminology_agent.ground(cohort_definition, retrieval, review_options=True)
    return [issue for mapping in mappings for issue in mapping["catalog_review"]]


def refinement_node(state: CohortState) -> dict:
    """Resolve the approved search terms against their catalog domains."""
    _, retrieval = _init_services()
    grounded = terminology_agent.ground(
        state["cohort_definition"], retrieval, approved_choices=state.get("catalog_choices"),
    )
    found = sum(bool(criterion["mapped_concepts"]) for criterion in grounded)
    return {
        "grounded_criteria": grounded,
        "reasoning_steps": state["reasoning_steps"] + [{
            "step": "Catalog Grounding",
            "status": "completed",
            "summary": f"Found catalog concepts for {found} of {len(grounded)} criteria and index events.",
        }],
        "status": "refinement_finished",
    }


def terminology_node(state: CohortState) -> dict:
    """Attach source codes using the resolved standard concept IDs."""
    _, retrieval = _init_services()
    result = terminology_agent.run(
        state["cohort_definition"], retrieval, grounded=state["grounded_criteria"],
    )
    return {
        "terminology_mappings": result,
        "reasoning_steps": state["reasoning_steps"] + [{
            "step": "Terminology Mapping",
            "status": "completed",
            "summary": "Checked mapped concepts for recorded ICD source codes and i2b2 ontology paths.",
        }],
        "status": "terminology_complete",
    }


def verification_node(state: CohortState) -> dict:
    """Evaluate catalog coverage for the same concepts shown in the results."""
    result = verification_agent.run(state["terminology_mappings"])
    return {
        "verification_results": result,
        "reasoning_steps": state["reasoning_steps"] + [{
            "step": "Catalog Verification",
            "status": "completed",
            "summary": result["summary"],
        }],
        "status": "verification_complete",
    }


def readiness_node(state: CohortState) -> dict:
    """Record unresolved evidence without changing approved eligibility rules."""
    criteria = state["verification_results"]["criteria_verification"]
    issues = [f'{item["criterion_id"]} {issue}' for item in criteria for issue in item["issues"]]
    issues = ["The approved cohort definition is preserved.", *issues]
    return {
        "reasoning_steps": state["reasoning_steps"] + [{
            "step": "Cohort Readiness",
            "status": "completed",
            "summary": " ".join(issues),
        }],
        "status": "readiness_complete",
    }


def finalize_node(state: CohortState) -> dict:
    """Return the definition and its catalog evidence."""
    return {
        "status": "finalized",
        "reasoning_steps": state["reasoning_steps"] + [{
            "step": "Finalization",
            "status": "completed",
            "summary": "Prepared the cohort definition and catalog evidence for review.",
        }],
    }


def build_graph(*, approved_draft=False):
    """Run only read-only catalog checks after drafting."""
    graph = StateGraph(CohortState)
    if not approved_draft:
        graph.add_node("inference", inference_node)
        graph.add_node("expansion", expansion_node)
        graph.add_node("drafting", drafting_node)

    graph.add_node("refinement", refinement_node)
    graph.add_node("terminology", terminology_node)
    graph.add_node("verification", verification_node)
    graph.add_node("readiness", readiness_node)
    graph.add_node("finalize", finalize_node)
    nodes = ["refinement", "terminology", "verification", "readiness", "finalize"]
    if not approved_draft:
        nodes = ["inference", "expansion", "drafting", *nodes]
    graph.add_edge(START, nodes[0])
    for current, following in zip(nodes, nodes[1:]):
        graph.add_edge(current, following)
    graph.add_edge(nodes[-1], END)
    return graph.compile()


def initial_cohort_state(user_input: str) -> CohortState:
    return CohortState(
        user_input=user_input,
        study_inference={},
        expanded_criteria={},
        cohort_definition={},
        catalog_choices={},
        grounded_criteria=[],
        terminology_mappings={},
        verification_results={},
        targeted_domains=[],
        revision_history=[],
        reasoning_steps=[],
        status="started",
        error="",
    )

def run_cohort_refinement(user_input: str):
    """Stream the full workflow for existing programmatic callers."""
    yield from build_graph().stream(initial_cohort_state(user_input))


def run_approved_refinement(state: CohortState):
    """Stream the automatic stages using the exact reviewed draft and plan."""
    yield from build_graph(approved_draft=True).stream(state)
