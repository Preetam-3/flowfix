from __future__ import annotations

import re

from app.parsing.cleaner import clean_log
from app.schemas import CleanedLine, LogStep

GROUP_START_RE = re.compile(r"^##\[group\](.+)$")
GROUP_END_RE = re.compile(r"^##\[endgroup\]\s*$")
ERROR_MARKER_RE = re.compile(r"^##\[error\](.*)$")
WARNING_MARKER_RE = re.compile(r"^##\[warning\](.*)$")
EXIT_CODE_RE = re.compile(r"Process completed with exit code ([1-9]\d*)\.")


def split_into_steps(lines: list[CleanedLine]) -> list[LogStep]:
    """Group cleaned log lines into steps and flag any step that failed."""
    steps: list[LogStep] = []
    current = LogStep(name="Runner Setup / Preamble", index=0)
    in_explicit_group = False

    def ensure_active_step() -> LogStep:
        nonlocal current
        if (
            not current.lines
            and not in_explicit_group
            and steps
            and steps[-1].name != "Runner Setup / Preamble"
        ):
            # Keep lines attached to the most recent step when outside a named group
            return steps[-1]
        return current

    for item in lines:
        text = item.text

        group_start = GROUP_START_RE.match(text)
        if group_start:
            # Flush previous step if it has content or was an explicit group
            if current.lines or in_explicit_group:
                steps.append(current)
            current = LogStep(
                name=group_start.group(1).strip(),
                index=len(steps),
            )
            current.lines.append(item)
            in_explicit_group = True
            continue

        if GROUP_END_RE.match(text):
            current.lines.append(item)
            steps.append(current)
            current = LogStep(name="Post-Group / Runner", index=len(steps))
            in_explicit_group = False
            continue

        target_step = ensure_active_step()
        target_step.lines.append(item)

        err_match = ERROR_MARKER_RE.match(text)
        if err_match:
            msg = err_match.group(1).strip()
            target_step.errors.append(msg)
            target_step.failed = True

        warn_match = WARNING_MARKER_RE.match(text)
        if warn_match:
            target_step.warnings.append(warn_match.group(1).strip())

        exit_match = EXIT_CODE_RE.search(text)
        if exit_match:
            target_step.failed = True

    if current.lines:
        steps.append(current)

    return steps


def parse_steps_from_raw_log(raw_log: str) -> list[LogStep]:
    """Convenience helper: clean raw log text and return grouped LogStep objects."""
    return split_into_steps(clean_log(raw_log))
