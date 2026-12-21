"""Store paused cohort reviews so any app worker can continue them."""
from contextlib import closing
import json
import secrets
import time

from database.db import get_connection
from graphs.cohort_graph import build_catalog_review, drafting_node, expansion_node, inference_node


STAGES = {
    "inference": (inference_node, "study_inference", "expansion"),
    "expansion": (expansion_node, "expanded_criteria", "drafting"),
    "drafting": (drafting_node, "cohort_definition", None),
}
REVIEW_TTL_SECONDS = 2 * 60 * 60
PRIVATE_FIELDS = {"reasoning_chain", "csv_selection_thinking", "thinking_process", "raw_response"}


def prepare_review(stage, state, correction=None):
    node, field, _ = STAGES[stage]
    feedback = None
    if correction is not None:
        feedback = {"previous_proposal": state[field], "user_correction": correction}
        # Replace this stage's original summary with the revised one.
        state = {**state, "reasoning_steps": state["reasoning_steps"][:-1]}
    update = node(state, review=feedback)
    proposal = update.get(field)
    if not proposal or "raw_response" in proposal or update.get("error"):
        raise ValueError(update.get("error") or f"{stage} returned an incomplete proposal")
    prepared = {**state, **update}
    if stage == "drafting":
        issues = build_catalog_review(proposal)
        prior_issues = {issue["id"]: issue for issue in state.get("catalog_review", [])}
        prior_choices = state.get("catalog_choices", {})
        prepared["catalog_review"] = issues
        prepared["catalog_choices"] = {
            issue["id"]: prior_choices[issue["id"]] for issue in issues
            if issue["id"] in prior_choices and issue == prior_issues.get(issue["id"])
        }
    return prepared


def set_catalog_choice(state, issue_id, concept_id):
    """Save a decision for a single reviewed term without editing the proposal."""
    issue = next((issue for issue in state.get("catalog_review", []) if issue["id"] == issue_id), None)
    if issue is None:
        raise ValueError("This catalog question is no longer available for review.")
    choices = dict(state.get("catalog_choices", {}))
    if concept_id is None:
        choices.pop(issue_id, None)
    elif any(option["can_approve"] and option["concept_id"] == concept_id for option in issue["options"]):
        choices[issue_id] = concept_id
    else:
        raise ValueError("Choose an available mapping for this term. Related concepts require a draft correction.")
    return {**state, "catalog_choices": choices}


def unresolved_catalog_mappings(state):
    """List catalog mapping questions for which the user has saved no choice."""
    choices = state.get("catalog_choices", {})
    return [
        {field: issue[field] for field in ("id", "criterion_id", "criterion_description", "term", "reason")}
        for issue in state.get("catalog_review", [])
        if issue.get("domain") not in ("demographics", "temporal") and issue["id"] not in choices
    ]


def review_payload(review_id, stage, version, state):
    field = STAGES[stage][1]
    proposal = state[field]
    return {
        "type": "review",
        "review_id": review_id,
        "stage": stage,
        "version": version,
        "proposal": {key: value for key, value in proposal.items() if key not in PRIVATE_FIELDS},
        "reasoning_steps": state["reasoning_steps"],
        "catalog_review": state.get("catalog_review", []),
        "catalog_choices": state.get("catalog_choices", {}),
        "unresolved_mappings": unresolved_catalog_mappings(state) if stage == "drafting" else [],
    }


def create_review(state, model):
    review_id = secrets.token_urlsafe(32)
    now = time.time()
    with closing(get_connection()) as db, db:
        db.execute("DELETE FROM cohort_review_runs WHERE expires_at <= ?", (now,))
        db.execute(
            """INSERT INTO cohort_review_runs (id, stage, model, state, expires_at)
               VALUES (?, 'inference', ?, ?, ?)""",
            (review_id, model, json.dumps(state, allow_nan=False), now + REVIEW_TTL_SECONDS),
        )
    return review_payload(review_id, "inference", 1, state)


def claim_review(review_id, version):
    now = time.time()
    with closing(get_connection()) as db, db:
        return db.execute(
            """UPDATE cohort_review_runs SET busy = 1, expires_at = ?
               WHERE id = ? AND version = ? AND busy = 0 AND expires_at > ?
               RETURNING stage, model, state""",
            (now + REVIEW_TTL_SECONDS, review_id, version, now),
        ).fetchone()


def current_review(review_id):
    with closing(get_connection()) as db:
        record = db.execute(
            """SELECT stage, version, state FROM cohort_review_runs
               WHERE id = ? AND busy = 0 AND expires_at > ?""",
            (review_id, time.time()),
        ).fetchone()
    if record is not None:
        return review_payload(review_id, record["stage"], record["version"], json.loads(record["state"]))
    return None


def save_review(review_id, version, stage, state):
    with closing(get_connection()) as db, db:
        updated = db.execute(
            """UPDATE cohort_review_runs
               SET stage = ?, version = version + 1, state = ?, expires_at = ?, busy = 0
               WHERE id = ? AND version = ? AND busy = 1""",
            (stage, json.dumps(state, allow_nan=False), time.time() + REVIEW_TTL_SECONDS, review_id, version),
        ).rowcount
    if updated != 1:
        raise ValueError("The review expired while this proposal was being prepared")
    return review_payload(review_id, stage, version + 1, state)


def finish_review(review_id, version, *, completed):
    with closing(get_connection()) as db, db:
        if completed:
            db.execute(
                "DELETE FROM cohort_review_runs WHERE id = ? AND version = ?",
                (review_id, version),
            )
        else:
            db.execute(
                """UPDATE cohort_review_runs SET busy = 0, expires_at = ?
                   WHERE id = ? AND version = ? AND busy = 1""",
                (time.time() + REVIEW_TTL_SECONDS, review_id, version),
            )
