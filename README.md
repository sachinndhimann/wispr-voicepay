# VoicePay

Say your everyday payments in Hindi, English, Punjabi or Hinglish, keep them in one inbox, and pay them from your own UPI app when you're ready. VoicePay never asks for a UPI PIN or OTP and never pays on its own.

**Status:** milestones 1 to 5 of the build plan: seeded inbox with create, edit, reschedule, cancel and restore; multi-payment parsing in four languages; voice capture with a speech-to-text fallback; and a mock UPI handoff with review, pending and labelled simulated results.

## Run it

```bash
docker compose up --build
```

Open **http://localhost:3000**. No `.env` and no API keys are needed: the app starts in a clearly labelled **demo mode** where payments are simulated.

- Frontend (Next.js): http://localhost:3000
- Backend API (FastAPI): http://localhost:8000, interactive docs at http://localhost:8000/docs
- Data lives in the `voicepay-data` Docker volume. `docker compose down -v` resets it to the demo seed.

### Without Docker

```bash
# backend (Python 3.12)
cd backend
pip install -r requirements-dev.txt
uvicorn app.main:app --reload --port 8000

# frontend (Node 22), in another terminal
cd frontend
npm install
npm run dev          # http://localhost:3000, proxies /api to http://localhost:8000
```

### Tests

```bash
cd backend && pytest
cd frontend && npm run typecheck
```

## Optional integrations

Copy `.env.example` to `.env` and fill in what you have. Anything left empty falls back to a mock, and the banner at the top of the app says which.

| Variable | Used for | Without it |
| --- | --- | --- |
| `SARVAM_API_KEY` | Speech to text (Sarvam, model from `SARVAM_STT_MODEL`, default `saarika:v2.5`) | Mic still records, but labelled demo transcripts stand in; typing always works |
| `LLM_API_KEY` | Extracting payments from what you say | Rule-based parser |
| `PAYMENT_ADAPTER` | UPI handoff | `mock`: payments are simulated |
| `SEED_DEMO_DATA` | Demo contacts and tasks on first start | `true` |

Keys are read only by the backend. The browser talks to the Next.js server on port 3000, which forwards `/api/*` to the backend, so no key or backend address reaches client code.

## How it works

```
frontend/                Next.js + TypeScript, mobile-first
  src/app/page.tsx       payment inbox (tabs, summary, cards)
  src/app/api/[...path]  server-side proxy to the backend
  src/components/        TaskCard, TaskSheet, CancelDialog, ModeBanner, ParseSheet, MicButton, PaySheet
  src/lib/voice.ts       mic capture, level meter, end-of-speech detection
backend/app/
  main.py                FastAPI app, startup (schema, seed, mode log)
  routes/                /api/health, /api/tasks, /api/contacts, /api/parse, /api/voice
  services/tasks.py      status rules, edit locks, inbox buckets, summary
  services/payments.py   review, UPI handoff, pending, mock adapter verification
  services/speech.py     Sarvam speech to text, demo fallback
  repositories/          SQLite persistence, swappable
  seed.py                demo contacts and tasks
backend/tests/           API tests
```

### Payment states

`DRAFT → NEEDS_RECIPIENT / NEEDS_DETAILS → READY_TO_PAY → REVIEW → HANDOFF → PENDING → VERIFIED_PAID`, with `FAILED` and `CANCELLED` on the side.

- A task is only `READY_TO_PAY` with a recipient, a UPI ID and an amount. Missing details are saved, not rejected.
- Editing a reviewed or failed task sends it back through the checks.
- Tasks handed to a UPI app (`HANDOFF`, `PENDING`) or closed (`CANCELLED`, `VERIFIED_PAID`) can't be edited. Cancelled tasks can be restored.
- Only the payment adapter's answer can mark a task `VERIFIED_PAID`; coming back from a UPI app only makes it `PENDING`. The mock adapter's results are labelled "simulated" on the card and in the task history. Seeded "paid" items are labelled as demo history.
- Every change is recorded in `task_events`, visible at `GET /api/tasks/{id}`.

Amounts are stored as integer paise and capped at ₹1,00,000 per task.

## API

| Method | Path | |
| --- | --- | --- |
| GET | `/api/health` | mode and which integrations are live |
| GET | `/api/tasks?bucket=pending\|upcoming\|paid\|failed\|cancelled` | inbox tab |
| GET | `/api/tasks/summary` | totals for the summary bar |
| POST | `/api/tasks` | create one |
| POST | `/api/tasks/bulk` | create several at once (all or nothing) |
| GET | `/api/tasks/{id}` | task with history |
| PATCH | `/api/tasks/{id}` | edit or reschedule; only sent fields change |
| POST | `/api/tasks/{id}/cancel` | cancel, optional `reason` |
| POST | `/api/tasks/{id}/restore` | undo a cancel |
| GET | `/api/contacts` | saved contacts with aliases |
| POST | `/api/tasks/{id}/review` | user saw recipient and amount (`READY_TO_PAY → REVIEW`) |
| POST | `/api/tasks/{id}/handoff` | returns the `upi://pay` link (`REVIEW → HANDOFF`) |
| POST | `/api/tasks/{id}/returned` | back from the UPI app (`HANDOFF → PENDING`, never paid) |
| POST | `/api/tasks/{id}/simulate` | mock adapter only: `{"outcome": "success" \| "failure"}` |
| POST | `/api/voice/transcribe` | raw audio body (e.g. `audio/webm`), returns the transcript |

## Limitations (so far)

- Without `SARVAM_API_KEY` the transcript does not come from your audio: the demo fallback returns the scripted demo lines in order and the app shows a "Demo transcript" label. The Sarvam path is written to Sarvam's documented API but has not been run against a live key yet.
- Spoken replies (text to speech) are not built yet; replies are shown as text.
- Only the mock payment adapter exists, so every payment is simulated and no money moves.
- Single user, no sign-in.

## Multi-payment text parsing

`POST /api/parse` turns one sentence in English, Hindi (Devanagari or romanised), Hinglish or Punjabi (Gurmukhi or romanised) into several draft payments. It is rule based (`backend/app/services/parser/`), needs no API keys, and returns drafts plus a short reply in the user's language.

- Reads amounts as digits or words: `350`, `₹1,250/-`, `2.5k`, `do sau pachas`, `dedh hazaar`, `saade teen sau`, `ਪੰਜ ਸੌ`, `two thousand five hundred`.
- Reads due dates (`aaj`, `kal`, `parso`, `5 tarikh`, `somvar`, `agle hafte`, `mahine ke end`) and never mistakes dates, times or counts for amounts.
- Matches recipients to contacts. Exact names or aliases resolve. Duplicate names (two Rahuls) and fuzzy matches are only offered as choices and never picked silently.
- Applies spoken corrections to the drafts on screen ("make the salon payment 900, not 800", "salon wala 800 nahi 900", "doodh wala hata do") and leaves every other draft unchanged.
- Keeps drafts through unclear audio, empty input or network errors, and asks a targeted question for the part it missed.

In the app, tap **Say payments**, type or paste a sentence (or pick an example), review and edit the cards, then **Save**. `POST /api/parse/select` links a chosen contact and `POST /api/parse/refresh` re-checks a card after a manual edit.

Limitation: Devanagari or Gurmukhi names are not transliterated, so `राहुल` will not match a contact saved as `Rahul` unless that spelling is added as an alias.

## Voice and paying

- **Speak:** tap **Say payments**, then the big mic. It shows a live level meter, stops by itself when you pause (or when you tap it again), and sends the audio to `POST /api/voice/transcribe`. The transcript appears in the text box and is parsed straight away. In review, the small mic next to "Add more, answer, or correct" takes follow-ups and corrections. Mic denied, silence and network errors keep your drafts and suggest typing.
- **Pay by voice:** saying "Sabzi wale ko pay kar do" (or "Let's pay the vegetable vendor") opens the saved payment for that contact.
- **Pay:** **Pay ₹…** on a ready card opens a review (recipient, UPI ID, amount, "VoicePay never asks for your UPI PIN"). **Confirm and open UPI app** hands it off. With the mock adapter a clearly labelled simulated UPI app appears; its result is checked before the card moves to Paid, marked "simulated".

### Demo script

`POST /api/voice/demo/reset`, then: "Aaj sabzi wale ko 350, salon ko 800 aur doodh wale ko 120 rupaye dene hain" → "Rahul ko 500 bhi bhejne hain" (pick Rahul Verma) → "salon wala 800 nahi 900" → Save → Say payments → "Sabzi wale ko pay kar do" → Confirm → Simulate successful payment.

## Deploy on Vercel

`vercel.json` deploys the repo as one Vercel project with two services:

- **frontend** (`frontend/`, Next.js) is public and serves every path, including `/api/*`.
- **backend** (`backend/`, FastAPI, entrypoint `backend/index.py`) is internal. The frontend reaches it through a service binding that injects `BACKEND_URL`, so don't set `BACKEND_URL` yourself on Vercel.

Optional env vars for the backend: `SARVAM_API_KEY`, `LLM_API_KEY`, `SEED_DEMO_DATA`.

The SQLite database lives in `/tmp` on Vercel. It is reseeded with demo data on each cold start, and tasks you add can vanish when an instance is recycled. That is fine for a demo; use a hosted database for anything persistent.

Run both services locally the Vercel way with `vercel dev`.
