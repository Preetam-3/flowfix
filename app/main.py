import os
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, File, HTTPException, UploadFile

from app.classifier.rules import classify_steps
from app.llm.client import GroqClient, LLMClient, LLMError
from app.llm.diagnose import diagnose
from app.parsing.cleaner import clean_log
from app.parsing.excerpt import build_excerpt
from app.parsing.redact import redact_lines
from app.parsing.steps import split_into_steps
from app.schemas import AnalyzeResponse, SavedReport
from app.storage.db import get_report, init_db, save_report

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DB_PATH = PROJECT_ROOT / "data" / "flowfix.db"

app = FastAPI(title="FlowFix")


def get_db_path() -> Path:
    init_db(DEFAULT_DB_PATH)
    return DEFAULT_DB_PATH


def get_llm_client() -> LLMClient | None:
    if not os.getenv("GROQ_API_KEY", "").strip():
        return None

    return GroqClient()


@app.get("/health")
def health_check() -> dict[str, str]:
    return {"Message": "This is for health check"}


@app.post("/analyze", response_model=AnalyzeResponse)
def analyze(
    file: Annotated[UploadFile, File(description="A GitHub Actions log (.txt)")],
    db_path: Annotated[Path, Depends(get_db_path)],
    llm_client: Annotated[LLMClient | None, Depends(get_llm_client)],
) -> AnalyzeResponse:
    raw_bytes = file.file.read()

    try:
        text = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise HTTPException(
            status_code=400,
            detail="The uploaded file is not valid UTF-8 text.",
        ) from exc

    if not text.strip():
        raise HTTPException(
            status_code=400,
            detail="The uploaded file is empty.",
        )

    cleaned_lines = clean_log(text)
    redacted_lines = redact_lines(cleaned_lines)
    steps = split_into_steps(redacted_lines)

    rule_result = classify_steps(steps)
    excerpt = build_excerpt(steps)

    diagnosis = None
    if llm_client is not None:
        try:
            diagnosis = diagnose(excerpt, llm_client)
        except LLMError:
            diagnosis = None

    report_id = save_report(
        db_path,
        filename=file.filename or "uploaded.log",
        excerpt=excerpt,
        rule_result=rule_result,
        diagnosis=diagnosis,
    )

    return AnalyzeResponse(
        id=report_id,
        rule_result=rule_result,
        diagnosis=diagnosis,
    )


@app.get("/reports/{report_id}", response_model=SavedReport)
def read_report(
    report_id: int,
    db_path: Annotated[Path, Depends(get_db_path)],
) -> SavedReport:
    report = get_report(db_path, report_id)

    if report is None:
        raise HTTPException(status_code=404, detail="Report not found")

    return report
