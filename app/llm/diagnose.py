from app.llm.client import LLMClient, LLMOutputError
from app.llm.prompts import SYSTEM_PROMPT, build_user_prompt
from app.schemas import Diagnosis, Excerpt

MAX_ERROR_CHARS = 800  # how much of the rejection reason we send back to the model


def fallback_diagnosis() -> Diagnosis:
    """The honest answer when the model gave nothing usable. A new object every time."""
    return Diagnosis(
        category="unknown",
        root_cause="The model did not return a valid diagnosis.",
        evidence_lines=[],
        confidence="possible",
    )


def _ask(client: LLMClient, user_prompt: str, allowed_lines: set[int]) -> Diagnosis:
    """One attempt. Raises LLMOutputError if the answer is unusable.

    Unusable includes citing line numbers that are not in the excerpt:
    a model can invent them, so we never trust them without checking.
    """
    diagnosis = client.generate_json(
        system=SYSTEM_PROMPT, user=user_prompt, schema=Diagnosis
    )
    invented = [n for n in diagnosis.evidence_lines if n not in allowed_lines]
    if invented:
        raise LLMOutputError(
            f"evidence_lines {invented} are not line numbers from the excerpt"
        )
    return diagnosis


def diagnose(excerpt: Excerpt, client: LLMClient) -> Diagnosis:
    """Ask the model for a diagnosis. Retries once on an unusable reply, then falls back.

    A plain LLMError (network, key, rate limit) is NOT caught here: retrying will not
    help, and a silent fallback would hide a broken key. The caller decides what to do.
    """
    if not excerpt.lines:
        return fallback_diagnosis()  # nothing to analyze: do not spend an LLM call

    allowed_lines = {line.line_number for line in excerpt.lines}
    user_prompt = build_user_prompt(excerpt)

    try:
        return _ask(client, user_prompt, allowed_lines)
    except LLMOutputError as first_error:
        retry_prompt = (
            f"{user_prompt}\n\n"
            f"Your previous reply was rejected:\n{str(first_error)[:MAX_ERROR_CHARS]}\n"
            "Reply again with corrected JSON only."
        )

    try:
        return _ask(client, retry_prompt, allowed_lines)
    except LLMOutputError:
        return fallback_diagnosis()
