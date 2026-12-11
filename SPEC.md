# Study Coach Bot — Build Spec

> This is a complete, standalone spec for an AI coding assistant to build
> this project from scratch. It does not assume any existing code —
> only the external accounts/resources listed below already exist.

## Overview
A private, personal Telegram chatbot that acts as a study/life coach. It has
persistent memory of past conversations and proactively messages the user on
a timer, in addition to responding to messages normally.

## External resources already set up (do not recreate — connect to these)

- **Telegram bot**: already created via BotFather. A bot token and the
  user's personal chat ID already exist and will be supplied as env vars.
- **Supabase project**: already created (free tier), with a `messages`
  table already built:
  - `id` — int8, primary key, identity/auto-increment
  - `created_at` — timestamptz, default `now()`
  - `role` — text (`'user'` or `'assistant'`)
  - `content` — text
  - `chat_id` — int8
  - Row Level Security is enabled with no policies (locked to `anon`;
    backend will use the `service_role` key, which bypasses RLS).
- **Gemini API key**: will be supplied as an env var. LLM provider is
  Gemini (Google), free tier — not Claude API, not Groq.

## Core requirements

1. **Interface**: Telegram, using long-polling (not webhooks).
2. **Memory**: Every message (user and bot) is saved to the `messages`
   table, and recent history is pulled back as context for generating
   replies — not just stored for the record.
3. **Proactive messaging**: Every 60–90 minutes (configurable via env var,
   default 75), the bot sends an unprompted message nudging the user to
   study / stay on track — independent of any incoming user message.
4. **Persona**: The bot should feel like a woman with a distinct
   personality:
   - Default tone: cheerful, warm, genuinely encouraging.
   - When the user is procrastinating, making excuses, or clearly avoiding
     work: shift to direct and a bit harsh — call it out plainly and push
     them to act. Never cruel or insulting, just no-nonsense.
   - Not sycophantic — if the user is factually wrong about something,
     correct them directly rather than agreeing to be agreeable.
   - Messages should be short (2–4 sentences) by default, longer only when
     the user's question genuinely needs more detail.
   - Should reference specific things from conversation history when
     relevant, not speak generically.
   - Not a therapist / no medical or mental health advice — if something
     serious comes up, gently suggest a real person/professional instead.

## Hosting & deployment

- **Host**: Render (free tier web service).
  - Render's free tier sleeps after ~15 minutes of inactivity, so the app
    needs a lightweight HTTP health endpoint (e.g. `/health` returning
    `200 OK`) for an external pinger to hit — Telegram long-polling alone
    doesn't expose an HTTP server.
  - **UptimeRobot** (free tier, 5-minute interval) will ping that health
    endpoint continuously to prevent the service from sleeping, so the
    scheduled nudges fire reliably even with no user activity.
  - This means the deployed app needs to run **both** the Telegram
    polling loop and a minimal web server (e.g. Flask/FastAPI) concurrently
    in one process/service — this is a hard requirement, not optional.
- **Scheduler**: an interval-based job (e.g. APScheduler) triggers the
  proactive nudge on the configured interval, independent of the
  request/response cycle.

## Deliverables expected

A complete, runnable project including:
- Main application code (Telegram handlers, scheduler, health endpoint, all
  running together in one deployable service)
- Database access layer (save + retrieve message history from Supabase)
- LLM call logic (Gemini), with the persona instructions above encoded as
  a system prompt
- `requirements.txt` (or equivalent dependency file)
- `.env.example` listing all required environment variables (see below),
  with blank values and short comments on where to get each one
- A short README covering: local setup, how to run it, and how to deploy
  it to Render (including setting env vars there and pointing UptimeRobot
  at the health endpoint)

## Environment variables needed

- `TELEGRAM_BOT_TOKEN` — from BotFather
- `TELEGRAM_CHAT_ID` — the user's personal Telegram chat ID
- `SUPABASE_URL` — Supabase project URL
- `SUPABASE_SERVICE_ROLE_KEY` — Supabase service_role key (backend-only,
  bypasses RLS)
- `GEMINI_API_KEY` — Google AI Studio key
- `NUDGE_INTERVAL_MINUTES` — default 75 (must stay within the 60–90 range)
- `MEMORY_WINDOW` — number of recent messages to pull as LLM context
  (default ~20)

## Out of scope / not yet decided

- Multi-user support (currently single-user; schema allows for it later
  via `chat_id` but no auth/user-management is planned now).
- Any interface beyond Telegram.
- Paid LLM or paid hosting tiers.

## Notes for whoever implements this

- Provider SDKs (Gemini's `google-genai` in particular) and free-tier
  limits/policies (Render, Supabase, Gemini) change over time — verify
  current method names, model names, and rate limits against each
  provider's live docs rather than assuming any cached knowledge is
  current.
- The Render + UptimeRobot keep-alive approach is a known workaround, not
  an officially supported pattern — treat occasional cold-start delays as
  possible, not a guaranteed zero-downtime setup.
