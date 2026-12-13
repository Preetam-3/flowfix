from typing import Annotated

from fastapi import FastAPI, File, HTTPException, UploadFile

from app.classifier.rules import classify_raw_log
from app.schemas import ClassificationResult

app = FastAPI(title="FlowFix")


@app.get("/health")
def health_check():
    return {"Message": "This is for health check"}


@app.post("/analyze", response_model=ClassificationResult)
async def analyze(
    file: Annotated[UploadFile, File(description="A GitHub Actions log (.txt)")],
):
    raw_bytes = await file.read()

    # Empty (or whitespace-only) file: a clear 400 instead of a confusing result.
    if not raw_bytes.strip():
        raise HTTPException(status_code=400, detail="The uploaded file is empty.")

    try:
        text = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise HTTPException(
            status_code=400,
            detail="The uploaded file is not valid UTF-8 text. Please upload a log file.",
        )

    # One call runs the whole pipeline: cleaner -> steps -> rules.
    # No parsing or rule logic lives in this file; the API only receives and returns.
    return classify_raw_log(text)
