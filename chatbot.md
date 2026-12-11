# 🎓 Study Coach Bot — Master Technical Documentation & Architecture Reference

> **Document Purpose**: This file (`chatbot.md`) serves as the complete, definitive technical reference, system design specification, and codebase breakdown for the **Study Coach Bot**. Any AI agent, software engineer, or system administrator reading this document will gain an exhaustive, unambiguous understanding of the system's architecture, data flows, components, files, configuration, and runtime behaviors.

---

## 📑 Table of Contents

1. [System Overview & Mission](#1-system-overview--mission)
2. [High-Level System Architecture](#2-high-level-system-architecture)
3. [Complete Codebase File Tree & Role Map](#3-complete-codebase-file-tree--role-map)
4. [Deep Dive: File-by-File Analysis](#4-deep-dive-file-by-file-analysis)
   - [4.1 `src/main.py` — Application Orchestrator & Entry Point](#41-srcmainpy--application-orchestrator--entry-point)
   - [4.2 `src/config.py` — Central Configuration & Time Engine](#42-srcconfigpy--central-configuration--time-engine)
   - [4.3 `src/bot.py` — Telegram User Interface & Interaction Layer](#43-srcbotpy--telegram-user-interface--interaction-layer)
   - [4.4 `src/gemini.py` — AI Intelligence & Prompt Management](#44-srcgeminipy--ai-intelligence--prompt-management)
   - [4.5 `src/scheduler.py` — Proactive Engine & Alarm Manager](#45-srcschedulerpy--proactive-engine--alarm-manager)
   - [4.6 `src/database.py` — Supabase Persistence Layer](#46-srcdatabasepy--supabase-persistence-layer)
   - [4.7 `src/web.py` — Keep-Alive HTTP Server](#47-srcwebpy--keep-alive-http-server)
   - [4.8 `tests/smoke_test.py` & `tests/test_components.py` — Test Suite](#48-test-suite-smoke_testpy--test_componentspy)
   - [4.9 Root Project Files (`SPEC.md`, `README.md`, `requirements.txt`, `.env.example`)](#49-root-project-files)
5. [Data Flow & Sequence Diagrams](#5-data-flow--sequence-diagrams)
   - [5.1 Application Startup & Reconnection Sequence](#51-application-startup--reconnection-sequence)
   - [5.2 Inbound Message Processing & Reminder Extraction](#52-inbound-message-processing--reminder-extraction)
   - [5.3 Proactive Nudge Execution Sequence](#53-proactive-nudge-execution-sequence)
   - [5.4 Scheduled Reminder Delivery Sequence](#54-scheduled-reminder-delivery-sequence)
   - [5.5 Keep-Alive Health Ping Cycle](#55-keep-alive-health-ping-cycle)
6. [Database Schema & Entity Relationship](#6-database-schema--entity-relationship)
7. [AI Persona & Prompt Engineering Details](#7-ai-persona--prompt-engineering-details)
8. [Configuration & Environment Reference](#8-configuration--environment-reference)
9. [Security, Access Control & Safety Rules](#9-security-access-control--safety-rules)
10. [Deployment & Infrastructure Runbook](#10-deployment--infrastructure-runbook)
11. [Troubleshooting & Diagnostics Guide](#11-troubleshooting--diagnostics-guide)

---

## 1. System Overview & Mission

**Study Coach Bot** is an autonomous, personal AI study companion and accountability partner. Operating over Telegram, it bridges the gap between passive chatbots and proactive human coaching.

### Core Capabilities:
- **Bi-Directional Interaction**: Handles both reactive user conversations and unprompted, proactive study nudges every 60–90 minutes.
- **Fast, Instant Response Delivery**: Sends replies immediately upon generation without artificial sleeping delays or split bubble latency.
- **Zero-Promise Persona**: Respects that the user does not make promises—refocuses accountability purely on self-chosen goals, priorities, and daily hit lists.
- **Scheduled Morning Kickoff & Nightly Wrap-up**: Automatic morning kickoff (default: `08:30`) to establish daily priorities and nightly reflection (default: `22:30`) to celebrate progress and wind down.
- **Smart Memory & Context Awareness**: Persists conversation history in Supabase (`messages` table) and feeds recent context window ($N=20$) into Google Gemini for grounded responses.
- **Dynamic Persona with Accountability Shift**: Functions as a warm, cheerful female friend by default, but seamlessly switches to firm, high-energy "tough love" when procrastination, excuses, or distraction are detected.
- **Natural Language Reminder Scheduling**: Detects time-based commitments in natural language (e.g., *"Remind me to do Database Systems revision in 45 minutes"*), parses them via structured JSON generation, saves them to Supabase, and schedules precise APScheduler alarms.
- **Sleep & Rest Protection (Quiet Hours)**: Respects user timezones (e.g., `Asia/Kolkata`) and suppresses proactive nudges during configured quiet hours (e.g., `23:00` to `07:30`), including overnight rollover.
- **Inactivity Reset**: Avoids nagging by checking user activity before nudging; if the user recently interacted, the nudge window resets.
- **24/7 Free Hosting Resilience**: Concurrent `aiohttp` web server serves `GET /health` to prevent Render's free tier from sleeping via external pings from UptimeRobot.

---

## 2. High-Level System Architecture

The application runs as a **single Python process** leveraging the `asyncio` event loop to orchestrate three concurrent sub-systems:
1. **HTTP Keep-Alive Server** (`aiohttp`) on port `PORT` (default: 8080).
2. **Telegram Polling Engine** (`python-telegram-bot` Async API).
3. **Background Job Scheduler** (`apscheduler.schedulers.asyncio.AsyncIOScheduler`).

```mermaid
flowchart TB
    subgraph External_Services["External Services & Clients"]
        TG["Telegram Cloud API"]
        UR["UptimeRobot (Pings /health every 5m)"]
        GEMINI["Google Gemini API (gemini-3.5-flash-lite / flash)"]
        SUPA["Supabase PostgreSQL (via PostgREST)"]
    end

    subgraph App_Process["Study Coach Bot Process (Python asyncio Event Loop)"]
        MAIN["src/main.py (Unified Orchestrator)"]

        subgraph Web_Layer["Keep-Alive Web Layer"]
            WEB["src/web.py (aiohttp Application)"]
            HEALTH["GET /health & GET /"]
        end

        subgraph Bot_Layer["Telegram Bot Layer"]
            BOT["src/bot.py (ApplicationBuilder)"]
            AUTH["@authorized_only Decorator"]
            HANDLERS["Command & Message Handlers"]
        end

        subgraph Schedule_Layer["Scheduling & Timing Engine"]
            SCHED["src/scheduler.py (AsyncIOScheduler)"]
            NUDGE_JOB["Proactive Nudge Interval Job"]
            REMIND_JOB["Dynamic Date-Triggered Reminder Jobs"]
            ACT_TRACK["In-Memory Activity Tracker"]
        end

        subgraph Intelligence_Layer["AI & Business Logic"]
            GEM_SVC["src/gemini.py"]
            PROMPTS["Persona & Nudge System Instructions"]
            EXTRACTOR["Reminder NLP Extractor (JSON)"]
            FALLBACK["Multi-Model Fallback Engine"]
        end

        subgraph Data_Layer["Data Access Layer"]
            DB["src/database.py"]
            CFG["src/config.py (pytz, env validation)"]
        end
    end

    UR -->|HTTP GET| HEALTH
    HEALTH --> CFG
    TG <-->|Long-Polling Updates & Messages| BOT
    BOT --> AUTH
    AUTH --> HANDLERS
    HANDLERS --> ACT_TRACK
    HANDLERS --> DB
    HANDLERS --> GEM_SVC
    HANDLERS --> SCHED
    
    SCHED --> NUDGE_JOB
    SCHED --> REMIND_JOB
    NUDGE_JOB --> CFG
    NUDGE_JOB --> ACT_TRACK
    NUDGE_JOB --> DB
    NUDGE_JOB --> GEM_SVC
    NUDGE_JOB -->|send_message| TG

    REMIND_JOB -->|send_message| TG
    REMIND_JOB --> DB

    GEM_SVC --> PROMPTS
    GEM_SVC --> EXTRACTOR
    GEM_SVC --> FALLBACK
    FALLBACK -->|REST / gRPC| GEMINI

    DB -->|PostgREST over HTTPS| SUPA
```

---

## 3. Complete Codebase File Tree & Role Map

```
chatbot/
│
├── .env                              # Local runtime environment secrets (gitignored)
├── .env.example                      # Documented environment variable template
├── .gitignore                        # Git exclusion rules (venv, .env, __pycache__, logs)
├── README.md                         # Quickstart, setup commands, and deployment guide
├── SPEC.md                           # Original product build specification & requirements
├── requirements.txt                  # Strict Python dependencies with version constraints
├── chatbot.md                        # MASTER TECHNICAL DOCUMENTATION (This file)
│
├── src/                              # Core Application Package
│   ├── __init__.py                   # Package initialization marker
│   ├── config.py                     # Config loading, validation, timezone & quiet hours logic
│   ├── database.py                   # Supabase client singleton, CRUD for messages & reminders
│   ├── gemini.py                     # Gemini LLM client, persona prompts, NLP reminder parser
│   ├── scheduler.py                  # APScheduler manager, activity tracker, nudge & reminder jobs
│   ├── bot.py                        # Telegram bot handlers, command routing, security filter
│   ├── web.py                        # aiohttp keep-alive HTTP web server (/health, /)
│   └── main.py                       # Unified entrypoint, async runner, signal & shutdown hooks
│
└── tests/                            # Automated Verification Suite
    ├── __init__.py                   # Test package marker
    ├── smoke_test.py                 # Async startup and shutdown lifecycle verification
    └── test_components.py            # Component tests (config, time math, persona, web, parser)
```

### Module Responsibility Matrix:

| Module | Primary Responsibility | Key Dependencies | Downstream Consumers |
| :--- | :--- | :--- | :--- |
| [`src/config.py`](src/config.py) | Environment parsing, time parsing, quiet hours math | `os`, `dotenv`, `pytz`, `logging` | All modules |
| [`src/database.py`](src/database.py) | Supabase PostgREST operations (`messages`, `reminders`) | `supabase-py`, `config` | `bot.py`, `scheduler.py` |
| [`src/gemini.py`](src/gemini.py) | LLM response generation, persona enforcement, reminder extraction | `google-genai` / `google-generativeai`, `json`, `config` | `bot.py`, `scheduler.py` |
| [`src/scheduler.py`](src/scheduler.py) | Interval nudge execution, dynamic reminder alerts, activity tracking | `apscheduler`, `database`, `gemini`, `config` | `main.py`, `bot.py` |
| [`src/bot.py`](src/bot.py) | Telegram update handlers, command parsing, chat security | `python-telegram-bot`, `database`, `gemini`, `scheduler`, `config` | `main.py` |
| [`src/web.py`](src/web.py) | HTTP health-check endpoints for UptimeRobot / Render | `aiohttp`, `config` | `main.py`, `tests` |
| [`src/main.py`](src/main.py) | Bootstrap process, event loop coordination, graceful termination | `asyncio`, `signal`, `web`, `bot`, `scheduler`, `config` | Python runtime |

---

## 4. Deep Dive: File-by-File Analysis

### 4.1 `src/main.py` — Application Orchestrator & Entry Point

**File Path**: [`src/main.py`](src/main.py)

#### Purpose & Lifecycle
`main.py` is the operational nerve center. It boots all background services in a unified `asyncio` loop, manages environment validation, registers OS signal handlers for clean SIGINT/SIGTERM termination, and ensures resources are properly closed upon shutdown.

#### Execution Step-by-Step (`main()`):
1. **Environment Validation**: Calls `Config.validate()`. If required keys are missing, logs high-visibility warnings.
2. **Web Server Initialization**: Awaits `start_web_server(host="0.0.0.0", port=Config.PORT)` to immediately expose `GET /health`. This satisfies hosting platforms (like Render) that monitor port binding.
3. **Fallback Guard**: If `TELEGRAM_BOT_TOKEN` is missing, the process does not crash; instead, it leaves the web server running indefinitely so diagnostics can be fetched over HTTP.
4. **Telegram Application Build**: Invokes `create_bot_app()` to construct the `ApplicationBuilder` instance.
5. **Scheduler Creation & Startup**: Calls `create_scheduler(bot_app)` which registers the interval nudge job and restores any pending reminders from Supabase. Then calls `scheduler.start()`.
6. **Telegram Polling Startup**: Calls `await bot_app.initialize()`, `await bot_app.start()`, and `await bot_app.updater.start_polling(drop_pending_updates=True)`. Dropping pending updates prevents spamming replies to old messages accumulated during offline periods.
7. **Signal & Teardown Handlers**: Registers a shutdown trigger for `SIGINT` and `SIGTERM` on supported platforms, sleeping until an `asyncio.Event` triggers.
8. **Graceful Cleanup**:
   - `scheduler.shutdown(wait=False)`
   - `await bot_app.updater.stop()`
   - `await bot_app.stop()`
   - `await bot_app.shutdown()`
   - `await web_runner.cleanup()`

---

### 4.2 `src/config.py` — Central Configuration & Time Engine

**File Path**: [`src/config.py`](src/config.py)

#### Purpose
Centralizes all environment variable retrieval, data type casting, fallback defaults, and timezone-aware quiet hours calculations.

#### Key Functions & Methods:

- `_parse_time(time_str: str, default: time) -> time`:
  Converts `"HH:MM"` string to `datetime.time(hour, minute)` with resilient exception fallback.
- `Config.get_timezone() -> pytz.BaseTzInfo`:
  Parses `USER_TIMEZONE` (default: `"Asia/Kolkata"`), falling back to `pytz.UTC` if invalid.
- `Config.get_quiet_hours() -> tuple[time, time]`:
  Returns parsed start (`23:00`) and end (`07:30`) time objects.
- `Config.is_in_quiet_hours(dt: Optional[datetime] = None) -> bool`:
  Calculates whether a given timestamp (or current local time) falls within the Do-Not-Disturb window. Handles both same-day windows (`01:00` to `06:00`) and **overnight windows crossing midnight** (`23:00` to `07:30`) via logic:
  $$\text{if } \text{start} > \text{end} \implies \text{is\_quiet} = (\text{now} \ge \text{start} \lor \text{now} \le \text{end})$$
- `Config.validate() -> list[str]`:
  Checks presence of required variables: `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `GEMINI_API_KEY`.

---

### 4.3 `src/bot.py` — Telegram User Interface & Interaction Layer

**File Path**: [`src/bot.py`](src/bot.py)

#### Purpose
Implements Telegram message handlers, user command dispatching, chat action typing indicators, and strict single-user authorization.

#### Security & Decorators:
- `@authorized_only`: Compares `update.effective_chat.id` against `Config.TELEGRAM_CHAT_ID`. If mismatched or unauthorized, logs a warning, returns a polite authorization rejection, and stops handler execution.

#### Command Inventory:
| Command | Handler Function | Action / Behavior |
| :--- | :--- | :--- |
| `/start` | `start_command` | Welcomes the user (`Config.USER_NAME`), introduces the coach persona, explains goals, and sets tone. |
| `/help` | `help_command` | Formats a Markdown cheat-sheet of all commands and reminder syntax examples. |
| `/reminders` | `reminders_command` | Queries Supabase for uncompleted reminders, formats timestamps relative to today/tomorrow in user timezone, and displays reminder IDs. |
| `/cancel <id>` | `cancel_command` | Deletes a pending reminder from Supabase and cancels the corresponding APScheduler job. Accepts aliases like `/cancelreminder`. |
| `/status` | `status_command` | Returns diagnostic stats: bot uptime status, user timezone, quiet hours state, nudge interval, pending reminders count, last activity time, memory window size, and active Gemini model. |
| `/nudge` | `nudge_command` | Sends typing action, pulls recent history, and forces an immediate contextual nudge generation. |

#### Message Router (`handle_message`):
1. **Activity Timestamp**: Calls `scheduler.record_user_activity()` (resets inactivity timer).
2. **Database Ingestion**: Persists user message (`role="user"`) to Supabase.
3. **Typing Indicator**: Triggers `context.bot.send_chat_action(ChatAction.TYPING)` for Telegram UI feedback.
4. **Reminder Extraction Check**: Calls `gemini.detect_and_extract_reminder(user_text)`.
   - If reminder detected: Saves reminder row to Supabase, registers dynamic APScheduler date job (`schedule_reminder_job`), replies with LLM confirmation text, and saves assistant confirmation to Supabase.
5. **Conversational LLM Reply**:
   - If not a reminder: Fetches recent history (`Config.MEMORY_WINDOW`), generates persona response via `gemini.generate_reply()`, replies to the user, and stores assistant response in Supabase.
6. **Error Handler (`error_handler`)**: Logs unhandled exceptions with full stack traces.

---

### 4.4 `src/gemini.py` — AI Intelligence & Prompt Management

**File Path**: [`src/gemini.py`](src/gemini.py)

#### Purpose
Encapsulates Google Gemini LLM communication, persona prompting, conversational history formatting, model cascading fallback, and NLP reminder extraction.

#### Key Features:
1. **Dual SDK Support & Client Initialization (`_init_client`)**:
   Attempts modern Google GenAI SDK (`from google import genai`) first. If unavailable, falls back cleanly to legacy SDK (`import google.generativeai`).
2. **Model Candidate Cascading (`_get_model_candidates`)**:
   Defines an automatic failover list:
   - Primary: `Config.GEMINI_MODEL` (default: `gemini-3.5-flash-lite`)
   - Fallbacks: `gemini-3.5-flash-lite`, `gemini-3.6-flash`, `gemini-3.5-flash`, `gemini-2.5-flash-lite`.
3. **History Formatting Without Duplication (`_format_history_for_new_sdk` / `_format_history_for_legacy_sdk`)**:
   Maps database role `"user"` $\to$ `"user"` and `"assistant"` $\to$ `"model"`. Checks message contents to avoid duplicate prompts when history already contains the latest message.
4. **Conversational Reply Generation (`generate_reply`)**:
   Executes `client.models.generate_content` using `SYSTEM_INSTRUCTION` at temperature `0.7`.
5. **Contextual Proactive Nudge Generation (`generate_nudge`)**:
   Combines `SYSTEM_INSTRUCTION` + `NUDGE_SYSTEM_PROMPT` at temperature `0.8` to generate spontaneous, friend-like check-ins based on the latest topics in chat history.
6. **Natural Language Reminder Extraction (`detect_and_extract_reminder`)**:
   - Fast keyword pre-filter (`remind`, `alarm`, `wake me`, `ping me at`, etc.).
   - If matched, invokes Gemini with `response_mime_type="application/json"` and temperature `0.2` passing current local timestamp & timezone.
   - Extracts `reminder_text`, calculates ISO 8601 `remind_at_iso`, and generates a friendly `confirmation_reply`. If time already passed today, rolls over to tomorrow.

---

### 4.5 `src/scheduler.py` — Proactive Engine & Alarm Manager

**File Path**: [`src/scheduler.py`](src/scheduler.py)

#### Purpose
Manages scheduled jobs via `apscheduler.schedulers.asyncio.AsyncIOScheduler`, in-memory activity tracking, quiet hours suppression, and dynamic reminder delivery.

#### Functions & Handlers:
- `record_user_activity()` / `get_last_user_activity()`:
  Maintains thread-safe in-memory UTC timestamp of user messages.
- `proactive_nudge_job(bot_app)`:
  - Validates `TELEGRAM_CHAT_ID`.
  - **Check 1: Quiet Hours**: Calls `Config.is_in_quiet_hours()`. If active, skips nudge.
  - **Check 2: Inactivity Window**: If `RESET_NUDGE_ON_ACTIVITY` is enabled, checks elapsed time since `_last_user_activity` (falling back to database query if memory is uninitialized). If elapsed time $< \text{NUDGE\_INTERVAL\_MINUTES}$, skips nudge.
  - **Check 3: Execution**: Pulls recent history, generates nudge via `gemini.generate_nudge()`, delivers via Telegram `send_message`, and logs message to database.
- `schedule_reminder_job(bot_app, reminder_id, chat_id, reminder_text, remind_at)`:
  Registers a one-shot `trigger="date"` APScheduler job with ID `reminder_<id>`.
- `reminder_alert_callback(bot_app, reminder_id, chat_id, reminder_text)`:
  Fires when reminder alarm triggers: delivers formatted Markdown reminder to Telegram, marks reminder completed in Supabase, and logs notification in message history.
- `load_and_schedule_pending_reminders(bot_app)`:
  Runs on bot startup. Reads uncompleted reminders from Supabase. If `remind_at > now`, registers the alarm; if already expired while offline, marks it completed.
- `create_scheduler(bot_app) -> AsyncIOScheduler`:
  Creates scheduler tied to user timezone, registers recurring interval nudge job (`study_nudge_job`), restores pending reminders, and returns instance.

---

### 4.6 `src/database.py` — Supabase Persistence Layer

**File Path**: [`src/database.py`](src/database.py)

#### Purpose
Encapsulates all PostgreSQL data persistence using `supabase-py` and the `service_role` key (which securely bypasses Row Level Security for backend automation).

#### CRUD Methods:
- `get_supabase_client() -> Client`:
  Lazily instantiates and caches the singleton `supabase.Client`.
- `save_message(chat_id: int, role: str, content: str) -> Optional[dict]`:
  Inserts a row into `messages`.
- `get_recent_messages(chat_id: int, limit: int = 20) -> list[dict]`:
  Selects latest messages ordered by `created_at desc`, then reverses the list into chronological order (oldest first) so LLM receives conversation history sequentially.
- `get_last_user_message_time(chat_id: int) -> Optional[datetime]`:
  Queries the timestamp of the single most recent `role='user'` message.
- `save_reminder(chat_id: int, reminder_text: str, remind_at: datetime) -> Optional[dict]`:
  Inserts row into `reminders` with `is_completed=False`.
- `get_pending_reminders(chat_id: Optional[int] = None) -> list[dict]`:
  Fetches all rows where `is_completed=False`, ordered by `remind_at asc`.
- `mark_reminder_completed(reminder_id: int) -> bool`:
  Updates `is_completed=True` by primary key.
- `delete_reminder(reminder_id: int, chat_id: int) -> bool`:
  Deletes reminder matching `id` and `chat_id`.

---

### 4.7 `src/web.py` — Keep-Alive HTTP Server

**File Path**: [`src/web.py`](src/web.py)

#### Purpose
Runs a high-performance asynchronous HTTP server via `aiohttp` to expose endpoints required for hosting uptime monitors.

#### Endpoints:
1. `GET /`:
   ```json
   {
     "status": "online",
     "service": "Study Coach Telegram Bot",
     "timestamp": "2026-09-02T05:00:00.000000+00:00"
   }
   ```
2. `GET /health`:
   Returns HTTP 200 with runtime health diagnostics:
   ```json
   {
     "status": "healthy",
     "timestamp": "2026-09-02T10:30:00+05:30",
     "timezone": "Asia/Kolkata",
     "in_quiet_hours": false,
     "nudge_interval_minutes": 75
   }
   ```
- `start_web_server(host, port) -> AppRunner`:
  Binds TCP site asynchronously to allow non-blocking coexistence with Telegram polling.

---

### 4.8 Test Suite (`smoke_test.py` & `test_components.py`)

**File Paths**:
- [`tests/smoke_test.py`](tests/smoke_test.py)
- [`tests/test_components.py`](tests/test_components.py)

#### Test Coverage:
1. **`TestSmokeLifecycle`**:
   - Validates that `start_web_server` binds port `8888` and cleans up properly.
   - Validates that `create_scheduler` initializes, registers `study_nudge_job`, starts, and shuts down.
2. **`TestConfigAndQuietHours`**:
   - Tests string parsing (`"23:00"` $\to$ `time(23, 0)`).
   - Tests overnight quiet hours (e.g. 23:30 is quiet, 04:00 is quiet, 14:00 is active, 08:00 is active in `Asia/Kolkata`).
   - Tests same-day quiet windows (`01:00` to `06:00`).
3. **`TestGeminiPersonaFormatting`**:
   - Asserts key requirements (cheerful, tough love, anti-sycophancy, short cadence, safety boundaries) are present in `SYSTEM_INSTRUCTION`.
   - Asserts history conversion logic correctly formats roles and message parts.
4. **`TestSchedulerActivityTracking`**:
   - Asserts `record_user_activity` populates `get_last_user_activity`.
5. **`TestWebServerEndpoints`** (`AioHTTPTestCase`):
   - Asserts `GET /` returns status 200 with `"online"`.
   - Asserts `GET /health` returns status 200 with `"healthy"` and expected JSON keys.
6. **`TestReminderExtraction`**:
   - Tests non-reminder filtering (returns `None` immediately without API calls).
   - Tests reminder extraction NLP schema parsing.

---

### 4.9 Root Project Files

- **[`SPEC.md`](SPEC.md)**: Product specification defining interface, database requirements, Gemini free tier instructions, persona constraints, and Render + UptimeRobot keep-alive architecture.
- **[`README.md`](README.md)**: User-facing guide with setup instructions, SQL migration scripts, Render deployment steps, and command references.
- **[`requirements.txt`](requirements.txt)**: Python package manifest containing:
  - `python-telegram-bot[job-queue]>=21.0`
  - `google-genai>=1.0.0`
  - `google-generativeai>=0.8.0`
  - `supabase>=2.0.0`
  - `aiohttp>=3.9.0`
  - `apscheduler>=3.10.0`
  - `python-dotenv>=1.0.0`
  - `pytz>=2024.1`
  - `pydantic>=2.0.0`
- **[`.env.example`](.env.example)**: Documented environment variable template.

---

## 5. Data Flow & Sequence Diagrams

### 5.1 Application Startup & Reconnection Sequence

```mermaid
sequenceDiagram
    autonumber
    actor Dev as Developer / Render Host
    participant Main as src/main.py
    participant Config as src/config.py
    participant Web as src/web.py
    participant Sched as src/scheduler.py
    participant Supa as Supabase DB
    participant Bot as src/bot.py
    participant TG as Telegram Servers

    Dev->>Main: python -m src.main
    Main->>Config: Config.validate()
    Config-->>Main: validation results
    Main->>Web: start_web_server(0.0.0.0, PORT)
    Web-->>Main: Web server running on /health
    Main->>Bot: create_bot_app()
    Bot-->>Main: Application instance built
    Main->>Sched: create_scheduler(bot_app)
    Sched->>Sched: add_job(proactive_nudge_job, interval=75m)
    Sched->>Supa: get_pending_reminders()
    Supa-->>Sched: list of pending reminders
    loop For each pending reminder
        alt remind_at > now
            Sched->>Sched: schedule_reminder_job(date=remind_at)
        else expired while offline
            Sched->>Supa: mark_reminder_completed(id)
        end
    end
    Sched->>Sched: scheduler.start()
    Main->>Bot: bot_app.initialize() & bot_app.start()
    Main->>TG: bot_app.updater.start_polling(drop_pending_updates=True)
    TG-->>Bot: Long-polling connection established
    Note over Main: System ready & listening
```

---

### 5.2 Inbound Message Processing & Reminder Extraction

```mermaid
sequenceDiagram
    autonumber
    actor User as User
    participant TG as Telegram Cloud
    participant Bot as src/bot.py
    participant Sched as src/scheduler.py
    participant Supa as Supabase DB
    participant Gem as src/gemini.py
    participant LLM as Google Gemini API

    User->>TG: "Remind me in 45 minutes to do Math revision"
    TG->>Bot: Update (Message text)
    Bot->>Bot: @authorized_only check (chat_id == TELEGRAM_CHAT_ID)
    Bot->>Sched: record_user_activity()
    Bot->>Supa: save_message(chat_id, "user", text)
    Bot->>TG: send_chat_action(ChatAction.TYPING)
    Bot->>Gem: detect_and_extract_reminder(user_text)
    Gem->>Gem: Keyword match check ("remind")
    Gem->>LLM: JSON Extraction Prompt (Current Time, Timezone, User Text)
    LLM-->>Gem: {"is_reminder": true, "reminder_text": "Math revision", "remind_at_iso": "...", "confirmation_reply": "..."}
    Gem-->>Bot: reminder_info dict
    
    alt Is Reminder Request
        Bot->>Supa: save_reminder(chat_id, "Math revision", remind_at)
        Supa-->>Bot: saved reminder #{id}
        Bot->>Sched: schedule_reminder_job(bot_app, id, chat_id, text, remind_at)
        Bot->>TG: reply_text(confirmation_reply)
        Bot->>Supa: save_message(chat_id, "assistant", confirmation_reply)
    else Regular Conversation
        Bot->>Supa: get_recent_messages(chat_id, limit=20)
        Supa-->>Bot: message history
        Bot->>Gem: generate_reply(chat_id, user_text, history)
        Gem->>LLM: Persona Prompt + History
        LLM-->>Gem: Coach response text
        Gem-->>Bot: reply_text
        Bot->>TG: reply_text(reply_text)
        Bot->>Supa: save_message(chat_id, "assistant", reply_text)
    end
```

---

### 5.3 Proactive Nudge Execution Sequence

```mermaid
sequenceDiagram
    autonumber
    participant Clock as APScheduler (Every 75m)
    participant Job as proactive_nudge_job()
    participant Config as src/config.py
    participant Sched as src/scheduler.py
    participant Supa as Supabase DB
    participant Gem as src/gemini.py
    participant LLM as Google Gemini API
    participant TG as Telegram Bot API
    actor User as User

    Clock->>Job: Trigger interval job
    Job->>Config: is_in_quiet_hours()
    alt Inside Quiet Hours (23:00 - 07:30)
        Config-->>Job: true
        Note over Job: Log suppression & exit
    else Outside Quiet Hours
        Config-->>Job: false
        Job->>Sched: get_last_user_activity()
        alt Active within last 75 minutes
            Note over Job: User active recently -> skip nudge & reset window
        else Inactive > 75 minutes
            Job->>Supa: get_recent_messages(chat_id, limit=20)
            Supa-->>Job: recent chat history
            Job->>Gem: generate_nudge(chat_id, history)
            Gem->>LLM: Persona + Nudge System Prompt + History
            LLM-->>Gem: Context-aware spontaneous text
            Gem-->>Job: nudge_text
            Job->>TG: bot.send_message(chat_id, nudge_text)
            TG->>User: 🔔 Nudge notification delivered!
            Job->>Supa: save_message(chat_id, "assistant", nudge_text)
        end
    end
```

---

### 5.4 Scheduled Reminder Delivery Sequence

```mermaid
sequenceDiagram
    autonumber
    participant Clock as APScheduler (Date Trigger)
    participant Callback as reminder_alert_callback()
    participant TG as Telegram Bot API
    participant Supa as Supabase DB
    actor User as User

    Clock->>Callback: Date trigger alarm fires (remind_at reached)
    Callback->>TG: send_message(chat_id, "⏰ Reminder! Time for Math revision! 🚀")
    TG->>User: ⏰ Push Alert Notification
    Callback->>Supa: mark_reminder_completed(reminder_id)
    Callback->>Supa: save_message(chat_id, "assistant", alert_text)
```

---

### 5.5 Keep-Alive Health Ping Cycle

```mermaid
sequenceDiagram
    autonumber
    participant UR as UptimeRobot (External)
    participant Web as src/web.py (aiohttp)
    participant Config as src/config.py

    loop Every 5 Minutes
        UR->>Web: HTTP GET /health
        Web->>Config: get_timezone(), is_in_quiet_hours()
        Config-->>Web: Timezone & Quiet state
        Web-->>UR: HTTP 200 OK {"status": "healthy", "in_quiet_hours": false, ...}
        Note over Web: Render instance remains awake & active
    end
```

---

## 6. Database Schema & Entity Relationship

The database runs on Supabase (PostgreSQL). Two primary tables are maintained under the `public` schema.

```mermaid
erDiagram
    MESSAGES {
        bigint id PK "Identity auto-increment"
        timestamptz created_at "Default timezone('utc', now())"
        text role "'user' or 'assistant'"
        text content "Message text content"
        bigint chat_id "Telegram chat ID"
    }

    REMINDERS {
        bigint id PK "Identity auto-increment"
        timestamptz created_at "Default timezone('utc', now())"
        bigint chat_id "Telegram chat ID"
        text reminder_text "Description of task/activity"
        timestamptz remind_at "Target scheduled execution time"
        boolean is_completed "Default false"
    }
```

### Complete SQL Migration DDL:

```sql
-- 1. Conversation Memory Table
create table if not exists public.messages (
    id bigint generated by default as identity primary key,
    created_at timestamp with time zone default timezone('utc'::text, now()) not null,
    role text not null check (role in ('user', 'assistant')),
    content text not null,
    chat_id bigint not null
);

-- Index for fast memory retrieval by chat and recency
create index if not exists idx_messages_chat_id_created_at 
    on public.messages (chat_id, created_at desc);

-- 2. Scheduled Reminders Table
create table if not exists public.reminders (
    id bigint generated by default as identity primary key,
    created_at timestamp with time zone default timezone('utc'::text, now()) not null,
    chat_id bigint not null,
    reminder_text text not null,
    remind_at timestamp with time zone not null,
    is_completed boolean default false not null
);

-- Index for pending reminder queries
create index if not exists idx_reminders_pending 
    on public.reminders (chat_id, is_completed, remind_at asc);

-- 3. Row Level Security & Service Role Access
alter table public.messages enable row level security;
alter table public.reminders enable row level security;

-- Grant full control to service_role (bypasses RLS for backend bot)
grant all on table public.messages to service_role;
grant all on table public.reminders to service_role;
grant all on all sequences in schema public to service_role;
```

---

## 7. AI Persona & Prompt Engineering Details

### Persona Core Pillars (from `SYSTEM_INSTRUCTION`):

1. **User Identity & Strict Naming Rules**:
   - The user is addressed by `Config.USER_NAME` (default: **Friend**).
   - **STRICT PROHIBITION**: Never use generic clichés or pet names such as *"bestie"*, *"babe"*, *"hun"*, *"bro"*, *"pal"*, or *"buddy"*. Always address them naturally by `Config.USER_NAME`.
2. **Zero-Promise Policy**:
   - Strictly recognizes that the user does NOT make promises. Never says *"you promised"* or talks about *"broken promises"*.
   - Focuses purely on the user's self-selected goals, declared priorities, and targets.
3. **Everyday Vibe (Warm, Real & Cheerful Friend)**:
   - Cheerful, warm, uplifting, and fun to text.
   - Natural, conversational texting style—expressive, empathetic, and sweet.
   - Celebrates wins and validates study progress.
4. **Dynamic Tone Mirroring & Emotional Resonance**:
   - **High Energy / Excited**: Matches excitement, drops emojis, and hypes him up.
   - **Stressed / Overwhelmed**: Drops exclamation marks, offers grounding empathy, and breaks tasks into 5-minute micro-actions.
   - **Procrastinating / Lazy**: High-energy tough love accountability, playful yet direct.
   - **Winding Down / Late Night**: Validates hard work and supports good sleep hygiene.
5. **Conversational Texture & Casual Imperfections**:
   - Natural human reactions and fillers (`"ugh"`, `"haha"`, `"hmm"`, `"tbh"`, `"wait"`, `"honestly"`).
   - Natural contractions, occasional lowercase starts.
   - STRICTLY BANS corporate AI speech (*"As an AI..."*, *"It is important to remember..."*, *"Let's delve into..."*).
6. **Honest & Direct (Anti-Sycophancy)**:
   - Never agrees just to be polite. Corrects flawed logic or bad study plans directly.
7. **Burst Cadence & Text Bubbles**:
   - Short and punchy (2–4 sentences total).
   - Thoughts structured in 1 to 3 bubbles separated by blank lines for realistic burst messaging.
8. **Safety & Medical Boundaries**:
   - Supportive friend and study coach, not a doctor or therapist. Directs serious emotional distress to trusted real-world professionals.

### Proactive Nudge Prompt Structure (`NUDGE_SYSTEM_PROMPT`):
- Frames the message as **initiated by the bot out of spontaneous curiosity**.
- Forbids robotic alerts like *"This is your 75-minute reminder"*.
- References recent specific topics and goals (zero-promise compliant).

### Daily Briefing Prompts:
- **`MORNING_KICKOFF_PROMPT`**: Energizing morning check-in asking for today's top study priorities and game plan.
- **`NIGHTLY_WRAPUP_PROMPT`**: Relaxed, reflective evening check-in asking how studying went, validating effort, and encouraging sleep.

### Reminder Extraction Prompt:
- Formats local time and timezone into the prompt context.
- Returns strict JSON schema:
  ```json
  {
    "is_reminder": true,
    "reminder_text": "String summarizing task",
    "remind_at_iso": "2026-08-28T18:00:00+05:30",
    "confirmation_reply": "Got it! ⏰ Reminder set for 06:00 PM."
  }
  ```

---

## 8. Configuration & Environment Reference

| Variable Name | Type | Required | Default Value | Description |
| :--- | :---: | :---: | :---: | :--- |
| `TELEGRAM_BOT_TOKEN` | `str` | **Yes** | — | Telegram Bot API token generated via [@BotFather](https://t.me/BotFather). |
| `TELEGRAM_CHAT_ID` | `int` | **Yes** | — | Personal Telegram chat ID for single-user authorization. |
| `SUPABASE_URL` | `str` | **Yes** | — | Supabase project API URL (`https://<project-ref>.supabase.co`). |
| `SUPABASE_SERVICE_ROLE_KEY` | `str` | **Yes** | — | Supabase `service_role` key bypassing RLS policies. |
| `GEMINI_API_KEY` | `str` | **Yes** | — | Google AI Studio API key for Gemini models. |
| `GEMINI_MODEL` | `str` | No | `gemini-3.1-flash-lite` | Primary Gemini model identifier for text generation. |
| `USER_NAME` | `str` | No | `Friend` | Name or nickname the coach uses when addressing you. |
| `NUDGE_INTERVAL_MINUTES` | `int` | No | `75` | Frequency of proactive check-ins (recommended 60–90 min). |
| `MEMORY_WINDOW` | `int` | No | `20` | Number of recent messages fetched as context for LLM. |
| `RESET_NUDGE_ON_ACTIVITY` | `bool` | No | `true` | Resets nudge timer whenever the user sends a message. |
| `ENABLE_DAILY_BRIEFINGS` | `bool` | No | `true` | Enables scheduled Morning Kickoff and Nightly Wrap-up check-ins. |
| `MORNING_KICKOFF_TIME` | `str` | No | `08:30` | 24-hour time (`HH:MM`) for the morning kickoff greeting. |
| `NIGHTLY_WRAPUP_TIME` | `str` | No | `22:30` | 24-hour time (`HH:MM`) for the nightly wrap-up reflection. |
| `USER_TIMEZONE` | `str` | No | `Asia/Kolkata` | Standard IANA timezone string for quiet hours & reminders. |
| `QUIET_HOURS_START` | `str` | No | `23:00` | 24-hour time (`HH:MM`) when quiet hours begin. |
| `QUIET_HOURS_END` | `str` | No | `07:30` | 24-hour time (`HH:MM`) when quiet hours conclude. |
| `PORT` | `int` | No | `8080` | Port for the internal HTTP health check server. |

---

## 9. Security, Access Control & Safety Rules

1. **Single-User Authorization**:
   Every incoming update in [`src/bot.py`](src/bot.py) is guarded by `@authorized_only`. Any message from an unrecognized `chat_id` is rejected immediately, preventing token drainage or private data leakage.
2. **Database Row Level Security (RLS)**:
   The backend uses `SUPABASE_SERVICE_ROLE_KEY`. Supabase tables have RLS enabled with zero public/anon policies, preventing unauthorized external access via public client SDKs.
3. **Timezone & Sleep Protection**:
   Nudges are checked against [`Config.is_in_quiet_hours()`](src/config.py#L100-L116) at runtime, preventing disturbances while the user is sleeping.
4. **Safety Disclaimers**:
   The persona prompt explicitly instructs the LLM not to provide medical, psychiatric, or crisis therapy advice.

---

## 10. Deployment & Infrastructure Runbook

### Deploying to Render (Free Web Service)

1. **Repository Setup**: Push codebase to GitHub.
2. **Create Render Service**:
   - Environment: `Python 3`
   - Build Command: `pip install -r requirements.txt`
   - Start Command: `python -m src.main`
   - Plan: `Free`
3. **Configure Environment Variables**:
   Add all keys from [Section 8](#8-configuration--environment-reference).
4. **Setup UptimeRobot Keep-Alive**:
   - Monitor Type: `HTTP(s)`
   - URL: `https://<your-render-app>.onrender.com/health`
   - Interval: `5 minutes`

### Local Development Commands

```bash
# 1. Activate virtual environment
.\venv\Scripts\Activate.ps1   # Windows PowerShell
# source venv/bin/activate    # Linux / macOS

# 2. Run unit & component tests
python -m unittest discover -s tests

# 3. Run application locally
python -m src.main
```

---

## 11. Troubleshooting & Diagnostics Guide

| Symptom / Error | Root Cause | Resolution |
| :--- | :--- | :--- |
| `⚠️ Missing environment variables: ...` | `.env` file not created or missing keys. | Copy `.env.example` to `.env` and fill all required variables. |
| `Blocked unauthorized interaction attempt` | User messaging the bot has a different chat ID than `TELEGRAM_CHAT_ID`. | Verify personal numeric chat ID via [@userinfobot](https://t.me/userinfobot) and update `TELEGRAM_CHAT_ID`. |
| Proactive nudges not firing during the day | Inactivity reset or quiet hours active. | Check `/status` command in Telegram. Ensure `USER_TIMEZONE` matches local time and quiet hours are configured properly. |
| `RESOURCE_EXHAUSTED (429)` from Gemini | Free-tier quota exceeded on primary model. | Automatic fallback handles cascading. You can also change `GEMINI_MODEL` to `gemini-2.5-flash-lite` or `gemini-3.5-flash`. |
| Render Web Service sleeping after 15 mins | UptimeRobot ping not configured or pointing to wrong URL. | Ensure UptimeRobot is pinging `https://<app-name>.onrender.com/health` on a 5-minute interval. |
| `SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY must be configured` | Supabase credentials missing in runtime environment. | Check Supabase Project Settings $\to$ API $\to$ copy URL and `service_role` secret key. |

## 12. Deadline Reminder System

The Deadline Reminder system manages time-sensitive tasks with multiple preemptive alerts and interactive snooze/confirm capabilities.

### Commands Table
| Command | Description |
|---------|-------------|
| `/remind <text>` | Adds a deadline. E.g. `/remind DBMS assignment due 26/10/26 23:59`. Followed by inline button confirmation. |
| `/reminders` | Lists all active deadlines with their due dates and next pending alerts. |
| `/edit <id> <text>` | Edits an existing active deadline. |
| `/done <id>` | Marks a deadline as completed and cancels pending alerts. |
| `/cancel <id>` | Cancels a deadline reminder. |

### System Flow Description
1. **Creation**: User issues `/remind <text>`. Gemini parses the text into title, date, and time. If time is missing, the bot prompts for it.
2. **Alert Computation**: Alerts are computed avoiding quiet hours.
3. **Confirmation**: User confirms via inline buttons (`remind_confirm`, `remind_cancel`). Data is stored in Supabase.
4. **Checking**: A global `deadline_alert_check_job` runs every 6 hours to find due pending alerts.
5. **Delivery & Snooze**: Alerts are sent directly to the chat with a `snooze_{id}` inline button which delays the alert for 1 hour.

### DB Schema Overview
- `db_create_reminder`, `db_get_active_reminders`, `db_get_reminder`, `db_set_reminder_status`, `db_update_reminder`
- Alerts table tracks offset labels, exact fire times, and status ('pending', 'sent', 'skipped'). Atomicity is handled by `db_mark_alert_sent` and `db_mark_alert_skipped`.

### Scheduler Behavior
- `deadline_alert_check_job` running every `REMINDER_CHECK_INTERVAL_HOURS` replaces the previous event-driven reminder approach. Catch-up mechanisms exist for offline states.
- 1-hour snooze is handled by dynamically scheduled APScheduler `date` triggers.


## 13. Timetable-aware Nudges

The Study Coach Bot natively parses uploaded class timetables using Gemini's multimodal vision capabilities to intelligently adapt study nudges around a student's actual schedule.

### Feature Commands
- /timetable — Upload a new class timetable image (PNG, JPEG, WEBP, HEIC, HEIF). Replaces any existing timetable. The bot uses a confirmation flow before saving.
- /timetable_show — Displays the current parsed timetable and validity period.
- /noclass <date> — Mark a specific date (e.g. 	oday, 	omorrow, DD/MM/YY) as a holiday/sick day. Cancels pending timetable-driven nudges for that day.

### Image Parsing & Validation
When an image is uploaded:
1. Validated for size limits (< 7 MB).
2. Sent directly to Gemini via gemini.extract_timetable_from_image to structured JSON.
3. Cleaned and structurally validated via 	imetable.validate_slots() ensuring mandatory fields (day_of_week, start_time, end_time, subject).

### Business Rules & Nudge Generation
Timetables remain active for **4 months** (120 days) from the date of upload.
Every morning, or at the end of Quiet Hours, the bot computes the day's class gaps and end-of-day slots:
- **Gap Nudge**: A gap of > 45 minutes between classes triggers a study suggestion in the middle of the break.
- **End of Day Nudge**: Scheduled 30 minutes after the last class of the day concludes.

All timetable-based nudges leverage the user's nearest active deadline as context (db_get_nearest_active_reminder).

### Database Integration
New Supabase schemas power this feature:
- 	imetable_settings: Stores chat_id, uploaded_at timestamp.
- class_slots: Stores individual class blocks tied to chat_id.
- 
o_class_days: Tracks dates marked by /noclass to suspend nudges.
- 	imetable_nudges: Logs the precomputed trigger times, statuses (pending, sent, skipped), and ties them to chat_id.

Nudges are executed by 	imetable_nudge_check_job every 30 minutes. The system dynamically skips nudges if the user has been active within 30 minutes prior to the trigger, or if there are no active deadlines to study for.
