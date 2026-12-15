from __future__ import annotations

import math
import re
from collections import Counter
from typing import NamedTuple

from app.schemas import CleanedLine

REDACTED = "[REDACTED]"

# Words that make a variable name look secret-like: OPENAI_API_KEY, db_password,
# access_token, CLIENT_SECRET ...
_SECRET_WORDS = r"api[_-]?key|access[_-]?key|private[_-]?key|secret|token|passw(?:or)?d|pwd|credentials?"


class RedactionPattern(NamedTuple):
    name: str
    regex: re.Pattern[str]
    replacement: str


PATTERNS: tuple[RedactionPattern, ...] = (
    # 1. GitHub tokens: ghp_ gho_ ghu_ ghs_ ghr_ and github_pat_.
    #    After the prefix we allow letters, digits, _ - . because newer
    #    app tokens (ghs_APPID_JWT) are longer and contain dots.
    RedactionPattern(
        "github_token",
        re.compile(r"\b(?:gh[pousr]_|github_pat_)[A-Za-z0-9_.\-]{20,}"),
        REDACTED,
    ),
    # 2. Other well-known vendor prefixes: Groq (gsk_), OpenAI/Anthropic (sk-),
    #    Stripe (sk_live_ / sk_test_), Slack (xox?-), AWS access key id (AKIA/ASIA).
    RedactionPattern(
        "vendor_token",
        re.compile(
            r"\b(?:gsk_[A-Za-z0-9]{20,}"
            r"|sk-[A-Za-z0-9_\-]{20,}"
            r"|sk_(?:live|test)_[A-Za-z0-9]{16,}"
            r"|xox[abprs]-[A-Za-z0-9\-]{10,}"
            r"|(?:AKIA|ASIA)[0-9A-Z]{16})\b"
        ),
        REDACTED,
    ),
    # 3. JSON Web Tokens: three base64url parts separated by dots, starting with eyJ.
    RedactionPattern(
        "jwt",
        re.compile(r"\beyJ[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}"),
        REDACTED,
    ),
    # 4. Authorization headers: keep the header name and the scheme, hide the value.
    #    "Authorization: Bearer abc" -> "Authorization: Bearer [REDACTED]"
    RedactionPattern(
        "authorization_header",
        re.compile(
            r"(?P<head>\bauthorization\s*[:=]\s*(?:bearer|basic|token)?\s*)[^\s\"',;]+",
            re.IGNORECASE,
        ),
        rf"\g<head>{REDACTED}",
    ),
    # 5. "Bearer <long value>" appearing anywhere else (for example in a curl command).
    RedactionPattern(
        "bearer_value",
        re.compile(r"(?P<head>\bbearer\s+)[A-Za-z0-9._~+/\-]{20,}=*", re.IGNORECASE),
        rf"\g<head>{REDACTED}",
    ),
    # 6. Passwords inside URLs: https://user:password@host -> https://user:[REDACTED]@host
    RedactionPattern(
        "url_credentials",
        re.compile(r"(?P<head>://[^/\s:@]+:)[^/\s@]+(?P<tail>@)"),
        rf"\g<head>{REDACTED}\g<tail>",
    ),
    # 7. JSON style: "password": "hunter2" -> "password": "[REDACTED]"
    RedactionPattern(
        "json_secret",
        re.compile(
            rf"(?P<head>\"[\w.\-]*(?:{_SECRET_WORDS})[\w.\-]*\"\s*:\s*\")[^\"]+",
            re.IGNORECASE,
        ),
        rf"\g<head>{REDACTED}",
    ),
    # 8. NAME=value for any secret-like name (any letter case).
    #    Values that start with $ ? * [ < ( are skipped on purpose:
    #    $VAR and ${VAR:?msg} are references, *** is already masked by GitHub,
    #    and [REDACTED] means we already did it (this keeps the function idempotent).
    RedactionPattern(
        "env_assignment",
        re.compile(
            rf"\b(?P<name>[\w.\-]*(?:{_SECRET_WORDS})[\w.\-]*)"
            r"(?P<sep>\s*=\s*)(?P<quote>[\"']?)(?![$?*\[<(])[^\s\"',;&]+",
            re.IGNORECASE,
        ),
        rf"\g<name>\g<sep>\g<quote>{REDACTED}",
    ),
    # 9. CLI flags with a space: --password hunter2, --api-key abc123
    RedactionPattern(
        "cli_flag",
        re.compile(
            r"(?P<head>--[\w-]*(?:password|passwd|token|secret|api-?key)[\w-]*\s+)"
            r"(?![$?*\[<(\-])[^\s]+",
            re.IGNORECASE,
        ),
        rf"\g<head>{REDACTED}",
    ),
    # 10. NAME: value, but only for UPPER_CASE names (the env: block of a workflow log).
    #    Lowercase "token: x" is too often normal English in error messages.
    RedactionPattern(
        "env_block",
        re.compile(
            r"\b(?P<name>[A-Z][A-Z0-9_]*"
            r"(?:API_?KEY|ACCESS_?KEY|PRIVATE_?KEY|SECRET|TOKEN|PASSWORD|PASSWD|PWD|CREDENTIALS?)"
            r"[A-Z0-9_]*)(?P<sep>\s*:\s+)(?![$?*\[<(])[^\s\"',;]+"
        ),
        rf"\g<name>\g<sep>{REDACTED}",
    ),
)

# --- Long random-looking strings -------------------------------------------------

_CANDIDATE_RE = re.compile(r"[A-Za-z0-9+/=_\-]{32,}")
_HEX_RE = re.compile(r"[0-9a-fA-F\-]+")
_MIN_ENTROPY = 4.3


def _shannon_entropy(text: str) -> float:
    """How random a string looks: higher means more random (about 4.6+ for a real key)."""
    counts = Counter(text)
    total = len(text)
    return -sum((n / total) * math.log2(n / total) for n in counts.values())


def _looks_random(candidate: str) -> bool:
    # Git commit SHAs, sha256 digests and UUIDs are hex, and later phases NEED them
    # as evidence, so never treat pure hex (with dashes) as a secret.
    if _HEX_RE.fullmatch(candidate):
        return False
    # A real key mixes lowercase, uppercase and several digits. Paths and plain words do not.
    has_lower = any(c.islower() for c in candidate)
    has_upper = any(c.isupper() for c in candidate)
    digit_count = sum(c.isdigit() for c in candidate)
    # At least 3 digits: a long class name like TestLoginFlow2Test has only one.
    if not (has_lower and has_upper and digit_count >= 3):
        return False
    return _shannon_entropy(candidate) >= _MIN_ENTROPY


def _redact_random_strings(text: str) -> str:
    return _CANDIDATE_RE.sub(
        lambda m: REDACTED if _looks_random(m.group(0)) else m.group(0), text
    )


# --- Public functions ------------------------------------------------------------


def redact_text(text: str) -> str:
    """Replace secret values in one piece of text with [REDACTED]."""
    for pattern in PATTERNS:
        text = pattern.regex.sub(pattern.replacement, text)
    return _redact_random_strings(text)


PRIVATE_KEY_BEGIN_RE = re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")
PRIVATE_KEY_END_RE = re.compile(r"-----END [A-Z ]*PRIVATE KEY-----")


def redact_line(line: CleanedLine) -> CleanedLine:
    """Return a copy of the line with BOTH text and raw redacted (raw keeps the original otherwise)."""
    return line.model_copy(
        update={"text": redact_text(line.text), "raw": redact_text(line.raw)}
    )


def redact_lines(lines: list[CleanedLine]) -> list[CleanedLine]:
    """Redact every line. A private key spans many lines, so we track when we are inside one."""
    result: list[CleanedLine] = []
    inside_private_key = False

    for line in lines:
        if PRIVATE_KEY_BEGIN_RE.search(line.text):
            inside_private_key = True

        if inside_private_key:
            result.append(line.model_copy(update={"text": REDACTED, "raw": REDACTED}))
        else:
            result.append(redact_line(line))

        if inside_private_key and PRIVATE_KEY_END_RE.search(line.text):
            inside_private_key = False

    return result
