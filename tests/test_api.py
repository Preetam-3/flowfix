from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)

# Same trick as test_classifier.py: build the path from this file's location,
# so the tests work no matter which folder you run pytest from.
LOG_DIR = Path(__file__).resolve().parents[1] / "data/sample_logs"


def test_health():
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"Message": "This is for health check"}


# parametrize runs the same test once per (file name, expected category) pair,
# so one test function covers all five sample logs.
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
def test_analyze_sample_logs(filename, expected_category):
    log_path = LOG_DIR / filename

    # files={"file": (name, bytes, content_type)}: the key "file" must match
    # the parameter name in the /analyze route.
    response = client.post(
        "/analyze",
        files={"file": (log_path.name, log_path.read_bytes(), "text/plain")},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["category"] == expected_category
    assert 0.0 <= body["confidence"] <= 1.0
    assert len(body["evidence"]) > 0


def test_analyze_empty_file_returns_400():
    response = client.post(
        "/analyze",
        files={"file": ("empty.txt", b"", "text/plain")},
    )

    assert response.status_code == 400


def test_analyze_non_text_file_returns_400():
    # \xff can never appear in valid UTF-8, so this fake "PDF" must be rejected.
    fake_pdf = b"%PDF-1.4\n\xff\xfe\x00\x80"

    response = client.post(
        "/analyze",
        files={"file": ("fake.pdf", fake_pdf, "application/pdf")},
    )

    assert response.status_code == 400
