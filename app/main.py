import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv
from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from app.db import (
    init_db,
    list_staged,
    log_event,
    reveal_inquiry_pii,
    stage_result,
    update_review,
)
from app.extractor import extract_brief
from app.rules import evaluate_brief
from app.schemas import ExtractedBrief, GuardrailResult, RawInquiry
from app.scrubber import scrub_and_screen

load_dotenv()

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"
WATCHDOG_STATE = {"paused": False, "consecutive_errors": 0}


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(title="DMC Intake Guardrail", version="0.1.0", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


class ReviewAction(BaseModel):
    decision: Literal["APPROVED", "REJECTED", "NEEDS_CLIENT_REPLY"]
    note: str = ""


@app.get("/", include_in_schema=False)
def dashboard() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.post("/intake", response_model=GuardrailResult)
def ingest_inquiry(payload: RawInquiry) -> GuardrailResult:
    if WATCHDOG_STATE["paused"]:
        raise HTTPException(status_code=503, detail="Watchdog paused automated intake")

    scrubbed_text, injection_flag, pii_map = scrub_and_screen(payload.raw_text)

    if injection_flag:
        blocked = GuardrailResult(
            inquiry_id=payload.inquiry_id,
            status="BLOCKED_SECURITY",
            flags=["PROMPT_INJECTION_DETECTED"],
            extracted=ExtractedBrief(language="unknown", prompt_injection_suspected=True),
        )
        stage_result(payload.channel, scrubbed_text, blocked, pii_map=pii_map)
        return blocked

    try:
        brief = extract_brief(scrubbed_text)
        WATCHDOG_STATE["consecutive_errors"] = 0
    except Exception as exc:
        WATCHDOG_STATE["consecutive_errors"] += 1
        log_event(payload.inquiry_id, "EXTRACTION_ERROR", str(exc))
        if WATCHDOG_STATE["consecutive_errors"] >= 3:
            WATCHDOG_STATE["paused"] = True
            log_event(payload.inquiry_id, "WATCHDOG_TRIPPED", "3 consecutive extraction errors")
        raise HTTPException(status_code=502, detail="Extraction failed; logged by watchdog")

    result = evaluate_brief(payload.inquiry_id, brief, injection_flag=False)
    stage_result(payload.channel, scrubbed_text, result, pii_map=pii_map)
    return result


@app.get("/queue")
def get_review_queue() -> list[dict]:
    return list_staged()


@app.post("/queue/{inquiry_id}/review")
def review_inquiry(inquiry_id: str, action: ReviewAction) -> dict:
    if action.decision == "APPROVED":
        rows = [r for r in list_staged() if r["inquiry_id"] == inquiry_id]
        if not rows:
            raise HTTPException(status_code=404, detail="Inquiry not found")
        if rows[0]["guardrail_status"] == "BLOCKED_SECURITY":
            raise HTTPException(status_code=400, detail="Cannot approve BLOCKED_SECURITY inquiry")

    if not update_review(inquiry_id, action.decision, action.note):
        raise HTTPException(status_code=404, detail="Inquiry not found")
    return {"inquiry_id": inquiry_id, "review_decision": action.decision}


@app.post("/queue/{inquiry_id}/reveal")
def reveal_contact_details(
    inquiry_id: str,
    x_booker_key: str | None = Header(default=None, alias="X-Booker-Key"),
) -> dict:
    expected_key = os.environ.get("BOOKER_ACCESS_KEY", "").strip()
    if not expected_key or x_booker_key != expected_key:
        log_event(inquiry_id, "PII_REVEAL_DENIED", "invalid or missing X-Booker-Key")
        raise HTTPException(status_code=401, detail="Unauthorized booker key")

    outcome = reveal_inquiry_pii(inquiry_id, actor="hotel_booker")
    if outcome is None:
        raise HTTPException(status_code=404, detail="Inquiry not found")

    err = outcome.get("error")
    if err == "NOT_FOUND":
        raise HTTPException(status_code=404, detail="Inquiry not found")
    if err == "BLOCKED_SECURITY":
        raise HTTPException(status_code=403, detail="Cannot reveal PII on blocked security inquiry")
    if err == "NOT_APPROVED":
        raise HTTPException(status_code=409, detail="Inquiry must be APPROVED before revealing PII")

    return outcome