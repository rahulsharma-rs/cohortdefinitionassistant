"""
LangGraph orchestration for the cohort refinement workflow.

Workflow:
  user_input → inference → expansion → drafting → terminology → verification
                                                                    ├── supported → finalize
                                                                    └── unsupported → revision → (loop back to drafting)
"""
import json
from typing import TypedDict, Annotated, Any
from langgraph.graph import StateGraph, END

from agents import (
    inference_agent,
    expansion_agent,
    drafting_agent,
    terminology_agent,
    verification_agent,
    revision_agent,
)
from services.catalog_service import CatalogService
from services.vector_service import VectorService
from services.retrieval_service import RetrievalService
from config import Config


# ── State Schema ──────────────────────────────────────────────────────────────

class CohortState(TypedDict):
    """State flowing through the cohort refinement graph."""
    user_input: str
    study_inference: dict
    expanded_criteria: dict
    cohort_definition: dict
    terminology_mappings: dict
    verification_results: dict
    targeted_domains: list  # List of {domain, csv_id, reason}
    refinement_index: int   # Current domain being refined
    revision_history: list
    reasoning_steps: list
    iteration: int
    max_iterations: int
    status: str
    error: str


# ── Shared services (initialized once) ───────────────────────────────────────
import threading

_catalog_service = None
_vector_service = None
_retrieval_service = None
_services_lock = threading.Lock()


def _init_services():
    global _catalog_service, _vector_service, _retrieval_service
    if _catalog_service is not None:
        return _catalog_service, _vector_service, _retrieval_service
    with _services_lock:
        # Double-check after acquiring lock
        if _catalog_service is None:
            _catalog_service = CatalogService()
            _vector_service = VectorService()
            if not _vector_service.is_built:
                _vector_service.build_index()
            _retrieval_service = RetrievalService(_catalog_service, _vector_service)
    return _catalog_service, _vector_service, _retrieval_service


# ── Node Functions ────────────────────────────────────────────────────────────

def inference_node(state: CohortState) -> dict:
    """Run study inference agent."""
    try:
        result = inference_agent.run(state["user_input"])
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


def expansion_node(state: CohortState) -> dict:
    """Run criteria expansion agent."""
    catalog_svc, _, _ = _init_services()
    try:
        domain_summary = catalog_svc.get_domain_summary()
        catalog_desc = catalog_svc.get_catalog_description()
        summary_text = f"EHR Catalog Summary:\n{json.dumps(domain_summary[:10], indent=2)}\n\nCatalog Description:\n{catalog_desc[:3000]}"

        result = expansion_agent.run(
            state["user_input"],
            state["study_inference"],
            summary_text,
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


def drafting_node(state: CohortState) -> dict:
    """Run cohort drafting agent."""
    try:
        result = drafting_agent.run(
            state["user_input"],
            state["study_inference"],
            state["expanded_criteria"],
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
            "refinement_index": 0,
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


def refinement_node(state: CohortState) -> dict:
    """Run sequential refinement for a specific domain."""
    from agents import refinement_agent
    catalog_svc, _, retrieval_svc = _init_services()
    
    idx = state["refinement_index"]
    domains = state["targeted_domains"]
    
    if idx >= len(domains):
        return {"status": "refinement_finished"}
        
    target = domains[idx]
    domain_name = target.get("dimension", "general")
    csv_id = target.get("csv_id", "unknown")
    
    try:
        # Get description for this specific CSV if possible, or use general
        catalog_desc = catalog_svc.get_catalog_description()
        
        result = refinement_agent.run(
            state["cohort_definition"],
            domain_name,
            f"CSV: {csv_id}. Reason: {target.get('reason')}",
            retrieval_svc
        )
        
        updated_def = result.get("updated_cohort_definition", state["cohort_definition"])
        
        return {
            "cohort_definition": updated_def,
            "refinement_index": idx + 1,
            "reasoning_steps": state["reasoning_steps"] + [{
                "step": f"Refinement: {domain_name}",
                "status": "completed",
                "summary": f"Grounded criteria into {csv_id}. {result.get('refinement_thinking', '')}",
            }],
            "status": "refining",
        }
    except Exception as e:
        return {
            "refinement_index": idx + 1,
            "reasoning_steps": state["reasoning_steps"] + [{
                "step": f"Refinement: {domain_name}",
                "status": "skipped",
                "summary": f"Failed to refine: {str(e)}",
            }],
        }


def terminology_node(state: CohortState) -> dict:
    """Run terminology mapping agent."""
    _, _, retrieval_svc = _init_services()
    try:
        result = terminology_agent.run(
            state["cohort_definition"],
            retrieval_svc,
        )
        # Build detailed summary listing mapped criteria
        mappings_list = result.get("terminology_mappings", [])
        mapped_details = []
        for m in mappings_list:
            cid = m.get("criterion_id", "")
            desc = m.get("criterion_description", "")[:60]
            concepts = m.get("mapped_concepts", [])
            if concepts:
                top = concepts[0]
                vocab = top.get("vocabulary_id", "")
                code = top.get("concept_code", "")
                mapped_details.append(f"{cid} ({desc}) → {vocab} {code}")
            else:
                mapped_details.append(f"{cid} ({desc}) → no match")
        summary = f"Mapped {result.get('fully_mapped', 0)}/{result.get('total_criteria_mapped', 0)} criteria to standard vocabularies."
        if mapped_details:
            summary += " Mappings: " + "; ".join(mapped_details[:8]) + "."
        return {
            "terminology_mappings": result,
            "reasoning_steps": state["reasoning_steps"] + [{
                "step": "Terminology Mapping",
                "status": "completed",
                "summary": summary,
            }],
            "status": "terminology_complete",
        }
    except Exception as e:
        return {
            "error": f"Terminology mapping failed: {str(e)}",
            "reasoning_steps": state["reasoning_steps"] + [{
                "step": "Terminology Mapping",
                "status": "failed",
                "summary": str(e),
            }],
        }


def verification_node(state: CohortState) -> dict:
    """Run EHR verification agent."""
    catalog_svc, _, retrieval_svc = _init_services()
    try:
        domain_summary = catalog_svc.get_domain_summary()
        catalog_desc = catalog_svc.get_catalog_description()
        summary_text = f"Domain Summary:\n{json.dumps(domain_summary[:10], indent=2)}\n\nCatalog:\n{catalog_desc[:2000]}"

        result = verification_agent.run(
            state["cohort_definition"],
            state["terminology_mappings"],
            retrieval_svc,
            summary_text,
        )
        # Build detailed verification summary
        overall = result.get('overall_status', 'Unknown')
        crit_verif = result.get('criteria_verification', [])
        supported = [c for c in crit_verif if c.get('status', '').upper() == 'SUPPORTED']
        unsupported = [c for c in crit_verif if 'NOT' in c.get('status', '').upper()]
        partial = [c for c in crit_verif if 'PARTIAL' in c.get('status', '').upper()]
        summary_parts = [f"Overall status: {overall}."]
        if supported:
            names = [f"{c.get('criterion_id', '')} — {c.get('criterion_description', '')[:50]}" for c in supported]
            summary_parts.append(f"Supported ({len(supported)}): {', '.join(names)}.")
        if partial:
            names = [f"{c.get('criterion_id', '')} — {c.get('criterion_description', '')[:50]}" for c in partial]
            summary_parts.append(f"Partially supported ({len(partial)}): {'; '.join(names)}.")
        if unsupported:
            names = [f"{c.get('criterion_id', '')} — {c.get('criterion_description', '')[:50]}" for c in unsupported]
            summary_parts.append(f"Not supported ({len(unsupported)}): {'; '.join(names)}.")
        if result.get('summary'):
            summary_parts.append(result['summary'])
        return {
            "verification_results": result,
            "reasoning_steps": state["reasoning_steps"] + [{
                "step": "Final EHR Verification",
                "status": "completed",
                "summary": " ".join(summary_parts),
            }],
            "status": "verification_complete",
        }
    except Exception as e:
        return {
            "error": f"Verification failed: {str(e)}",
            "reasoning_steps": state["reasoning_steps"] + [{
                "step": "EHR Verification",
                "status": "failed",
                "summary": str(e),
            }],
        }


def revision_node(state: CohortState) -> dict:
    """Run revision agent to fix unsupported criteria."""
    catalog_svc, _, _ = _init_services()
    try:
        domain_summary = catalog_svc.get_domain_summary()
        catalog_desc = catalog_svc.get_catalog_description()
        summary_text = f"Domain Summary:\n{json.dumps(domain_summary[:10], indent=2)}\n\n{catalog_desc[:2000]}"

        result = revision_agent.run(
            state["cohort_definition"],
            state["verification_results"],
            summary_text,
        )

        revised_def = result.get("revised_definition", state["cohort_definition"])
        changes = result.get("changes_made", [])

        # Build detailed revision summary
        summary_parts = [f"Made {len(changes)} revision(s)."]
        
        # Build a lookup for criterion descriptions from the draft
        crit_lookup = {}
        inc = state.get("cohort_definition", {}).get("inclusion_criteria", [])
        exc = state.get("cohort_definition", {}).get("exclusion_criteria", [])
        for crit in inc + exc:
            if isinstance(crit, dict):
                crit_lookup[crit.get("id")] = crit.get("description", "")
        
        for change in changes[:5]:
            if isinstance(change, dict):
                cid = change.get('criterion_id', '')
                desc = crit_lookup.get(cid, "")
                desc_str = f" ({desc[:40]}...)" if desc else ""
                action = change.get('action', change.get('change', ''))
                reason = change.get('reason', '')
                summary_parts.append(f"{cid}{desc_str}: {action}" + (f" (reason: {reason[:80]})" if reason else ""))
            elif isinstance(change, str):
                summary_parts.append(change[:120])
        remaining = result.get("remaining_issues", [])
        if remaining:
            remaining_text = [str(r)[:60] if isinstance(r, str) else r.get('issue', str(r))[:60] for r in remaining[:3]]
            summary_parts.append(f"Remaining issues: {'; '.join(remaining_text)}.")
        return {
            "cohort_definition": revised_def,
            "revision_history": state["revision_history"] + [{
                "iteration": state["iteration"],
                "changes": changes,
                "remaining_issues": remaining,
            }],
            "reasoning_steps": state["reasoning_steps"] + [{
                "step": f"Revision (iteration {state['iteration']})",
                "status": "completed",
                "summary": " ".join(summary_parts),
            }],
            "iteration": state["iteration"] + 1,
            "status": "revision_complete",
        }
    except Exception as e:
        return {
            "error": f"Revision failed: {str(e)}",
            "reasoning_steps": state["reasoning_steps"] + [{
                "step": f"Revision (iteration {state['iteration']})",
                "status": "failed",
                "summary": str(e),
            }],
        }


def finalize_node(state: CohortState) -> dict:
    """Finalize the cohort definition."""
    return {
        "status": "finalized",
        "reasoning_steps": state["reasoning_steps"] + [{
            "step": "Finalization",
            "status": "completed",
            "summary": "Cohort definition finalized and grounded in real EHR data.",
        }],
    }


# ── Routing ───────────────────────────────────────────────────────────────────

def should_refine(state: CohortState) -> str:
    """Decide whether to continue refinement or move to terminology."""
    if state["refinement_index"] < len(state["targeted_domains"]):
        return "refine"
    return "terminology"


def should_revise(state: CohortState) -> str:
    """Decide whether to revise or finalize based on verification."""
    if state.get("error"):
        return "finalize"

    verification = state.get("verification_results", {})
    overall_status = verification.get("overall_status", "SUPPORTED")

    if overall_status == "SUPPORTED":
        return "finalize"

    if state["iteration"] >= state["max_iterations"]:
        return "finalize"

    # Stop early if the last revision iteration made no changes
    if state["revision_history"] and len(state["revision_history"][-1].get("changes", [])) == 0:
        return "finalize"

    return "revise"


# ── Graph Construction ────────────────────────────────────────────────────────

def build_graph():
    """Build and compile the LangGraph cohort refinement graph."""
    graph = StateGraph(CohortState)

    # Add nodes
    graph.add_node("inference", inference_node)
    graph.add_node("expansion", expansion_node)
    graph.add_node("drafting", drafting_node)
    graph.add_node("refinement", refinement_node)
    graph.add_node("terminology", terminology_node)
    graph.add_node("verification", verification_node)
    graph.add_node("revision", revision_node)
    graph.add_node("finalize", finalize_node)

    # Add edges
    graph.set_entry_point("inference")
    graph.add_edge("inference", "expansion")
    graph.add_edge("expansion", "drafting")
    
    # Sequential Refinement Loop
    graph.add_conditional_edges(
        "drafting",
        should_refine,
        {"refine": "refinement", "terminology": "terminology"}
    )
    graph.add_conditional_edges(
        "refinement",
        should_refine,
        {"refine": "refinement", "terminology": "terminology"}
    )

    graph.add_edge("terminology", "verification")

    # Conditional: revise or finalize
    graph.add_conditional_edges(
        "verification",
        should_revise,
        {
            "revise": "revision",
            "finalize": "finalize",
        },
    )

    # After revision, loop back to terminology mapping
    graph.add_edge("revision", "terminology")

    # Finalize ends the graph
    graph.add_edge("finalize", END)

    return graph.compile()


def run_cohort_refinement(user_input: str):
    """
    Run the full cohort refinement workflow.

    Args:
        user_input: Natural language cohort definition.

    Yields:
        State updates as the workflow progresses.
    """
    graph = build_graph()

    initial_state = CohortState(
        user_input=user_input,
        study_inference={},
        expanded_criteria={},
        cohort_definition={},
        terminology_mappings={},
        verification_results={},
        targeted_domains=[],
        refinement_index=0,
        revision_history=[],
        reasoning_steps=[],
        iteration=0,
        max_iterations=Config.MAX_REVISION_ITERATIONS,
        status="started",
        error="",
    )

    # Stream state updates
    for state_update in graph.stream(initial_state):
        yield state_update
