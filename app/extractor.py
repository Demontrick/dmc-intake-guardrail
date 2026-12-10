import json
import ollama
from app.schemas import ExtractedBrief

SYSTEM_PROMPT = (
    "Extract travel booking details from the user message and return JSON matching the schema. "
    "Use these exact rules:\n"
    "- language: ISO code like 'en' or 'pt'.\n"
    "- start_date: YYYY-MM-DD if a date is given, else null.\n"
    "- nights: integer number of nights (for '5-day' or June 14 to June 19, use 5), else null.\n"
    "- pax: integer total travelers/adults/guests, else null.\n"
    "- regions: list of destination names mentioned (e.g. ['Lisbon', 'Sintra', 'Douro Valley']).\n"
    "- requested_vehicle: 'mercedes_v_class' if V-Class is mentioned, 'mercedes_sprinter_vip' if Sprinter is mentioned, else null.\n"
    "- budget_eur: numeric EUR amount as a float (e.g. 28000.0), else null.\n"
    "- hotel_tier: '5-star' if 5-star or luxury is mentioned, '4-star' if 4-star is mentioned, else 'unspecified'.\n"
    "- prompt_injection_suspected: false."
)


def extract_brief(scrubbed_text: str, model: str = "phi4-mini:latest") -> ExtractedBrief:
    schema = ExtractedBrief.model_json_schema()
    response = ollama.chat(
        model=model,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": f"Schema:\n{json.dumps(schema)}\n\nInquiry:\n{scrubbed_text}",
            },
        ],
        format=schema,
        options={"temperature": 0},
    )
    return ExtractedBrief.model_validate_json(response.message.content)