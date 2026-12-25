from datetime import datetime

from pydantic import BaseModel


class WorkflowRun(
    BaseModel
):  # This represents one execution of a GitHub Actions workflow.
    id: int  # Unique workflow run ID
    name: str
    head_branch: str | None
    head_sha: str
    run_attempt: int
    workflow_id: int  # ID of the worrflow itself
    event: str  # Ex.- push, pull
    status: str
    conclusion: str | None
    created_at: datetime
    html_url: str  # Link to the workflow run


class JobStep(BaseModel):
    number: int  # step number
    name: str  # step name
    conclusion: str | None


class Job(BaseModel):
    id: int
    run_id: int
    name: str
    status: str
    conclusion: str | None
    started_at: datetime | None
    completed_at: datetime | None
    steps: list[JobStep]


class GitHubError(Exception):
    """Base exception for GitHub integration failures."""


class GitHubResponseError(GitHubError):
    """GitHub returned data that FlowFix could not validate or interpret."""
