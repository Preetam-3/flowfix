from pathlib import Path

from app.classifier.rules import classify_raw_log
from app.schemas import ClassificationResult

LOG_DIR = Path(__file__).resolve().parents[1] / "data/sample_logs"


def test_dependency_failure():
    raw_log = (LOG_DIR / "02-missing-dependency.txt").read_text(encoding="utf-8")

    result = classify_raw_log(raw_log)

    assert result.category == "dependency"
    assert "python_module_or_import_error" in result.matched_rules
    assert any("ModuleNotFoundError" in e.text for e in result.evidence)


def test_pytest_failure():
    raw_log = (LOG_DIR / "01-Failing_Pytest.txt").read_text(encoding="utf-8")

    result = classify_raw_log(raw_log)

    assert result.category == "test_failure"
    assert "assertion_error" in result.matched_rules
    assert any("AssertionError" in e.text for e in result.evidence)


def test_docker_build_failure():
    raw_log = (LOG_DIR / "03-bad-docker-build.txt").read_text(encoding="utf-8")

    result = classify_raw_log(raw_log)

    assert result.category == "build"
    assert "docker_or_build_failure" in result.matched_rules
    assert any("failed to solve" in e.text for e in result.evidence)


def test_missing_secret():
    raw_log = (LOG_DIR / "04-Missing_Secret_or_Env_Var.txt").read_text(encoding="utf-8")

    result = classify_raw_log(raw_log)

    assert result.category == "config_or_secret"
    assert "env_var_missing_or_empty" in result.matched_rules
    assert any("OPENAI_API_KEY" in e.text for e in result.evidence)


def test_lint_failure():
    raw_log = (LOG_DIR / "05-Lint_or_syntax_Error.txt").read_text(encoding="utf-8")

    result = classify_raw_log(raw_log)

    assert result.category == "lint"
    assert "python_syntax_or_indent_error" in result.matched_rules
    assert any("SyntaxError" in e.text for e in result.evidence)


def test_unknown_failure():
    raw_log = (
        "##[group]Run custom script\n"
        "Unexpected operation failure\n"
        "##[error]Process completed with exit code 1.\n"
        "##[endgroup]\n"
    )

    result = classify_raw_log(raw_log)

    assert result.category == "unknown"
    assert result.confidence == 0.25
    assert "fallback_tail_lines" in result.matched_rules
    assert len(result.evidence) > 0


def test_empty_log():
    result = classify_raw_log("")

    assert result.category == "unknown"
    assert result.evidence == []


def test_confidence_range():
    for file in LOG_DIR.glob("*.txt"):
        raw_log = file.read_text(encoding="utf-8")

        result = classify_raw_log(raw_log)

        assert 0.0 <= result.confidence <= 1.0


def test_evidence_line_numbers():
    for file in LOG_DIR.glob("*.txt"):
        raw_log = file.read_text(encoding="utf-8")

        result = classify_raw_log(raw_log)

        for evidence in result.evidence:
            assert 1 <= evidence.line_number <= len(raw_log.splitlines())


def test_evidence_deduplication():
    raw_log = (
        "##[group]Run pytest\n"
        "================ FAILURES ================\n"
        "AssertionError: assert 4 == 5\n"
        "FAILED tests/test_app.py::test_add\n"
        "================ 1 failed ================\n"
        "##[error]Process completed with exit code 1.\n"
        "##[endgroup]\n"
    )

    result = classify_raw_log(raw_log)

    evidence_keys = [(e.line_number, e.step_name, e.text) for e in result.evidence]

    assert result.category == "test_failure"
    assert len(evidence_keys) == len(set(evidence_keys))


def test_classification_result_schema():
    raw_log = "ModuleNotFoundError: No module named 'fastapi'"

    result = classify_raw_log(raw_log)

    assert isinstance(result, ClassificationResult)

    data = result.model_dump()

    assert set(data.keys()) == {
        "category",
        "confidence",
        "matched_rules",
        "evidence",
    }
