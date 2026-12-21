"""
Flask application for the Cohort Refinement Assistant.
Provides SSE-based streaming endpoint for real-time pipeline status.
"""
import json
import sys
import os

# Ensure backend directory is on import path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from flask import Flask, request, jsonify, Response, send_file, send_from_directory, g, stream_with_context
from flask_cors import CORS
from config import Config
from database.db import init_db
from services.catalog_service import CatalogService
from services.storage_service import StorageService
from graphs.cohort_graph import (
    initial_cohort_state,
    run_approved_refinement,
    run_cohort_refinement,
    set_catalog_services,
)
from agents.status_agent import generate_status
from services import cohort_review
from services.cohort_pdf import render_cohort_pdf

# Configure static folder for built frontend
# In Docker, Frontend/dist will be in the same root
static_folder = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "Frontend", "dist")
app = Flask(__name__, static_folder=static_folder)
CORS(app)  # Allow all origins — app is access-controlled at the Nginx/network level

# ── Initialize services on startup ───────────────────────────────────────────

catalog_service = None
storage_service = None


def startup():
    """Initialize the catalog for exact OMOP lookups."""
    global catalog_service, storage_service

    print("=" * 60)
    print("  Cohort Refinement Assistant — Starting up")
    print("=" * 60)

    # 1. Sync from GCS (if configured)
    storage_service = StorageService()
    storage_service.sync_catalog()

    # 2. Initialize database
    init_db()

    # 3. Ingest catalog (only if empty or GCS changed)
    catalog_service = CatalogService()
    catalog_service.ingest_all()

    set_catalog_services(catalog_service)

    print("\n" + "=" * 60)
    print("  Startup complete! Server ready.")
    print("=" * 60 + "\n")


# ── API Endpoints ─────────────────────────────────────────────────────────────

@app.route("/api/health", methods=["GET"])
def health_check():
    """Health check endpoint."""
    return jsonify({"status": "healthy", "service": "cohort-refinement-assistant"})


@app.route("/api/catalog/summary", methods=["GET"])
def get_catalog_summary():
    """Return EHR catalog domain summary."""
    if catalog_service:
        summary = catalog_service.get_domain_summary()
        return jsonify({"summary": summary})
    return jsonify({"error": "Catalog not loaded"}), 503


@app.route("/api/refine-cohort", methods=["POST"])
def refine_cohort():
    """
    Main endpoint: refine a cohort definition.
    Accepts JSON with 'user_input' string.
    Returns Server-Sent Events for streaming progress.
    """
    data = request.get_json()
    if not data or "user_input" not in data:
        return jsonify({"error": "Missing 'user_input' field"}), 400

    user_input = data["user_input"].strip()
    if not user_input:
        return jsonify({"error": "'user_input' cannot be empty"}), 400

    g.llm_model = data.get("model")
    return stream_refinement(run_cohort_refinement(user_input))


def stream_refinement(updates, *, initial_state=None, finish=None):
    def generate():
        """SSE generator for streaming workflow updates."""
        final_state = dict(initial_state or {})
        completed = False

        try:
            for state_update in updates:
                # state_update is a dict with the node name as key
                for node_name, node_state in state_update.items():
                    # Send step update
                    event_data = {
                        "node": node_name,
                        "status": node_state.get("status", ""),
                        "reasoning_steps": node_state.get("reasoning_steps", []),
                    }
                    
                    # If this node encountered an error, send an error event and stop
                    if "error" in node_state:
                        event_data["type"] = "error"
                        event_data["error"] = node_state["error"]
                        yield f"data: {json.dumps(event_data)}\n\n"
                        return

                    event_data["intelligent_status"] = generate_status(node_state)
                    yield f"data: {json.dumps(event_data)}\n\n"

                    # Track latest state
                    final_state.update(node_state)

            result = {
                "type": "result",
                "refined_definition": final_state.get("cohort_definition", {}),
                "reasoning_steps": final_state.get("reasoning_steps", []),
                "verification_status": final_state.get("verification_results", {}),
                "terminology_mappings": final_state.get("terminology_mappings", {}),
                "revision_history": final_state.get("revision_history", []),
                "status": final_state.get("status", "completed"),
            }
            completed = True
            yield f"data: {json.dumps(result)}\n\n"

        except Exception as e:
            error_data = {
                "type": "error",
                "error": str(e),
                "reasoning_steps": final_state.get("reasoning_steps", []),
            }
            yield f"data: {json.dumps(error_data)}\n\n"
        finally:
            if finish is not None:
                finish(completed)

    return Response(
        stream_with_context(generate()),
        mimetype="text/event-stream",
        headers={
            "Cache-Control": "no-store",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@app.post("/api/refine-cohort/review")
def review_cohort():
    """Pause after each proposal and continue only on explicit approval."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify(error="Please provide a review action."), 400

    action = data.get("action")
    if action == "start":
        user_input = data.get("user_input")
        if not isinstance(user_input, str) or not user_input.strip():
            return jsonify(error="Describe the cohort you want to build."), 400
        model = data.get("model")
        if model is not None and (not isinstance(model, str) or not model.strip()):
            return jsonify(error="Select a valid model."), 400
        g.llm_model = model
        try:
            state = cohort_review.prepare_review("inference", initial_cohort_state(user_input.strip()))
            return jsonify(cohort_review.create_review(state, model))
        except Exception:
            app.logger.exception("Could not prepare the inference review")
            return jsonify(error="CORA couldn't prepare its interpretation. Please try again."), 502

    if action not in ("approve", "revise", "discard", "catalog_choice"):
        return jsonify(error="Choose an available review action."), 400
    review_id, version = data.get("review_id"), data.get("version")
    if not isinstance(review_id, str) or len(review_id) != 43 or type(version) is not int or version < 1:
        return jsonify(error="Provide the current review and version."), 400
    correction = data.get("correction")
    if action == "revise" and (not isinstance(correction, str) or not correction.strip()):
        return jsonify(error="Describe what you'd like CORA to change."), 400
    if action == "catalog_choice":
        issue_id, concept_id = data.get("issue_id"), data.get("concept_id")
        if not isinstance(issue_id, str) or not issue_id or "concept_id" not in data or (
            concept_id is not None and (type(concept_id) is not int or concept_id < 1)
        ):
            return jsonify(error="Provide the catalog question and mapping decision."), 400

    record = cohort_review.claim_review(review_id, version)
    if record is None:
        current = cohort_review.current_review(review_id)
        if action == "discard" and current is None:
            return jsonify(type="discarded")
        return jsonify(error="This proposal has changed, is in progress, or has expired.", review=current), 409

    stage = record["stage"]
    _, _, next_stage = cohort_review.STAGES[stage]
    state = json.loads(record["state"])
    g.llm_model = record["model"]

    if action == "discard":
        cohort_review.finish_review(review_id, version, completed=True)
        return jsonify(type="discarded")

    if action == "catalog_choice":
        try:
            if stage != "drafting":
                raise ValueError("Catalog mappings can be reviewed on the draft.")
            updated = cohort_review.set_catalog_choice(state, issue_id, concept_id)
        except ValueError as exc:
            cohort_review.finish_review(review_id, version, completed=False)
            return jsonify(error=str(exc)), 400
        try:
            return jsonify(cohort_review.save_review(review_id, version, stage, updated))
        except Exception:
            cohort_review.finish_review(review_id, version, completed=False)
            app.logger.exception("Could not save a catalog mapping decision")
            return jsonify(error="CORA couldn't save the mapping decision. Your current review is still available."), 502

    if action == "approve" and next_stage is None:
        try:
            if "catalog_review" not in state:
                # Drafts paused before catalog review was added still need the mapping check.
                state["catalog_review"] = cohort_review.build_catalog_review(state["cohort_definition"])
            unresolved = cohort_review.unresolved_catalog_mappings(state)
            if unresolved and data.get("unresolved_mapping_ids") != [issue["id"] for issue in unresolved]:
                proposal = cohort_review.save_review(review_id, version, stage, state)
                return jsonify({**proposal, "confirm_unresolved": True})
        except Exception:
            cohort_review.finish_review(review_id, version, completed=False)
            app.logger.exception("Could not check unresolved mappings before draft approval")
            return jsonify(error="CORA couldn't check the unresolved mappings. Your draft is still available."), 502
        return stream_refinement(
            run_approved_refinement(state),
            initial_state=state,
            finish=lambda completed: cohort_review.finish_review(review_id, version, completed=completed),
        )

    target = stage if action == "revise" else next_stage
    try:
        state = cohort_review.prepare_review(target, state, correction.strip() if action == "revise" else None)
        return jsonify(cohort_review.save_review(review_id, version, target, state))
    except Exception:
        cohort_review.finish_review(review_id, version, completed=False)
        app.logger.exception("Could not prepare a cohort review proposal for %s", target)
        return jsonify(error="CORA couldn't prepare the proposal. Your current review is still available."), 502


@app.route("/api/refine-cohort-sync", methods=["POST"])
def refine_cohort_sync():
    """
    Synchronous version of the refinement endpoint.
    Returns the full result at once (useful for testing).
    """
    data = request.get_json()
    if not data or "user_input" not in data:
        return jsonify({"error": "Missing 'user_input' field"}), 400

    user_input = data["user_input"].strip()
    if not user_input:
        return jsonify({"error": "'user_input' cannot be empty"}), 400

    g.llm_model = data.get("model")

    final_state = {}
    try:
        for state_update in run_cohort_refinement(user_input):
            for node_name, node_state in state_update.items():
                final_state.update(node_state)

        return jsonify({
            "refined_definition": final_state.get("cohort_definition", {}),
            "reasoning_steps": final_state.get("reasoning_steps", []),
            "verification_status": final_state.get("verification_results", {}),
            "terminology_mappings": final_state.get("terminology_mappings", {}),
            "revision_history": final_state.get("revision_history", []),
            "status": final_state.get("status", "completed"),
        })
    except Exception as e:
        return jsonify({
            "error": str(e),
            "reasoning_steps": final_state.get("reasoning_steps", []),
        }), 500


@app.post("/api/refine-cohort/export-pdf")
def export_cohort_pdf():
    """Render the finalized result supplied by the client as a PDF attachment."""
    request.max_content_length = 2 * 1024 * 1024
    result = request.get_json(silent=True)
    definition = result.get("refined_definition") if isinstance(result, dict) else None
    if not isinstance(definition, dict) or not definition:
        return jsonify(error="A final cohort definition is required to export a PDF."), 400

    response = send_file(
        render_cohort_pdf(result), mimetype="application/pdf", as_attachment=True,
        download_name="cora-cohort-report.pdf",
    )
    response.headers["Cache-Control"] = "no-store"
    return response


# ── Static File Serving (SPA support) ────────────────────────────────────────

@app.route("/", defaults={"path": ""})
@app.route("/<path:path>")
def serve_frontend(path):
    """Serve the React frontend and handle client-side routing."""
    if path != "" and os.path.exists(os.path.join(app.static_folder, path)):
        return send_from_directory(app.static_folder, path)
    else:
        return send_from_directory(app.static_folder, "index.html")


# ── Run ───────────────────────────────────────────────────────────────────────
# Initialize the catalog before serving requests.
if __name__ != "__main__":
    startup()

if __name__ == "__main__":
    startup()
    # Cloud Run provides the PORT environment variable
    port = int(os.environ.get("PORT", Config.FLASK_PORT))
    app.run(
        host=Config.FLASK_HOST,
        port=port,
        debug=Config.FLASK_DEBUG,
    )
