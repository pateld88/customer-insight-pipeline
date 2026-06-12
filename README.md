# Customer Insight Pipeline

A small orchestration layer that processes raw customer browser events through four stages — cleaning, feature engineering, AI insight generation, and a REST API — built as part of an assessment.

---

## Quick Start

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# Optional: set GROQ_API_KEY for real AI insights (runs in stub mode without it)
export GROQ_API_KEY=your_key_here

uvicorn main:app --reload
```

Then visit: `http://localhost:8000/docs`

---

## Endpoints

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/pipeline/run` | Full pipeline — cleaning report + all customer insights |
| `GET` | `/customers/{customer_id}/insight` | Single customer insight |

---

## Architecture

```
RAW_EVENTS (static list — simulates a Kafka topic)
       ↓
┌─────────────────────────────────┐
│  1. Cleaning  (cleaner.py)      │  validates, deduplicates, flags bad events
└─────────────────────────────────┘
       ↓
┌─────────────────────────────────┐
│  2. Features  (features.py)     │  per-customer behavioural profile
└─────────────────────────────────┘
       ↓
┌─────────────────────────────────┐
│  3. Insights  (insights.py)     │  Groq LLM call → Pydantic-validated output
└─────────────────────────────────┘
       ↓
┌─────────────────────────────────┐
│  4. FastAPI   (main.py)         │  REST endpoints
└─────────────────────────────────┘
```

Each layer is independent — clean separation so each piece is testable and explainable individually.

---

## Layer Detail

### Layer 1 — Cleaner
Processes 11 raw events containing deliberate edge cases:

| Event | Issue | Action |
|-------|-------|--------|
| `e3` | Duplicate `event_id` | Drop second occurrence, log issue |
| `e4` | `customer_id` is null | Exclude from pipeline, log issue |
| `e5` | Bad timestamp + `curl` user agent | Both flagged; excluded |
| `e10` | Prompt injection in feedback text | Flagged; text redacted, event kept |

**Design choice:** All issues are collected per-event before exclusion, so an event like `e5` can generate both a `malformed_timestamp` and a `suspicious_bot` issue rather than stopping at the first match.

### Layer 2 — Feature Engineering
Builds one `CustomerProfile` per customer from clean events:

| Feature | Signal |
|---------|--------|
| `total_events`, `session_count` | Overall activity level |
| `pages_visited` | Breadth of interest |
| `clicked_high_intent` | Button clicks on `start_trial`, `contact_sales`, etc. |
| `made_purchase`, `purchase_amount` | Conversion signal |
| `has_deep_scroll` | Scroll depth > 0.8 — content engagement |
| `session_duration_seconds` | Time spent per session |
| `suspicious_flags` | Forwarded from cleaner's injection issues |

### Layer 3 — AI Insights
Sends each customer profile to Groq (`llama-3.3-70b-versatile`) and Pydantic-validates the response. If `GROQ_API_KEY` is unset, a deterministic stub is returned so the full pipeline runs for demo purposes without any API call.

### Layer 4 — Guardrails
Three safeguards:
1. **Prompt injection detection** — keyword scan of all free-text fields before they reach the prompt
2. **Retry with backoff** — `tenacity` decorator: 3 attempts, exponential backoff (1–4 s)
3. **Stub mode** — hardcoded response when no API key is configured

---

## Design Decisions & Trade-offs

| What | Our Approach | Why                                                                                                                    | Trade-off | Production Replacement |
|------|-------------|------------------------------------------------------------------------------------------------------------------------|-----------|----------------------|
| **Event ingestion** | Static list in `data/events.py` | No infra setup needed in timed assessment                                                                              | Not real-time; restarts reset data | Kafka consumer or AWS Kinesis |
| **Storage** | In-memory (Python list) | Events fit in memory at demo scale                                                                                     | No persistence across restarts | PostgreSQL or DynamoDB |
| **LLM provider** | Groq (`llama-3.3-70b-versatile`) | Free tier, fast inference                                                                                              | Less mainstream in enterprise context | Anthropic Claude or OpenAI GPT-4o |
| **LLM output validation** | Pydantic schema on every response | Catches malformed JSON before it crashes the pipeline                                                                  | LLM must follow schema exactly or request returns 422 | Keep Pydantic; add fallback retry with stricter prompt |
| **Stub mode** | Hardcoded response when no API key set | Pipeline runs end-to-end without any API key                                                                           | Stub responses aren't real insights | Remove stub; require key in all envs |
| **Injection detection** | Keyword pattern matching | Fast, explainable, zero extra dependencies                                                                             | Won't catch sophisticated or obfuscated attacks | LLM-based classifier or a dedicated guardrails service |
| **Bad event handling** | Exclude rather than repair | Safer — no assumptions baked into broken data                                                                          | Loses some data | Dead-letter queue for manual review and reprocessing |
| **Retry logic** | tenacity: 3 attempts, exponential backoff | Simple decorator, no boilerplate                                                                                       | Retries all exceptions, not just transient ones | Tighten `retry_if_exception_type` to rate-limit errors only |
| **Prompt versioning** | `SYSTEM_PROMPT` is a module-level constant in `insights.py` | Prompt changes appear in `git diff`/`git log` — every output is traceable to the exact prompt version that produced it | No runtime version tag stored alongside LLM responses | Store git commit hash with each response in DB so you can query "all insights from prompt v2" |
| **Observability** | Python `logging` module at the LLM call boundary (`logger.warning`, `logger.error`) | Zero-dependency; captures stub-mode warnings and LLM errors per request                                                | No structured log format or trace IDs | Replace with `structlog` + OpenTelemetry traces for per-request visibility |
| **Evaluation hooks** | Pydantic validates every LLM response against the `CustomerInsight` schema | Schema violations are caught and returned as structured 422 errors before they reach the caller                        | Raw LLM responses not persisted for later review | Log raw response + `confidence` score per call to a DB table; compare against actual outcomes |
| **API framework** | FastAPI | Auto `/docs`, Pydantic-native, minimal boilerplate                                                                     | Async not used (sync handlers) | Keep FastAPI; switch handlers to `async def` under load |
| **Testing** | Single `test_pipeline.py`, 31 unit tests | Covers all layers in one place, easy for reviewer to follow                                                            | No integration or load tests | Split by layer; add contract tests for the LLM boundary |

---

## Libraries Used

| Library | Purpose | Why |
|---------|---------|-----|
| **FastAPI** | Web framework, routing | Minimal boilerplate, auto-generates `/docs`, explicitly preferred in the assessment |
| **Pydantic** | Data validation | Validates both incoming event structure and AI output — catches malformed LLM responses before they crash the pipeline |
| **uvicorn** | ASGI server | Required to run FastAPI |
| **Groq** | LLM API client | Free tier, fast inference, no additional cost |
| **tenacity** | Retry logic | Decorator-based retry with exponential backoff for the Groq API call |
| **pytest** | Testing | Standard Python testing framework |
| **httpx** | HTTP client | Required by FastAPI's test client |

**Deliberately skipped:** SQLite — the assessment listed it as an option, but events fit in memory at demo scale. Adding a database would be over-engineering for the scope.

---

## Running Tests

```bash
source .venv/bin/activate
pytest tests/ -v
```

31 tests across cleaning, feature engineering, guardrails, and schema validation.

---

## Production Roadmap

**How would you evaluate insight quality over time?**  
Store LLM outputs in a database alongside ground-truth outcomes (did the customer actually buy?). Compare predicted `engagement_level` and `recommended_follow_up` against observed behaviour. Use divergence as a signal to improve prompt quality.

**How would you monitor model reliability or drift?**  
Log the `confidence` score from every LLM response to a time-series table. Alert when the rolling average drops below a threshold (e.g. 0.7). Cross-reference low-confidence outputs against actual customer outcomes (purchased / churned) to detect when the model's signal is degrading before it affects business decisions.

**What's the one thing that would most improve this system?**  
A feedback loop — persisting actual customer outcomes and comparing them against AI predictions. Right now the LLM has no feedback signal. Logging confidence scores and alerting when the average drops below a threshold would surface model drift early.

**How would you productionize it?**  
Replace the static event list with a Kafka consumer, add PostgreSQL for event storage and insight history, wrap in Docker + docker-compose, add structured logging (structlog), and deploy behind an internal gateway with rate-limiting on the AI endpoint.

---

## A note on AI assistance

Claude Code (Anthropic) was used during development of this project. All code was reviewed, understood, and is fully explainable — happy to walk through any part of the implementation in detail during the interview.
