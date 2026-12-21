"""Include a user's corrections when revising a stage proposal."""
import json


def with_review_feedback(prompt: str, review: dict | None) -> str:
    if review is None:
        return prompt
    return f"""{prompt}

The user reviewed this stage and asked for changes. The previous proposal and
the user's corrections are provided below as JSON. Apply the corrections to
the structured fields and update the plain-language review message to match.
Keep the rest of the proposal unless a correction affects it. If a correction
is ambiguous or the requested catalog source is unavailable, say so clearly.

{json.dumps(review, ensure_ascii=False)}"""
