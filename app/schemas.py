from typing import Literal, Optional
from pydantic import BaseModel, Field


class RawInquiry(BaseModel):
    inquiry_id: str = Field(..., min_length=1)
    channel: Literal["email", "whatsapp", "web_form"]
    raw_text: str = Field(..., min_length=5, max_length=8000)


class ExtractedBrief(BaseModel):
    language: str = Field(..., description="ISO language code, e.g., en, pt, fr")
    start_date: Optional[str] = Field(None, description="YYYY-MM-DD if stated, else null")
    nights: Optional[int] = Field(None, ge=1, le=60)
    pax: Optional[int] = Field(None, ge=1, le=200)
    regions: list[str] = Field(default_factory=list)
    requested_vehicle: Optional[str] = None
    budget_eur: Optional[float] = Field(None, ge=0)
    hotel_tier: Optional[Literal["4-star", "5-star", "villa", "unspecified"]] = "unspecified"
    prompt_injection_suspected: bool = False


class GuardrailResult(BaseModel):
    inquiry_id: str
    status: Literal["READY_FOR_QUOTE", "NEEDS_INFO", "POLICY_FLAG", "BLOCKED_SECURITY"]
    flags: list[str] = Field(default_factory=list)
    extracted: ExtractedBrief