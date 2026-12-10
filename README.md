# DMC Intake Guardrail

Privacy-first intake guardrail, deterministic policy engine, and AES-256-GCM encrypted booker vault for luxury Destination Management Companies (DMCs) in Portugal (`fastapi`, `ollama`, `phi4-mini:latest`, SQLite).

## Core Security & Architecture
- **Pre-LLM PII Tokenization (`scrubber.py`):** Replaces emails, international phone numbers, and passport/ID strings with reversible tokens (`PII_xxxxxxxx`) before prompt construction so raw PII never enters LLM context.
- **AES-256-GCM Booker Vault (`vault.py` & `db.py`):** Stores encrypted PII payloads (`sealed_pii`) in SQLite (`data/staging.db`) using keys loaded from `.env`.
- **Deterministic Rules & Prompt-Injection Guard (`rules.py`, `extractor.py`):** Blocks prompt-injection attempts and flags operational risks such as `LUGGAGE_CAPACITY_WARNING`, `IMPOSSIBLE_GEOGRAPHY_PACE`, and `PEAK_SEASON_INVENTORY_RISK`.
- **Gated Reveal & Audit Log (`main.py` & `static/`):** Prevents unverified security bypasses during review and requires an authorized booker key (`X-Booker-Key`) via `POST /queue/{inquiry_id}/reveal` with `audit_log` tracking.

## Local Setup
1. Create and activate a Python virtual environment, then install dependencies (`fastapi`, `uvicorn`, `pydantic`, `ollama`, `cryptography`, `python-dotenv`).
2. Ensure Ollama is running locally with `phi4-mini:latest` pulled.
3. Configure `.env` with your encryption and booker access keys (never commit `.env`).
4. Start the FastAPI server with `uvicorn` and open the operator interface at `GET /`.