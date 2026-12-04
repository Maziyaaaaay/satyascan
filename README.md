# SatyaScan

**Forward it. We'll check it.** SatyaScan is an AI fact-checking assistant that lives on
WhatsApp. Anyone can forward a suspicious message, photo, video or voice note to the
SatyaScan number and, within seconds, get back a verdict, a confidence score, the sources
behind it, and a plain-language explanation in their own language.

> *Satya* (सत्य) means "truth" in Sanskrit and many Indian languages.

Under the hood is the **SatyaScan Verification Engine (SVE)**: a centralized, multi-agent
verification pipeline. WhatsApp is its first client; a browser-based simulator is the second.
Further clients (browser extension, Telegram, public API) are on the roadmap.

---

## What it does

| You send… | SatyaScan… |
|---|---|
| **A text claim** ("The CM of Kerala has resigned") | Extracts the checkable claim, searches existing fact-checks and the live web, weighs the evidence and returns a verdict |
| **A photo** (with or without a caption) | Runs reverse-image search + OCR, checks for AI-generated / deepfake imagery, reads any C2PA content-credentials manifest, and checks any caption or text in the image |
| **A video** | Pulls a representative frame (checked like a photo) and the audio track (transcribed and checked like a claim) with `ffmpeg`, and reports both separately |
| **A voice note** | Transcribes it, shows you "What we heard" so you can confirm it understood you, then checks the claim |
| **"Hi"** or something unclear | Replies with a friendly greeting or asks what you'd like checked; no fake verdict |

Every verification reply contains:

- **Verdict**: `TRUE`, `FALSE`, `MISLEADING`, `UNVERIFIABLE` or `SATIRE`
- **Confidence**: a 0–100% score with a low / medium / high label
- **Sources**: the fact-check articles and web pages the verdict rests on
- **Explanation**: a short, non-technical summary of *why*, plus image findings where relevant
- Native WhatsApp quick-reply buttons ("🔁 Check another", "❔ How it works")

**Languages:** English, Malayalam, Hindi and Tamil, auto-detected from the incoming
message. Replies come back in the same language.

**Privacy-first:** message content is not stored permanently by default (only a content hash).
Phone numbers are encrypted at rest. Consent is tracked per user. See `/privacy` and `/terms`.

## How it works

```
                         ┌───────────────────────── Intent Analyzer ─────────────────────────┐
WhatsApp / Simulator ──► │  chit-chat / unclear ──► friendly reply                           │
                         └──────────────┬──────────────────────────────┬─────────────────────┘
                                        │ text claim                   │ image / video frame
                                Claim Extraction              Image Verification
                                        │                (Vision reverse search + OCR,
                                  Search Agent            Sightengine AI-detection, C2PA)
                       (Google Fact Check + live web               │
                        search via Serper + stance)                │
                                        └──────────────┬───────────┘
                                               Evidence Ranking (Chroma)
                                                       │
                                                Reasoning Agent  ──► verdict
                                                       │
                                              Confidence Scoring  ──► deterministic score
                                                       │
                                              Explanation Agent  ──► reply in user's language
```

There are 8 agents in `app/agents/`. The text and image branches run concurrently and their
results are merged. Confidence scoring is a deterministic formula, not an LLM call. A live
web-search confirmation that matches the verdict sets a confidence floor, so recent real-world
events aren't drowned out by stale or tangential fact-checks. See
[PROJECT_STATUS.md](PROJECT_STATUS.md) for the design decisions and the bugs that shaped them.

### Tech stack

- **API:** Python 3.11, FastAPI, Uvicorn
- **Data:** SQLAlchemy 2 (async) on SQLite (Postgres-compatible schema), Alembic migrations, ChromaDB for evidence ranking
- **AI / search providers** (all swappable, all mockable):

  | Capability | Real provider | Env var(s) |
  |---|---|---|
  | LLM (all agents) | Google Gemini, with OpenAI as fallback | `GEMINI_API_KEY`, `OPENAI_API_KEY` |
  | Existing fact-checks | Google Fact Check Tools API | `GOOGLE_FACT_CHECK_API_KEY` |
  | Live web search | Serper.dev | `SERPER_API_KEY` |
  | Reverse image search + OCR | Google Cloud Vision | `GOOGLE_CLOUD_VISION_API_KEY` |
  | AI-generated image detection | Sightengine | `SIGHTENGINE_API_USER`, `SIGHTENGINE_API_SECRET` |
  | Content credentials | C2PA (`c2pa-python`) | none |
  | Translation fallback | Google Cloud Translation | `GOOGLE_TRANSLATE_API_KEY` |
  | Speech-to-text | Gemini audio, with OpenAI Whisper as fallback | `GEMINI_API_KEY` / `OPENAI_API_KEY` |
  | Messaging | Meta WhatsApp Cloud API | `WHATSAPP_*` |

- **Media:** `ffmpeg` for video frame and audio extraction
- **Hosting:** Docker Compose + Caddy (automatic HTTPS) on Oracle Cloud Always Free

### HTTP endpoints

| Route | Purpose |
|---|---|
| `GET /` | Public landing page with a wa.me link and QR code |
| `GET /simulator`, `POST /simulator/message` | Browser chat simulator, for testing without WhatsApp (rate-limited per IP) |
| `GET/POST /webhook/whatsapp` | Meta webhook (verify-token handshake + signed message delivery) |
| `POST /feedback` | User feedback on a verdict |
| `GET /privacy`, `GET /terms` | Legal pages |
| `GET /health` | Liveness check |

### Project layout

```
app/
  agents/        8-agent pipeline + prompts/
  providers/     one folder per capability: real adapter + deterministic mock
  routers/       HTTP endpoints (webhook, simulator, landing, legal, feedback, health)
  services/      verification orchestration, media/video, C2PA, report formatting, consent, rate limits
  models/        SQLAlchemy models (users, verifications, evidence, images, webhook events, API logs…)
  security/      field encryption, webhook signature verification
  vectorstore/   ChromaDB wrapper
  static/        landing page, simulator UI, legal pages
migrations/      Alembic migrations (run automatically on container start)
docker/          Dockerfile, dev and production Compose files
deploy/          free-cloud runbook, VM bootstrap, Caddyfile, backups
tests/           unit + integration tests (all mock-based, no accounts needed)
```

---

This is the MVP scope only: the WhatsApp-first flow, the full backend and database, and a
local browser-based chat simulator for testing without a live WhatsApp number. Architecture
decisions are described above, in [PROJECT_STATUS.md](PROJECT_STATUS.md), and in code
docstrings/comments where non-obvious.

## Quickstart (local, no external accounts needed)

Make sure you're inside this project directory first (`cd` to wherever you cloned/downloaded
`satyascan`, the folder containing this README and `pyproject.toml`), then:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -e ".[dev]"
cp .env.example .env
alembic upgrade head
uvicorn app.main:app --reload
```

Then open http://localhost:8000/simulator in a browser and send a message.

**If you see `ERROR: File "setup.py" or "setup.cfg" not found... cannot be installed in
editable mode`:** your pip is older than 21.3, which can't install a pyproject.toml-only
package in editable mode (`-e`). `python3 -m venv` on many systems, including stock macOS
Python, bundles an old pip by default. The `pip install --upgrade pip` line above fixes this.
If you already have a venv without it, activate it and run that line, then retry the `-e`
install. If the error instead names a path that isn't this project's folder (e.g. your home
directory), the command ran from the wrong directory: `cd` into the project first.

**Python version:** 3.9+ runs the app and tests, but the optional C2PA library needs **3.10+**.
Use Python 3.11 (as the Docker image does) to match production: `pip install -e ".[real,dev]"`.

Everything runs on deterministic mock providers by default, so no API keys are required. Add
real keys to `.env` later (see `.env.example` and [NEXT_STEPS.md](NEXT_STEPS.md)) to switch
individual services (Gemini, OpenAI, Google Fact Check, Google Cloud Vision, Google
Translate, Serper, Sightengine, WhatsApp) from mock to live, with no code changes. Every
external call is logged to the `api_logs` table with an `is_mock` flag, so you can confirm
which providers are live.

## Tests

```bash
pytest
```

All tests use mock providers and a temporary SQLite database, so no network or accounts are
needed. CI runs them on every push and pull request (`.github/workflows/ci.yml`).

## Production deployment

Runs free on Oracle Cloud Always Free with Docker Compose + Caddy (automatic HTTPS). See
[deploy/README.md](deploy/README.md) for the full runbook: VM setup, one-command bootstrap,
WhatsApp webhook switch-over, GitHub Actions auto-deploy on every push to `main`, and
backups.

## Docker

```bash
docker compose -f docker/docker-compose.yml up --build
```

Runs migrations automatically on container start, then serves on http://localhost:8000
(simulator at `/simulator`). Data persists in the `satyascan_data` named volume. To use real
provider keys, uncomment and fill in the relevant `environment:` entries in
`docker/docker-compose.yml` (see `.env.example` for the full list). To move off SQLite onto
Postgres + pgvector later, uncomment the `db` service in the same file and point
`DATABASE_URL` at it. The schema is already Postgres-compatible.

## Scope

Built: WhatsApp webhook (Meta Cloud API) + local simulator, 8-agent verification pipeline,
full database, privacy-first storage (no permanent message content by default), image /
video / voice-note verification (AI-detection, C2PA, reverse search, speech-to-text),
English / Malayalam / Hindi / Tamil, public landing and legal pages, free-cloud deployment.

Not built (roadmap only): browser extension, Telegram/Instagram/Facebook clients, mobile
apps, enterprise SDK, public API beyond the WhatsApp webhook, billing/business model.
