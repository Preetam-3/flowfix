import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

from app.schemas import ClassificationResult, Diagnosis, Excerpt, SavedReport


def init_db(db_path: Path) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)

    with closing(sqlite3.connect(db_path)) as connection:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS reports (
                id INTEGER PRIMARY KEY,
                created_at TEXT NOT NULL,
                filename TEXT NOT NULL,
                rule_category TEXT NOT NULL,
                excerpt_json TEXT NOT NULL,
                rule_result_json TEXT NOT NULL,
                diagnosis_json TEXT
            )
            """)
        connection.commit()


def save_report(
    db_path: Path,
    *,
    filename: str,
    excerpt: Excerpt,
    rule_result: ClassificationResult,
    diagnosis: Diagnosis | None,
) -> int:
    created_at = datetime.now(UTC).isoformat()
    diagnosis_json = diagnosis.model_dump_json() if diagnosis is not None else None

    with closing(sqlite3.connect(db_path)) as connection:
        cursor = connection.execute(
            """
            INSERT INTO reports (
                created_at,
                filename,
                rule_category,
                excerpt_json,
                rule_result_json,
                diagnosis_json
            )
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                created_at,
                filename,
                rule_result.category,
                excerpt.model_dump_json(),
                rule_result.model_dump_json(),
                diagnosis_json,
            ),
        )
        report_id = cursor.lastrowid
        if report_id is None:
            raise RuntimeError("SQLite did not return a report ID")

        connection.commit()

    return report_id


def get_report(db_path: Path, report_id: int) -> SavedReport | None:
    with closing(sqlite3.connect(db_path)) as connection:
        connection.row_factory = sqlite3.Row
        row = connection.execute(
            """
            SELECT id, created_at, filename, excerpt_json,
                   rule_result_json, diagnosis_json
            FROM reports
            WHERE id = ?
            """,
            (report_id,),
        ).fetchone()

    if row is None:
        return None

    diagnosis_json = row["diagnosis_json"]
    return SavedReport(
        id=row["id"],
        created_at=row["created_at"],
        filename=row["filename"],
        excerpt=Excerpt.model_validate_json(row["excerpt_json"]),
        rule_result=ClassificationResult.model_validate_json(row["rule_result_json"]),
        diagnosis=(
            Diagnosis.model_validate_json(diagnosis_json)
            if diagnosis_json is not None
            else None
        ),
    )
