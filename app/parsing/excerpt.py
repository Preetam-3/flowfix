from __future__ import annotations

import re
from dataclasses import dataclass

from app.parsing.cleaner import clean_log
from app.parsing.redact import redact_lines
from app.parsing.steps import split_into_steps
from app.schemas import EvidenceLine, Excerpt, LogStep

# --- Settings you can tune ---------------------------------------------------------

DEFAULT_BUDGET_CHARS = 12_000  # about 3,000 tokens (1 token is roughly 4 characters)
LINE_OVERHEAD = 10  # room for "line 1234: " when the excerpt is printed in a prompt
MAX_LINE_CHARS = (
    500  # one huge line (minified JSON, a base64 blob) must not eat the budget
)
CONTEXT_BEFORE = 2  # lines kept before an error line
CONTEXT_AFTER = 3  # lines kept after an error line (stack traces continue below)

HIGH_SCORE = 10  # a line that looks like the problem
EXIT_CODE_SCORE = (
    1  # "Process completed with exit code 1." is true but tells us nothing new
)

DIGITS_RE = re.compile(r"\d+")
EXIT_CODE_RE = re.compile(r"Process completed with exit code \d+\.")
ERROR_HINT_RE = re.compile(
    r"error|exception|traceback|failed|failure|fatal|denied|refused|not found"
    r"|no such file|no matching|timed out|unable to|cannot|can't|missing",
    re.IGNORECASE,
)


@dataclass
class _Entry:
    """One UNIQUE line. Repeats are folded into `count`."""

    line_number: int  # line number of the FIRST time this line appeared
    step_name: str
    text: str
    count: int = 1


# --- Small helper functions (each one can be tested alone) --------------------------


def _shape(text: str) -> str:
    """The line with every number replaced by #, so 'attempt 1' and 'attempt 2' look the same."""
    return DIGITS_RE.sub("#", text)


def _score(text: str) -> int:
    if EXIT_CODE_RE.search(text):
        return EXIT_CODE_SCORE
    if ERROR_HINT_RE.search(text):
        return HIGH_SCORE
    return 0


def _is_marker(text: str) -> bool:
    return text.startswith("##[group]") or text.startswith("##[endgroup]")


def _display_text(entry: _Entry) -> str:
    text = entry.text
    if len(text) > MAX_LINE_CHARS:
        text = text[:MAX_LINE_CHARS] + "..."
    if entry.count > 1:
        text += f"  [repeated {entry.count}x]"
    return text


def _cost(entry: _Entry) -> int:
    return len(_display_text(entry)) + LINE_OVERHEAD


def _unique_lines(steps: list[LogStep]) -> list[_Entry]:
    """Flatten the steps into one list of unique lines, in file order.

    Only failed steps are used (or every step when nothing failed, like the classifier).
    Blank lines and ##[group] / ##[endgroup] markers are skipped.
    """
    candidate_steps = [s for s in steps if s.failed] or steps

    entries: list[_Entry] = []
    seen: dict[str, _Entry] = {}

    for step in candidate_steps:
        for line in step.lines:
            text = line.text.strip()
            if not text or _is_marker(text):
                continue
            key = _shape(text)
            existing = seen.get(key)
            if existing is not None:
                existing.count += 1
            else:
                entry = _Entry(line.line_number, step.name, text)
                seen[key] = entry
                entries.append(entry)

    return entries


def _choose_anchors(entries: list[_Entry]) -> list[int]:
    """Indexes of the lines we most want to keep, best first.

    Highest score first. Among equal scores the LATER line wins, because the real
    failure is usually near the end of a step, not at its start.
    """
    anchors = [i for i, e in enumerate(entries) if _score(e.text) >= HIGH_SCORE]

    if not anchors:
        # Nothing looks like an error: fall back to the last few lines.
        anchors = list(range(max(0, len(entries) - 20), len(entries)))

    anchors.sort(key=lambda i: (-_score(entries[i].text), -i))
    return anchors


def _fill_budget(
    entries: list[_Entry], anchors: list[int], budget_chars: int
) -> tuple[list[int], int, bool]:
    """Keep adding anchors (with their surrounding lines) until the budget is full.

    Returns (kept indexes in file order, characters used, truncated).
    truncated is True when at least one anchor had to be left out.
    """
    kept: set[int] = set()
    used = 0

    for index in anchors:
        if used >= budget_chars:
            break
        if index in kept:
            continue

        start = max(0, index - CONTEXT_BEFORE)
        end = min(len(entries), index + CONTEXT_AFTER + 1)
        new = [i for i in range(start, end) if i not in kept]
        cost = sum(_cost(entries[i]) for i in new)

        if used + cost > budget_chars:
            # The whole window does not fit: try the anchor line on its own.
            new = [index]
            cost = _cost(entries[index])
            if used + cost > budget_chars:
                continue

        kept.update(new)
        used += cost

    truncated = any(i not in kept for i in anchors)
    return sorted(kept), used, truncated


# --- Public functions ---------------------------------------------------------------


def build_excerpt(
    steps: list[LogStep], budget_chars: int = DEFAULT_BUDGET_CHARS
) -> Excerpt:
    """Turn parsed steps into a short excerpt that fits the character budget."""
    original_line_count = sum(len(step.lines) for step in steps)
    entries = _unique_lines(steps)

    if not entries:
        return Excerpt(original_line_count=original_line_count)

    anchors = _choose_anchors(entries)
    kept, used, truncated = _fill_budget(entries, anchors, budget_chars)

    lines = [
        EvidenceLine(
            line_number=entries[i].line_number,
            step_name=entries[i].step_name,
            text=_display_text(entries[i]),
        )
        for i in kept
    ]
    lines.sort(key=lambda line: line.line_number)

    return Excerpt(
        lines=lines,
        original_line_count=original_line_count,
        char_count=used,
        truncated=truncated,
    )


def build_excerpt_from_raw_log(
    raw_log: str, budget_chars: int = DEFAULT_BUDGET_CHARS
) -> Excerpt:
    """Convenience helper: clean, redact, split into steps, then build the excerpt.

    Redaction happens here, at the start, so nothing downstream can see a secret.
    """
    steps = split_into_steps(redact_lines(clean_log(raw_log)))
    return build_excerpt(steps, budget_chars)
