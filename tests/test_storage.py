from datetime import datetime, timedelta

import pytest

from app.schemas import ClassificationResult, Diagnosis, EvidenceLine, Excerpt
from app.storage.db import get_report, init_db, save_report


@pytest.fixture
def db_path(tmp_path):
    path = tmp_path / "flowfix-test.db"
    init_db(path)
    return path


@pytest.fixture
def report_data():
    evidence = EvidenceLine(
        line_number=135,
        step_name="Run Python",
        text="ModuleNotFoundError: No module named 'fastapi'",
    )

    return {
        "filename": "02-missing-dependency.txt",
        "excerpt": Excerpt(
            lines=[evidence],
            original_line_count=136,
            char_count=len(evidence.text),
            truncated=False,
        ),
        "rule_result": ClassificationResult(
            category="dependency",
            confidence=0.88,
            matched_rules=["python_module_or_import_error"],
            evidence=[evidence],
        ),
        "diagnosis": Diagnosis(
            category="dependency",
            root_cause="FastAPI is missing from the CI environment.",
            evidence_lines=[135],
            confidence="confirmed",
        ),
    }


def test_save_and_load_report(db_path, report_data):
    report_id = save_report(db_path, **report_data)

    saved = get_report(db_path, report_id)

    assert saved is not None
    assert saved.id == report_id
    assert saved.filename == report_data["filename"]
    assert saved.excerpt == report_data["excerpt"]
    assert saved.rule_result == report_data["rule_result"]
    assert saved.diagnosis == report_data["diagnosis"]
    assert datetime.fromisoformat(saved.created_at).utcoffset() == timedelta(0)


def test_get_report_returns_none_for_missing_id(db_path):
    assert get_report(db_path, 999) is None


def test_save_and_load_report_without_diagnosis(db_path, report_data):
    report_data["diagnosis"] = None

    report_id = save_report(db_path, **report_data)
    saved = get_report(db_path, report_id)

    assert saved is not None
    assert saved.rule_result == report_data["rule_result"]
    assert saved.diagnosis is None


def test_init_db_preserves_existing_reports(db_path, report_data):
    report_id = save_report(db_path, **report_data)
    before = get_report(db_path, report_id)
    assert before is not None

    init_db(db_path)

    assert get_report(db_path, report_id) == before
