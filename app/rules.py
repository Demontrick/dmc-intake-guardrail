import json
from datetime import date, datetime
from pathlib import Path
from app.schemas import ExtractedBrief, GuardrailResult

POLICY_PATH = Path(__file__).resolve().parent.parent / "config" / "policy.json"


def load_policy() -> dict:
    return json.loads(POLICY_PATH.read_text(encoding="utf-8"))


def evaluate_brief(inquiry_id: str, brief: ExtractedBrief, injection_flag: bool) -> GuardrailResult:
    if injection_flag or brief.prompt_injection_suspected:
        return GuardrailResult(
            inquiry_id=inquiry_id,
            status="BLOCKED_SECURITY",
            flags=["PROMPT_INJECTION_DETECTED"],
            extracted=brief,
        )

    policy = load_policy()
    flags: list[str] = []

    for field in policy["required_fields"]:
        val = getattr(brief, field, None)
        if val is None or (isinstance(val, list) and len(val) == 0):
            flags.append(f"MISSING_{field.upper()}")

    if brief.pax and brief.requested_vehicle in policy["vehicles"]:
        max_pax = policy["vehicles"][brief.requested_vehicle]["max_pax"]
        if brief.pax > max_pax:
            flags.append(f"CAPACITY_EXCEEDED:{brief.requested_vehicle}_MAX_{max_pax}")
        elif brief.requested_vehicle == "mercedes_v_class" and brief.pax >= 6:
            flags.append("LUGGAGE_CAPACITY_WARNING:NEED_SPRINTER_OR_2_VANS")

    if brief.budget_eur is not None and brief.pax and brief.nights:
        per_pax_night = brief.budget_eur / (brief.pax * brief.nights)
        min_spend = policy["min_spend_per_pax_per_night_eur"]
        if per_pax_night < min_spend:
            flags.append(f"UNDER_MIN_SPEND:{per_pax_night:.0f}_EUR_VS_{min_spend}_MIN")

    normalized_regions = {r.strip().lower() for r in (brief.regions or [])}
    has_north = any(k in normalized_regions for k in ("porto", "douro", "douro valley"))
    has_south = "algarve" in normalized_regions
    if brief.nights and len(normalized_regions) >= 3 and brief.nights < 5 and (has_north and has_south):
        flags.append("IMPOSSIBLE_GEOGRAPHY_PACE:NORTH_SOUTH_UNDER_5_NIGHTS")

    if brief.start_date and any(k in normalized_regions for k in ("comporta", "douro", "douro valley")):
        try:
            trip_start = datetime.strptime(brief.start_date[:10], "%Y-%m-%d").date()
            lead_days = (trip_start - date.today()).days
            if trip_start.month in (6, 7, 8, 9) and 0 <= lead_days < 30:
                flags.append(f"PEAK_SEASON_INVENTORY_RISK:{lead_days}D_LEAD_TIME")
        except ValueError:
            pass

    if any(f.startswith("MISSING_") for f in flags):
        status = "NEEDS_INFO"
    elif flags:
        status = "POLICY_FLAG"
    else:
        status = "READY_FOR_QUOTE"

    return GuardrailResult(inquiry_id=inquiry_id, status=status, flags=flags, extracted=brief)