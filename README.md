ADK Spanish Hotel Reservation Voice Assistant
============================================

**Author:** Andres Lage  
**Copyright:** © 2026 Andrés Lage (GNU GPL v3.0 — see [LICENSE](LICENSE)).

Spanish **voice and text** hotel booking assistant (**Gemini + Flask + Redis**)
published as a reference implementation for applying the
[**OWASP Top 10 for Agentic Applications**](https://genai.owasp.org) (December 2025)
layer by layer on a real system—not as a bolt-on security module at the end, but as
architectural choices from the first line of code (identity, context, tools, execution,
observability).

Behind a simple confirmation screen sits multiple mechanisms so the agent does not take
wrong decisions, run out-of-context actions, or follow malicious instructions in user text.

This project provides a **Spanish-speaking hotel reservation assistant** that can run
as a voice-first kiosk, a CLI/chatbot, and a small Flask-based webhook service.
It is powered by **Google Gemini 3.5 Flash** (default: `gemini-3.5-flash`; set
`GEMINI_MODEL=gemini-2.5-flash-lite` in `.env` for a lower-cost alternative)
and is designed for lightweight production deployments.

Features
--------
- Voice and text interaction loops with smooth runtime switching.
- Gemini-powered NLU with conversation memory, **structured intent + entity extraction**
  (JSON schema by default; optional **function-calling** routing via `USE_INTENT_FUNCTION_CALLING=true`),
  and keyword fallback when routing is disabled or fails.
- **Session storage**: in-memory for a single process, or **Redis** (`REDIS_URL`) for Waitress
  multi-worker / horizontal scaling (TTL aligned with `SESSION_TIMEOUT_MINUTES`).
- Flask **application factory** (`create_app`) with dependencies on **`flask.g`** per request
  (no module-level agent references inside route handlers).
- Webhook endpoints (`/webhook/trigger`, `/webhook/booking_event`, `/health`) and pluggable
  booking callbacks; **`on_booking_request` runs only when required fields are complete and the
  user explicitly confirms** (avoids simulated “ghost” reservations on vague intent).
- **Web demo UI** at `/demo/` — chat layout optimized for **screen recording** (large type,
  high contrast, **light/dark** follows OS preference). Renders assistant replies as **Markdown**
  (via `marked` + `DOMPurify` in the browser), **textarea** with auto-resize, **typing indicator**,
  optional **mic** (records locally, transcribes via **`/webhook/transcribe`** + Gemini — no Chrome cloud STT).
  Open while the webhook server is running,
  set `WEBHOOK_API_KEY` if needed. **Rate limiting** on `/webhook/trigger`
  (`WEBHOOK_RATE_LIMIT_PER_MINUTE`, default 60/min per IP).

Quick start
-----------
1. **Create and activate a virtual environment** (recommended).
2. **Install dependencies** (runtime only, or dev + tests + PDF generation):

```bash
pip install -r requirements.txt
# webhook-only: stop here. For voice kiosk + Redis sessions:
pip install -r requirements-voice.txt
# tests and PDF doc generator:
pip install -r requirements-dev.txt
```

3. **Set your Google Gemini API key** (never commit the real value):
- Option A – environment variable (recommended):

- Linux/macOS:

```bash
export GOOGLE_API_KEY="YOUR_KEY_HERE"
```

- Windows PowerShell:

```powershell
$env:GOOGLE_API_KEY="YOUR_KEY_HERE"
```

- Option B – `.env` file (for local dev only, **do not commit**):

Create a copy of `.env.example` named `.env` and fill in the values. The
`.gitignore` file is configured so `.env` stays out of version control.

4. **Run the assistant in text (CLI) mode** (from the project root):

```bash
python -m adk_spanish_hotel_voice_assistant --mode text
```

(`--mode chat` is an alias; `--mode code` is deprecated but still accepted.)

5. **Run the webhook server**:

```bash
python -m adk_spanish_hotel_voice_assistant --serve-webhook
```

6. **Open the demo UI** (with `GOOGLE_API_KEY` set so the agent loads):

Visit **`http://127.0.0.1:8080/demo/`** (or your `HOST`/`PORT`). Use a maximized window for clean **video demos** (OBS, Game Bar, or OS capture).

The `/webhook/trigger` response includes a `session_id` that always matches the
conversation store; send it back on the next request to continue the same session.

Security (OWASP Agentic Top 10, 2026 alignment)
------------------------------------------------
This assistant maps [**OWASP Top 10 for Agentic Applications (2026)**](https://genai.owasp.org)
(GenAI Security Project; published December 2025) directly to architecture and code.
Half of the controls are small, explicit checks; the other half are structural (routing,
session store, tool surface, verified data sources).

| Category | Control in this repo | Where |
|----------|----------------------|--------|
| **ASI01 / ASI06** Goal hijack & context poisoning | Hardened Spanish system prompt; history capped at 20 turns; `session_id` must be **UUID v4** | `config.py` (`SYSTEM_PROMPT_ES`), `sessions.py`, `security.py`, `web.py` |
| **ASI02** Tool misuse | Structured routing with **enumerated intents**; booking callbacks only run on typed fields + explicit user confirmation—never user-supplied code or instructions | `routing.py`, `booking.py` (`should_invoke_booking_handler`) |
| **ASI03** Identity & privilege | `WEBHOOK_API_KEY` / `SESSION_API_KEY`; secrets compared via **SHA-256 digests** and **`hmac.compare_digest`** (never `==` on raw secrets—timing-safe) | `security.py` (`webhook_secret_matches`), `web.py` |
| **ASI05** Unexpected code execution | No `eval`/`exec` on user input; webhook JSON fields type-checked; **`MAX_REQUEST_BYTES`** hard limit on body size | `web.py`, `config.py` |
| **LLM09** Misinformation | **Amadeus GDS** for real availability and prices; model receives verified JSON in context and must not invent tariffs when Amadeus data is present | `amadeus_client.py`, `hotel_tools.py`, `hotel_search.py`, `SYSTEM_PROMPT_ES` |
| **ASI07 / ASI08 / ASI09** (ops) | **HTTPS** in production; generic **5xx** responses; HTTP **timeouts** on external APIs; traces in logs only | `web.py`, `booking.py`, `amadeus_client.py` |

Highlights:

- **ASI01 / ASI06:** Non-negotiable role limits in `SYSTEM_PROMPT_ES`; `MAX_TEXT_CHARS` on user text;
  correlation IDs are server-issued UUID v4 only.
- **ASI02:** `INTENT_ENUM` and JSON schema / function `emit_turn_routing`; `on_booking_request` is gated
  until required reservation fields exist and the user confirms in natural language.
- **ASI03:** Set **`WEBHOOK_API_KEY`** on any public deployment; without it, POST webhooks accept anonymous traffic by design.
- **ASI05:** Flask `MAX_CONTENT_LENGTH` = `MAX_REQUEST_BYTES` (default 256 KiB).
- **LLM09:** With `AMADEUS_CLIENT_ID` / `AMADEUS_CLIENT_SECRET`, tool `buscar_disponibilidad_hotel` returns live offers; the agent quotes those figures instead of inferring prices.

Generated PDF documentation includes a **dedicated OWASP mapping section** (CC BY-SA 4.0
attribution). Run `python scripts/generate_assistant_doc.py` to refresh `docs/hotel_voice_assistant_overview.pdf`.
Interactive diagrams: [`docs/architecture.html`](docs/architecture.html) (also `/docs/architecture` when the webhook server runs).

Context window and scaling
--------------------------
- **Chat history:** `CHAT_HISTORY_MAX_TURNS` / `CHAT_HISTORY_MAX_CHARS` cap what Gemini receives each turn (sliding window). The session store may retain up to 20 turns for audit/UI.
- **Multi-worker:** Set **`REDIS_URL`** when running Gunicorn, Waitress with multiple processes, or Kubernetes replicas; otherwise each worker has its own in-memory `session_id` map.

Data privacy and deployment notes
---------------------------------
- **Voice transcription (`/webhook/transcribe`):** Audio is uploaded to the **Google Gemini Files API** for transcription. Guest utterances may include **PII** (names, travel dates, payment details spoken aloud). Disable with `ENABLE_VOICE_TRANSCRIPTION=false` when data sovereignty or vendor restrictions apply; logs record byte length and model id only, not transcript text at INFO level.
- **Simulated bookings:** Off by default (`BOOKING_ALLOW_SIMULATION=false`). Production-like environments (`APP_ENV`, `ENV`, `FLASK_ENV=production`, Kubernetes) **never** allow simulation even if the flag is set.
- **Rate limiting:** `WEBHOOK_RATE_LIMIT_PER_MINUTE` is **per process**. Multiple replicas multiply the effective quota; the server logs a warning when typical Kubernetes env vars are present. The in-process limiter runs periodic GC (`gc_interval_sec`, default 60s) so idle client IPs do not retain memory after traffic spikes.
- **Redis sessions:** `REDIS_SESSION_LOCK_TIMEOUT` (default 30s) controls the lock lease; expired locks are released without raising `LockError` to the caller.
- **Transcription:** uploaded Gemini Files are deleted with exponential backoff retries so audio is not left on Google's storage after failures.
- **City → IATA mapping:** `hotel_search._CITY_TO_IATA` covers common demo cities only. Unknown cities return `ciudad_no_reconocida`; extend the map or integrate Amadeus location search for broader coverage.

Guardrails and safety
---------------------
- The `/webhook/trigger` and `/webhook/booking_event` endpoints validate that:
  - The request body is valid JSON.
  - The payload is a JSON object (not an array or other type).
  - Key fields (such as `text` and `session_id`) have the expected types.
- When something goes wrong server-side, the API returns a **generic 500‑level error
  message** instead of exposing internal stack traces.
- `GOOGLE_API_KEY` is required; the entry point prints OS‑specific examples for
  setting it correctly.

Testing
-------
Run the test suite with:

```bash
pip install -r requirements-dev.txt
pytest
```

The tests cover:
- `GeminiAgent` context handling and intent callbacks.
- Session expiration via `SessionManager.cleanup_expired_sessions`.
- Flask `create_app` wiring and `/health` + `/webhook/trigger` with a stub agent.

Real hotel prices (Amadeus GDS) — LLM09
---------------------------------------
Without Amadeus credentials the assistant may **simulate** bookings (`booking.py`).
For **live availability and prices** (mitigates hallucinated rates — **OWASP LLM09**):

1. Create a free app at [Amadeus for Developers](https://developers.amadeus.com/).
2. Copy **API Key** and **API Secret** into `.env` as `AMADEUS_CLIENT_ID` and `AMADEUS_CLIENT_SECRET`.
3. Keep `AMADEUS_API_HOST=https://test.api.amadeus.com` for sandbox data (limited hotels).
4. Restart the webhook server. `/health` should show `"amadeus_hotel_search": true`.

The Gemini agent exposes the tool **`buscar_disponibilidad_hotel(ciudad, check_in, check_out)`**
(calls `GET /v3/shopping/hotel-offers`). When the user asks for rates, the model fetches real JSON
and must quote those prices—not invented amounts.

Extending the assistant
------------------------
- Implement your own booking integration by overriding
  `callbacks.on_booking_request` with a function that calls your hotel API.
- Use `callbacks.on_intent` for analytics, logging, or routing to human agents.
- Use the `/session/<session_id>` endpoint to inspect conversation metadata for
  audits or debugging (set `SESSION_API_KEY` in production and send `X-API-Key`).
- Set `WEBHOOK_API_KEY` so only your frontends or integration layer can call webhook POST routes.
  The built-in rate limiter is **per process** (Waitress threads share one limiter; multiple replicas multiply the effective quota unless you add a shared store).
- Behind nginx/ingress set `TRUSTED_PROXY_HOPS=1` so **ProxyFix** rewrites `request.remote_addr` for rate limiting (`/health` reports `proxy_fix_active: true`).

Repository layout
-----------------
- `adk_spanish_hotel_voice_assistant/` — Python package (agent, Flask factory, sessions, routing).
- `tests/` — `pytest` suite (no live Gemini calls required).
- `scripts/generate_assistant_doc.py` — regenerates `docs/hotel_voice_assistant_overview.pdf`.
- `docs/architecture.html` — **diagramas Mermaid** (componentes, webhook, routing). Con el servidor webhook: **`http://127.0.0.1:8080/docs/architecture`**; también se puede abrir el HTML localmente en el navegador.
- `.env.example` — copy to `.env` for local secrets (never commit `.env`).

Publishing to GitHub
--------------------
1. Create an empty repository on GitHub (no README/license if you already have them here).
2. From this folder:

```bash
git init
git add .
git commit -m "Initial commit: Spanish hotel voice assistant"
git branch -M main
git remote add origin https://github.com/YOUR_USER/YOUR_REPO.git
git push -u origin main
```

Use a repository path **without spaces** on disk if you can (e.g. `booking-voice`); spaces work but are awkward in shells.

License
-------
Copyright © 2026 **Andrés Lage** ([tshapedconsultant](https://github.com/tshapedconsultant)). This project is licensed under the [GNU General Public License v3.0 (GPL-3.0)](LICENSE); derivative works must be distributed under the same license with source available. Documentation in `docs/` may cite third-party standards (e.g. OWASP) under their respective licenses; see the PDF attribution section where applicable.

