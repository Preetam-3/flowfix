import pytest

from app.parsing.redact import REDACTED, redact_line, redact_lines, redact_text
from app.schemas import CleanedLine

# A fake but realistic-looking secret. Built in pieces so secret scanners do not
# flag this test file itself.
FAKE_GH_TOKEN = "ghp_" + "AbC123dEf456GhI789jKl012MnO345pQr678"
FAKE_RANDOM = "q8Zr3LmX9vB2nT5wY7cK1jH4gF6dS0aP"  # 32 chars, mixed case + digits


@pytest.mark.parametrize(
    "raw, expected",
    [
        # GitHub tokens
        (f"token is {FAKE_GH_TOKEN}", f"token is {REDACTED}"),
        (
            "ghs_12345_"
            + "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.dBjftJeZ4CVPmB92K27uhbUJU1p1r_wW1gFWFOEjXk",
            REDACTED,
        ),
        # Vendor tokens
        ("key gsk_" + "a1B2c3D4e5F6g7H8i9J0k1L2", f"key {REDACTED}"),
        ("AWS id AKIA" + "ABCDEFGHIJKLMNOP", f"AWS id {REDACTED}"),
        # Authorization headers keep the header name and scheme
        (
            "Authorization: Bearer abc123def456ghi789",
            f"Authorization: Bearer {REDACTED}",
        ),
        (
            "authorization: Basic dXNlcjpwYXNzd29yZA==",
            f"authorization: Basic {REDACTED}",
        ),
        # Credentials inside a URL keep the user name and host
        (
            "git clone https://x-access-token:s3cr3tvalue@github.com/org/repo",
            f"git clone https://x-access-token:{REDACTED}@github.com/org/repo",
        ),
        # NAME=value keeps the NAME (the classifier looks for variable names)
        ("OPENAI_API_KEY=sk-proj-abc123", f"OPENAI_API_KEY={REDACTED}"),
        ('db_password="hunter2"', f'db_password="{REDACTED}"'),
        (
            "GET /api?access_token=abc123&page=2",
            f"GET /api?access_token={REDACTED}&page=2",
        ),
        # JSON bodies
        (
            '{"password": "hunter2", "user": "bob"}',
            f'{{"password": "{REDACTED}", "user": "bob"}}',
        ),
        # env: block of a workflow log
        ("  GITHUB_TOKEN: abc123def456", f"  GITHUB_TOKEN: {REDACTED}"),
        # CLI flag with a space
        (
            "deploy --password hunter2 --verbose",
            f"deploy --password {REDACTED} --verbose",
        ),
        # Long random-looking string
        (f"found {FAKE_RANDOM} in output", f"found {REDACTED} in output"),
    ],
)
def test_secrets_are_redacted(raw, expected):
    assert redact_text(raw) == expected


@pytest.mark.parametrize(
    "text",
    [
        # Missing-secret messages must survive: the classifier matches on them.
        "OPENAI_API_KEY is missing or empty",
        "Error: ${OPENAI_API_KEY:?OPENAI_API_KEY is missing or empty}",
        # A variable with no value, or a value GitHub already masked
        "  OPENAI_API_KEY: ",
        "  OPENAI_API_KEY: ***",
        # Commit SHAs, sha256 digests and UUIDs are evidence, not secrets
        "commit 11bd71901bbe5b1630ceea73d27597364c9af683",
        "sha256:" + "a" * 64,
        "id 123e4567-e89b-12d3-a456-426614174000",
        # Ordinary log lines
        "tests/test_app.py:1:8: SyntaxError: Expected ':', found newline",
        "Run pytest -v",
        "/home/runner/work/flowfix/flowfix/app/parsing/cleaner.py",
        "SyntaxError: Unexpected token: }",
        "Found 1 error.",
        # Long CamelCase names are not keys
        "TestSomethingVeryLongClassNameForTheAuthenticationFlow2Test",
        # A flag followed by another flag has no value to hide
        "deploy --token --verbose",
    ],
)
def test_normal_text_is_unchanged(text):
    assert redact_text(text) == text


def test_redaction_is_idempotent():
    once = redact_text(f"Authorization: Bearer abc123def456ghi789 {FAKE_GH_TOKEN}")
    assert redact_text(once) == once


def test_redact_line_cleans_text_and_raw():
    line = CleanedLine(
        line_number=5,
        timestamp="2026-12-10T16:15:00Z",
        text=f"token {FAKE_GH_TOKEN}",
        raw=f"2026-12-10T16:15:00Z token {FAKE_GH_TOKEN}",
    )

    result = redact_line(line)

    assert FAKE_GH_TOKEN not in result.text
    assert FAKE_GH_TOKEN not in result.raw
    assert result.line_number == 5
    assert result.timestamp == "2026-12-10T16:15:00Z"
    # the original object is not modified
    assert FAKE_GH_TOKEN in line.text


def test_private_key_block_is_redacted():
    lines = [
        CleanedLine(line_number=1, text="before", raw="before"),
        CleanedLine(
            line_number=2,
            text="-----BEGIN RSA PRIVATE KEY-----",
            raw="-----BEGIN RSA PRIVATE KEY-----",
        ),
        CleanedLine(
            line_number=3, text="MIIEowIBAAKCAQEAxyz", raw="MIIEowIBAAKCAQEAxyz"
        ),
        CleanedLine(
            line_number=4,
            text="-----END RSA PRIVATE KEY-----",
            raw="-----END RSA PRIVATE KEY-----",
        ),
        CleanedLine(line_number=5, text="after", raw="after"),
    ]

    result = redact_lines(lines)

    assert [line.text for line in result] == [
        "before",
        REDACTED,
        REDACTED,
        REDACTED,
        "after",
    ]
    assert [line.line_number for line in result] == [1, 2, 3, 4, 5]
