from typing import Annotated, Optional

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


class RuleSpec(BaseModel):
    category: str
    rule_name: str
    pattern: str
    confidence: float
    context_before: int = 0
    context_after: int = 0
