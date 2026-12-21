"""Report the next workflow action from the current stage."""

NEXT_ACTION = {
    "inference_complete": "Preparing the criteria and catalog plan",
    "expansion_complete": "Preparing the cohort draft",
    "drafting_complete": "Looking up the draft’s catalog terms",
    "refinement_finished": "Attaching vocabulary and ICD source codes",
    "terminology_complete": "Checking catalog evidence for each criterion",
    "verification_complete": "Summarizing what still needs verification",
    "readiness_complete": "Preparing the results",
    "finalized": "Results ready",
}


def generate_status(state):
    return NEXT_ACTION.get(state.get("status"), "Processing")
