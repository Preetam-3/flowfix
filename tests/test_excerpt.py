from app.parsing.excerpt import (
    DEFAULT_BUDGET_CHARS,
    MAX_LINE_CHARS,
    build_excerpt,
    build_excerpt_from_raw_log,
)

ERROR_LINE = "ERROR: database connection refused"


def make_log(noise_lines: list[str], error: str = ERROR_LINE) -> str:
    """A failing step: group marker, noise, one real error, then the exit-code line."""
    return "\n".join(
        [
            "##[group]Run ./wait-for-db.sh",
            *noise_lines,
            error,
            "##[error]Process completed with exit code 1.",
        ]
    )


def consonant_code(i: int) -> str:
    """A different 5-letter code for every i, built only from consonants.

    No vowels means it can never spell words like 'error' or 'failed', and no digits
    means every line has a different shape, so nothing gets collapsed.
    """
    letters = "bcdfghjklmnpqrstvwxz"
    code = ""
    for _ in range(5):
        code += letters[i % len(letters)]
        i //= len(letters)
    return code


def test_repeated_lines_collapse_into_one():
    noise = [f"Waiting for database (attempt {i})" for i in range(1, 151)]

    result = build_excerpt_from_raw_log(make_log(noise))

    assert [line.line_number for line in result.lines] == [2, 152, 153]
    assert result.lines[0].text == "Waiting for database (attempt 1)  [repeated 150x]"
    assert result.lines[1].text == ERROR_LINE
    assert result.lines[2].text == "##[error]Process completed with exit code 1."
    assert result.original_line_count == 153
    assert result.truncated is False


def test_group_markers_are_not_in_the_excerpt():
    result = build_excerpt_from_raw_log(make_log(["some output"]))

    assert all("##[group]" not in line.text for line in result.lines)


def test_tiny_budget_keeps_the_error_and_drops_the_rest():
    noise = [f"Waiting for database (attempt {i})" for i in range(1, 151)]

    # Room for the error line (34 chars + 10 overhead) but nothing else.
    result = build_excerpt_from_raw_log(make_log(noise), budget_chars=50)

    assert [line.text for line in result.lines] == [ERROR_LINE]
    assert result.char_count <= 50


def test_huge_log_stays_inside_the_budget_and_keeps_the_error():
    noise = [f"compiling unit {consonant_code(i)}" for i in range(200_000)]
    raw_log = make_log(noise[:100_000] + [] + noise[100_000:])

    result = build_excerpt_from_raw_log(raw_log)

    assert result.original_line_count == 200_003
    assert result.char_count <= DEFAULT_BUDGET_CHARS
    assert any(line.text == ERROR_LINE for line in result.lines)
    assert len(result.lines) < 50


def test_many_errors_fill_the_budget_and_set_truncated():
    errors = [f"ERROR: step {consonant_code(i)} broke" for i in range(5_000)]
    raw_log = "\n".join(
        ["##[group]Run build", *errors, "##[error]Process completed with exit code 1."]
    )

    result = build_excerpt_from_raw_log(raw_log, budget_chars=2_000)

    assert result.truncated is True
    assert result.char_count <= 2_000
    assert len(result.lines) > 0


def test_a_giant_line_is_cut_down():
    giant = "ERROR: " + "x" * 5_000

    result = build_excerpt_from_raw_log(make_log([], error=giant))

    longest = max(len(line.text) for line in result.lines)
    assert longest <= MAX_LINE_CHARS + len("...")


def test_secrets_never_reach_the_excerpt():
    fake_token = "ghp_" + "AbC123dEf456GhI789jKl012MnO345pQr678"
    raw_log = make_log([f"using token {fake_token}"])

    result = build_excerpt_from_raw_log(raw_log)

    assert all(fake_token not in line.text for line in result.lines)


def test_log_without_errors_falls_back_to_the_tail():
    raw_log = "\n".join(
        [
            "##[group]Run tests",
            "step one",
            "step two",
            "##[error]Process completed with exit code 1.",
        ]
    )

    result = build_excerpt_from_raw_log(raw_log)

    assert [line.text for line in result.lines] == [
        "step one",
        "step two",
        "##[error]Process completed with exit code 1.",
    ]


def test_empty_input():
    result = build_excerpt([])

    assert result.lines == []
    assert result.original_line_count == 0
    assert result.truncated is False
