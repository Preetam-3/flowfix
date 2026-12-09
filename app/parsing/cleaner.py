from __future__ import (
    annotations,
)  # Tells Python to treat type hints (like str | None) as string annotations at runtime rather than evaluating them immediately. That keeps modern | union syntax safe across Python versions.

import re

from app.schemas import CleanedLine

ANSI_ESCAPE_RE = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]|\x1b\][^\x07]*\x07")
LEADING_TIMESTAMP_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?Z\s*")


def strip_ansi(text: str) -> str:
    """Remove ANSI color and control escape sequences from a string."""
    return ANSI_ESCAPE_RE.sub(
        "", text
    )  # Takes a string and replaces every match of ANSI_ESCAPE_RE with "" (empty string). If there are no ANSI codes, it returns the string unchanged.


def split_timestamp(line: str) -> tuple[str | None, str]:
    """Extract a leading GitHub Actions UTC timestamp and return (timestamp, remainder)."""
    match = LEADING_TIMESTAMP_RE.match(line)  # checks only the start of line.
    if not match:
        return (
            None,
            line,
        )  # If there is no timestamp at the start (if not match:), it returns (None, line)—nothing is lost.
    ts = match.group(0).strip()
    remainder = line[match.end() :]
    return (
        ts,
        remainder,
    )  # If there is a match, match.group(0).strip() grabs the timestamp without trailing spaces, and line[match.end():] slices off everything up to the end of the match, leaving the clean log message.


def clean_line(line: str, line_number: int = 1) -> CleanedLine:
    """Normalize line endings, strip ANSI codes, and separate leading timestamp."""
    raw = line.rstrip("\r\n")
    no_ansi = strip_ansi(raw)
    timestamp, content = split_timestamp(no_ansi)
    return CleanedLine(
        line_number=line_number,
        timestamp=timestamp,
        text=content,
        raw=raw,
    )


def clean_log(raw_log: str) -> list[CleanedLine]:
    """Clean an entire raw GitHub Actions log into structured CleanedLine items."""
    return [
        clean_line(line, line_number=idx)
        for idx, line in enumerate(
            raw_log.splitlines(), start=1
        )  # splits the whole multi-line log string into individual lines regardless of whether the file uses \n or \r\n.
    ]


# Example


# CleanedLine(
#     line_number=103,
#     timestamp="2026-12-07T19:53:42.5350956Z",
#     text="tests/test_app.py:1:8: SyntaxError: Expected 'import', found '/'",
#     raw="2026-12-07T19:53:42.5350956Z tests/test_app.py:1:8: SyntaxError: Expected 'import', found '/'",
# )
