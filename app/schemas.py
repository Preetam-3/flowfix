from typing import Annotated, Literal, Optional

from pydantic import BaseModel, Field


class CleanedLine(BaseModel):
    line_number: Annotated[int, Field(ge=1)]
    timestamp: Optional[str] = None
    text: str
    raw: str


class LogStep(BaseModel):
    name: str
    index: Annotated[int, Field(ge=0)]
    lines: list[CleanedLine] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    failed: bool = False


class EvidenceLine(BaseModel):
    line_number: int
    step_name: str
    text: str


class ClassificationResult(BaseModel):
    category: str
    confidence: float
    matched_rules: list[str]
    evidence: list[EvidenceLine]


class Excerpt(BaseModel):
    lines: list[EvidenceLine] = Field(default_factory=list)
    original_line_count: int = 0
    char_count: int = 0
    truncated: bool = False


class Diagnosis(BaseModel):
    category: Literal[
        "config_or_secret", "lint", "dependency", "build", "test_failure", "unknown"
    ]
    root_cause: str
    evidence_lines: list[int] = Field(default_factory=list)
    confidence: Literal["confirmed", "likely", "possible"]


class SavedReport(BaseModel):
    id: int
    created_at: str
    filename: str
    excerpt: Excerpt
    rule_result: ClassificationResult
    diagnosis: Diagnosis | None


class AnalyzeResponse(BaseModel):
    id: int
    rule_result: ClassificationResult
    diagnosis: Diagnosis | None
