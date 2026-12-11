from app.parsing.cleaner import clean_line, clean_log, split_timestamp, strip_ansi
from app.schemas import CleanedLine


def test_strip_ansi():
    raw_log = "\x1b[36;1mruff check .\x1b[0m"

    result = strip_ansi(raw_log)

    assert result == "ruff check ."


def test_split_timestamp():
    raw_log = "2026-12-09T20:20:25.9661780Z Hosted Compute Agent"

    result = split_timestamp(raw_log)

    assert result == ("2026-12-09T20:20:25.9661780Z", "Hosted Compute Agent")


def test_clean_line():
    raw_log = "2026-12-09T20:20:25.9686796Z Prepare workflow directory"

    result = clean_line(raw_log, line_number=2)

    assert result.line_number == 2
    assert result.timestamp == "2026-12-09T20:20:25.9686796Z"
    assert result.text == "Prepare workflow directory"
    assert result.raw == "2026-12-09T20:20:25.9686796Z Prepare workflow directory"


def test_clean_log_crlf_and_mixed_line_endings():
    raw_log = (
        "\x1b[32m2026-12-10T16:15:00.1234567Z Step one\x1b[0m\r\n"
        "2026-12-10T16:15:01.0000000Z Step two\n"
        "2026-12-10T16:15:02.0000000Z Step three\r\n"
    )

    result = clean_log(raw_log)

    assert len(result) == 3
    assert [item.line_number for item in result] == [1, 2, 3]
    assert [item.text for item in result] == ["Step one", "Step two", "Step three"]
    assert [item.raw for item in result] == [
        "\x1b[32m2026-12-10T16:15:00.1234567Z Step one\x1b[0m",
        "2026-12-10T16:15:01.0000000Z Step two",
        "2026-12-10T16:15:02.0000000Z Step three",
    ]


def test_clean_log_preserves_line_numbers_across_blank_lines():
    raw_log = "First line\r\n\r\nThird line\r\n"

    result = clean_log(raw_log)

    assert result == [
        CleanedLine(line_number=1, timestamp=None, text="First line", raw="First line"),
        CleanedLine(line_number=2, timestamp=None, text="", raw=""),
        CleanedLine(line_number=3, timestamp=None, text="Third line", raw="Third line"),
    ]
