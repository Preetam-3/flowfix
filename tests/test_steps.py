from app.parsing.cleaner import clean_log
from app.parsing.steps import (
    split_into_steps,
    parse_steps_from_raw_log,
)


def test_failed_step():
    raw_log = "##[group]Run pytest\n##[error]Something went wrong\n##[endgroup]\n"

    result = split_into_steps(clean_log(raw_log))

    assert len(result) == 1
    assert result[0].name == "Run pytest"
    assert result[0].failed is True
    assert result[0].errors == ["Something went wrong"]


def test_warning_step():
    raw_log = (
        "##[group]Install dependencies\n##[warning]Deprecated package\n##[endgroup]\n"
    )

    result = split_into_steps(clean_log(raw_log))

    assert len(result) == 1
    assert result[0].failed is False
    assert result[0].warnings == ["Deprecated package"]
    assert result[0].errors == []


def test_nonzero_exit_code():
    raw_log = "##[group]Run pytest\nProcess completed with exit code 1.\n##[endgroup]\n"

    result = split_into_steps(clean_log(raw_log))

    assert result[0].failed is True
    assert result[0].errors == []


def test_runner_preamble():
    raw_log = (
        "Current runner version: 2.338.2\n"
        "Hosted Compute Agent\n"
        "##[group]Run pytest\n"
        "Running tests\n"
        "##[endgroup]\n"
    )

    result = split_into_steps(clean_log(raw_log))

    assert len(result) == 2
    assert result[0].name == "Runner Setup / Preamble"
    assert result[0].index == 0
    assert len(result[0].lines) == 2
    assert result[1].name == "Run pytest"
    assert result[1].index == 1


def test_lines_after_group():
    raw_log = (
        "##[group]Run pytest\n"
        "##[endgroup]\n"
        "AssertionError: assert 4 == 5\n"
        "##[error]Process completed with exit code 1.\n"
    )

    result = split_into_steps(clean_log(raw_log))

    assert len(result) == 1
    assert result[0].name == "Run pytest"
    assert len(result[0].lines) == 4
    assert result[0].lines[2].text == "AssertionError: assert 4 == 5"
    assert result[0].failed is True


def test_empty_input():
    result = split_into_steps([])

    assert result == []


def test_parse_steps_from_raw_log():
    raw_log = (
        "2026-12-10T16:15:00Z ##[group]Run pytest\n"
        "2026-12-10T16:15:01Z AssertionError: assert 4 == 5\n"
        "2026-12-10T16:15:02Z ##[error]Process completed with exit code 1.\n"
        "2026-12-10T16:15:03Z ##[endgroup]\n"
    )

    result = parse_steps_from_raw_log(raw_log)

    assert len(result) == 1
    assert result[0].name == "Run pytest"
    assert result[0].failed is True
    assert len(result[0].lines) == 4
    assert result[0].lines[1].line_number == 2
    assert result[0].lines[1].timestamp == "2026-12-10T16:15:01Z"
    assert result[0].lines[1].text == "AssertionError: assert 4 == 5"
