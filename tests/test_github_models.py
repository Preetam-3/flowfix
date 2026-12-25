import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.github.models import Job, JobStep, WorkflowRun

FIXTURES = Path(__file__).parent / "fixtures" / "github"


def load_workflow_data():
    return json.loads((FIXTURES / "run.json").read_text())


def load_jobs_data():
    return json.loads((FIXTURES / "jobs.json").read_text())


def test_parse_workflow_run():
    data = load_workflow_data()
    result = WorkflowRun.model_validate(data)

    assert result.id == data["id"]
    assert result.run_attempt == data["run_attempt"]
    assert result.conclusion == "failure"


def test_parse_jobs_and_steps():
    payload = load_jobs_data()
    jobs = [Job.model_validate(job) for job in payload["jobs"]]

    failed_jobs = [job for job in jobs if job.conclusion == "failure"]

    assert failed_jobs
    assert failed_jobs[0].steps
    assert all(isinstance(step, JobStep) for step in failed_jobs[0].steps)


def test_unexpected_fields():
    data = load_workflow_data()
    data["unexpected_field"] = "test"

    result = WorkflowRun.model_validate(data)

    assert "unexpected_field" not in result.model_dump()


def test_nullable_fields():
    job = load_jobs_data()["jobs"][0]
    job["status"] = "in_progress"
    job["conclusion"] = None
    job["completed_at"] = None

    result = Job.model_validate(job)

    assert result.status == "in_progress"
    assert result.conclusion is None
    assert result.completed_at is None


def test_reject_invalid_job_id():
    job = load_jobs_data()["jobs"][0]
    job["id"] = "invalid-job-id"

    with pytest.raises(ValidationError):
        Job.model_validate(job)
