from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.llm.client import LLMError
from app.llm.fake import FakeLLMClient
from app.main import app, get_db_path, get_llm_client
from app.storage.db import init_db

LOG_DIR = Path(__file__).resolve().parents[1] / "data" / "sample_logs"

FILENAME = "missing-dependency.txt"
ERROR_TEXT = "ModuleNotFoundError: No module named 'fastapi'"
SAMPLE_LOG = (
    "##[group]Run Python\n"
    f"{ERROR_TEXT}\n"
    "##[error]Process completed with exit code 1.\n"
    "##[endgroup]\n"
).encode("utf-8")

GOOD_REPLY = (
    '{"category":"dependency",'
    '"root_cause":"FastAPI is missing from the CI environment.",'
    '"evidence_lines":[2],'
    '"confidence":"confirmed"}'
)


@pytest.fixture
def api_client(tmp_path, monkeypatch):
    db_path = tmp_path / "flowfix-test.db"
    init_db(db_path)

    # pytest restores the original dependency overrides after each test.
    monkeypatch.setitem(app.dependency_overrides, get_db_path, lambda: db_path)
    monkeypatch.setitem(app.dependency_overrides, get_llm_client, lambda: None)

    with TestClient(app) as client:
        yield client


def upload_log(client, content=SAMPLE_LOG, filename=FILENAME):
    return client.post(
        "/analyze",
        files={"file": (filename, content, "text/plain")},
    )


def test_health(api_client):
    response = api_client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"Message": "This is for health check"}


@pytest.mark.parametrize(
    "filename, expected_category",
    [
        ("01-Failing_Pytest.txt", "test_failure"),
        ("02-missing-dependency.txt", "dependency"),
        ("03-bad-docker-build.txt", "build"),
        ("04-Missing_Secret_or_Env_Var.txt", "config_or_secret"),
        ("05-Lint_or_syntax_Error.txt", "lint"),
    ],
)
def test_analyze_sample_logs(api_client, filename, expected_category):
    log_path = LOG_DIR / filename
    response = upload_log(api_client, log_path.read_bytes(), log_path.name)

    assert response.status_code == 200, response.text

    body = response.json()
    rule_result = body["rule_result"]
    assert body["id"] > 0
    assert rule_result["category"] == expected_category
    assert 0.0 <= rule_result["confidence"] <= 1.0
    assert rule_result["evidence"]
    assert body["diagnosis"] is None


def test_analyze_saves_report_that_can_be_retrieved(api_client, monkeypatch):
    fake = FakeLLMClient([GOOD_REPLY])
    monkeypatch.setitem(app.dependency_overrides, get_llm_client, lambda: fake)

    response = upload_log(api_client)

    assert response.status_code == 200, response.text
    result = response.json()
    assert result["rule_result"]["category"] == "dependency"
    assert result["diagnosis"]["category"] == "dependency"
    assert result["diagnosis"]["evidence_lines"] == [2]
    assert len(fake.calls) == 1

    response = api_client.get(f"/reports/{result['id']}")

    assert response.status_code == 200, response.text
    saved = response.json()
    assert saved["id"] == result["id"]
    assert saved["filename"] == FILENAME
    assert saved["created_at"]
    assert saved["rule_result"] == result["rule_result"]
    assert saved["diagnosis"] == result["diagnosis"]
    assert any(
        line["line_number"] == 2 and line["text"] == ERROR_TEXT
        for line in saved["excerpt"]["lines"]
    )


def test_analyze_saves_rule_result_when_llm_request_fails(api_client, monkeypatch):
    fake = FakeLLMClient([LLMError("network down")])
    monkeypatch.setitem(app.dependency_overrides, get_llm_client, lambda: fake)

    response = upload_log(api_client)

    assert response.status_code == 200, response.text
    result = response.json()
    assert result["rule_result"]["category"] == "dependency"
    assert result["diagnosis"] is None
    assert len(fake.calls) == 1

    response = api_client.get(f"/reports/{result['id']}")

    assert response.status_code == 200, response.text
    saved = response.json()
    assert saved["rule_result"] == result["rule_result"]
    assert saved["diagnosis"] is None


def test_analyze_works_without_an_llm_client(api_client):
    response = upload_log(api_client)

    assert response.status_code == 200, response.text
    assert response.json()["rule_result"]["category"] == "dependency"
    assert response.json()["diagnosis"] is None


def test_get_unknown_report_returns_404(api_client):
    response = api_client.get("/reports/999")

    assert response.status_code == 404
    assert response.json() == {"detail": "Report not found"}


@pytest.mark.parametrize(
    "content",
    [b"", b" \n\t", b"\xef\xbb\xbf"],
    ids=["empty", "whitespace", "utf-8-bom-only"],
)
def test_analyze_empty_upload_returns_400(api_client, content):
    response = upload_log(api_client, content, "empty.txt")

    assert response.status_code == 400
    assert response.json() == {"detail": "The uploaded file is empty."}


def test_analyze_invalid_utf8_returns_400(api_client):
    response = upload_log(api_client, b"\xff\xfe", "invalid.txt")

    assert response.status_code == 400
    assert response.json() == {"detail": "The uploaded file is not valid UTF-8 text."}
