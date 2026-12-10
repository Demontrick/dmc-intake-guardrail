import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from app.schemas import GuardrailResult
from app.vault import seal_pii_map, unseal_pii_map

DB_PATH = Path(__file__).resolve().parent.parent / "data" / "staging.db"


def get_conn() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with get_conn() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS staged_inquiries (
                inquiry_id TEXT PRIMARY KEY,
                channel TEXT NOT NULL,
                scrubbed_text TEXT NOT NULL,
                sealed_pii TEXT NOT NULL DEFAULT '',
                guardrail_status TEXT NOT NULL,
                flags_json TEXT NOT NULL,
                extracted_json TEXT NOT NULL,
                review_decision TEXT NOT NULL DEFAULT 'PENDING_REVIEW',
                reviewer_note TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        cols = {row["name"] for row in conn.execute("PRAGMA table_info(staged_inquiries)").fetchall()}
        if "sealed_pii" not in cols:
            conn.execute("ALTER TABLE staged_inquiries ADD COLUMN sealed_pii TEXT NOT NULL DEFAULT ''")

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS audit_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                inquiry_id TEXT NOT NULL,
                event TEXT NOT NULL,
                detail TEXT,
                created_at TEXT NOT NULL
            )
            """
        )


def log_event(inquiry_id: str, event: str, detail: str = "") -> None:
    now = datetime.now(timezone.utc).isoformat()
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO audit_log (inquiry_id, event, detail, created_at) VALUES (?, ?, ?, ?)",
            (inquiry_id, event, detail, now),
        )


def stage_result(
    channel: str,
    scrubbed_text: str,
    result: GuardrailResult,
    pii_map: dict[str, str] | None = None,
) -> bool:
    now = datetime.now(timezone.utc).isoformat()
    sealed_blob = seal_pii_map(pii_map or {})
    with get_conn() as conn:
        cur = conn.execute(
            """
            INSERT OR IGNORE INTO staged_inquiries
            (inquiry_id, channel, scrubbed_text, sealed_pii, guardrail_status, flags_json, extracted_json, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                result.inquiry_id,
                channel,
                scrubbed_text,
                sealed_blob,
                result.status,
                json.dumps(result.flags),
                result.extracted.model_dump_json(),
                now,
                now,
            ),
        )
        inserted = cur.rowcount > 0
    log_event(
        result.inquiry_id,
        "STAGED" if inserted else "DUPLICATE_IGNORED",
        f"status={result.status} flags={result.flags} tokens={len(pii_map or {})}",
    )
    return inserted


def update_review(inquiry_id: str, decision: str, note: str = "") -> bool:
    now = datetime.now(timezone.utc).isoformat()
    with get_conn() as conn:
        cur = conn.execute(
            """
            UPDATE staged_inquiries
            SET review_decision = ?, reviewer_note = ?, updated_at = ?
            WHERE inquiry_id = ?
            """,
            (decision, note, now, inquiry_id),
        )
        updated = cur.rowcount > 0
    if updated:
        log_event(inquiry_id, f"REVIEW_{decision}", note)
    return updated


def list_staged() -> list[dict]:
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT
                inquiry_id,
                channel,
                scrubbed_text,
                CASE WHEN sealed_pii != '' THEN 1 ELSE 0 END AS has_sealed_pii,
                guardrail_status,
                flags_json,
                extracted_json,
                review_decision,
                reviewer_note,
                created_at,
                updated_at
            FROM staged_inquiries
            ORDER BY created_at DESC
            """
        ).fetchall()
    return [dict(r) for r in rows]


def reveal_inquiry_pii(inquiry_id: str, actor: str = "booker") -> dict | None:
    with get_conn() as conn:
        row = conn.execute(
            """
            SELECT inquiry_id, review_decision, guardrail_status, sealed_pii
            FROM staged_inquiries
            WHERE inquiry_id = ?
            """,
            (inquiry_id,),
        ).fetchone()
    if row is None:
        return {"error": "NOT_FOUND"}
    if row["guardrail_status"] == "BLOCKED_SECURITY":
        return {"error": "BLOCKED_SECURITY"}
    if row["review_decision"] != "APPROVED":
        return {"error": "NOT_APPROVED"}

    pii_map = unseal_pii_map(row["sealed_pii"])
    log_event(inquiry_id, "PII_REVEALED", f"actor={actor} tokens={list(pii_map.keys())}")
    return {"inquiry_id": inquiry_id, "pii": pii_map}