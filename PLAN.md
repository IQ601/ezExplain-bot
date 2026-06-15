# 🚀 EzExplain — The Telegram Learning Engine

> **"Explain it to me like I'm 5, 10, in high school, or at university — and then keep going."**

A Telegram bot that doesn't just explain things — it **teaches, quizzes, adapts, enriches, and remembers**. Powered by Groq's blazing-fast inference under the hood, with a modular architecture designed to scale to any LLM backend.

---

## 🌟 North Star Vision

```
┌─────────────────────────────────────────────────────┐
│                                                     │
│   EzExplain = Explanations                         │
│             + Adaptive Learning                     │
│             + Multi-Modal Output                    │
│             + Personal Memory                       │
│             + Community Library                     │
│             + Group Intelligence                    │
│                                                     │
└─────────────────────────────────────────────────────┘
```

Not a one-shot bot. A **pocket tutor** you keep coming back to.

---

## 📡 Table of Contents

1. [Architecture](#1-architecture)
2. [Features — The Full Suite](#2-features--the-full-suite)
3. [Interaction Model](#3-interaction-model)
4. [Project Structure](#4-project-structure)
5. [Data Model & Storage](#5-data-model--storage)
6. [Prompt Engineering System](#6-prompt-engineering-system)
7. [Multi-Model Strategy](#7-multi-model-strategy)
8. [Error Recovery & Resilience](#8-error-recovery--resilience)
9. [Security & Abuse Prevention](#9-security--abuse-prevention)
10. [Observability](#10-observability)
11. [Deployment & DevOps](#11-deployment--devops)
12. [Testing Strategy](#12-testing-strategy)
13. [Roadmap](#13-roadmap)

---

## 1. Architecture

### 1.1 System Diagram

```
                    ┌──────────────────────────────┐
                    │       Cloudflare / Nginx       │
                    │     (Rate limit + WAF)         │
                    └──────────┬───────────────────┘
                               │ Webhook
                    ┌──────────▼───────────────────┐
                    │   Telegram Bot API Server     │
                    └──────────┬───────────────────┘
                               │
                    ┌──────────▼───────────────────┐
                    │      python-telegram-bot      │
                    │         (async, PTB 21.x)     │
                    │                               │
                    │   ┌─────────────────────┐     │
                    │   │   Router Layer       │     │
                    │   │  /start  /help       │     │
                    │   │  /explain /quiz      │     │
                    │   │  /compare /save      │     │
                    │   │  /library /stats     │     │
                    │   │  /feedback inline    │     │
                    │   └─────────┬───────────┘     │
                    └─────────────┼─────────────────┘
                                  │
        ┌─────────────────────────┼─────────────────────────┐
        │                         │                         │
        ▼                         ▼                         ▼
┌─────────────────┐    ┌──────────────────┐    ┌──────────────────┐
│  Groq Client     │    │  Memory Layer     │    │  Content Enrich  │
│  (primary LLM)   │    │  (SQLite/Redis)   │    │  (Wikipedia API)  │
│                  │    │                  │    │                  │
│  • llama-3-70b   │    │  • User profiles  │    │  • Source lookup  │
│  • mixtral-8x7b  │    │  • History        │    │  • Related topics │
│  • llama-3-8b    │    │  • Preferences    │    │  • ASCII diagrams │
│  • gemma2-9b     │    │  • Explanations   │    │  • Mermaid graphs │
│  • whisper       │    │  • Spaced-rep     │    │  • Image gen      │
└────────┬─────────┘    │  • Feedback       │    │  (future)         │
         │              │  • Achievements   │    └──────────────────┘
         │              └──────────────────┘
         │
         ▼
┌──────────────────────────────┐
│   Fallback Chain             │
│                              │
│   Groq Primary ──► Groq      │
│   llama3-70b      Fallback 1 │
│                   (Mixtral)  │
│                      ──►     │
│                   OpenAI     │
│                   Fallback 2 │
│                   (if key    │
│                    present)  │
└──────────────────────────────┘
```

### 1.2 Layered Architecture (Clean)

```
┌─────────────────────────────────────────────────────────┐
│  L1: Presentation Layer                                  │
│  ─────────────────                                       │
│  Handlers, keyboards, formatting, i18n strings           │
│  Only talks to Application Layer via typed calls         │
├─────────────────────────────────────────────────────────┤
│  L2: Application Layer                                   │
│  ─────────────────                                       │
│  Orchestrators: ExplainOrchestrator, QuizOrchestrator,   │
│  CompareOrchestrator, LibraryOrchestrator                │
│  Pure business logic — no Telegram primitives            │
├─────────────────────────────────────────────────────────┤
│  L3: Domain Layer                                        │
│  ─────────────────                                       │
│  Entities: User, Explanation, Topic, Quiz, Feedback      │
│  Value Objects: DifficultyLevel, LearningStyle           │
│  Ports (interfaces) for repositories & LLM clients       │
├─────────────────────────────────────────────────────────┤
│  L4: Infrastructure Layer                                │
│  ─────────────────                                       │
│  GroqClient, WikipediaClient, SQLiteRepo, RedisCache     │
│  Telegram adapter, LLM fallback chain                    │
└─────────────────────────────────────────────────────────┘
```

### 1.3 Design Decisions

| Decision | Choice | Why |
|----------|--------|-----|
| **Framework** | python-telegram-bot 21.x | Best async Telegram lib for Python, built-in ConversationHandler, webhook support |
| **LLM Backend** | Groq (primary) | 250 tok/s on llama3-70b — near-instant explanations, generous free tier |
| **Database** | SQLite (dev) → PostgreSQL (prod) | Zero-setup for dev, then proper concurrent access |
| **Cache** | Redis | Explanation caching (identical topic+level TTL 1h), session state, rate limiting |
| **Async** | `asyncio` + `anyio` | Native async through entire stack |
| **Deployment** | Docker + docker-compose | Reproducible, one-command deploy anywhere |
| **State** | Redis-backed FSM | Survives restarts, shared across multiple instances |

---

## 2. Features — The Full Suite

### 2.1 Core: Explanations (4 Levels)

| Level | Icon | Tone | Audience | Detail |
|-------|------|------|----------|--------|
| **ELI5** | 🧸 | Whimsical, toy/metaphor-driven | No prerequisites | Max 3 sentences per concept, one core analogy |
| **ELI10** | 🎮 | Curious, "here's how the world works" | Elementary reading | Connects to everyday experience |
| **High School** | 📚 | Textbook-but-friendly | Basic science/math literacy | Introduces proper terms with definitions |
| **University** | 🎓 | Rigorous, precise, caveats | Domain familiarity | Names researchers, open questions, formulas |

### 2.2 🧠 Smart Explanation Features

- **Streaming** — Explanation appears word-by-word (Telegram `sendChatAction("typing")` + chunked delivery)
- **Auto-Detect Topic Language** — Explain in the same language the user typed
- **Structured Output** — Each explanation includes:
  - **Core Idea** (1 sentence)
  - **The Explanation** (level-appropriate)
  - **Key Takeaway** (memorable one-liner)
  - **Related Topics** (2-3 buttons to dive deeper)
- **Follow-Up Detection** — If user replies "tell me more about X" → bot detects it's a subtopic, not a new topic
- **Explain Button on Any Message** — Inline: forward any message to the bot → it explains the content

### 2.3 ❓ Quiz Mode (`/quiz`)

After any explanation, user can tap **"📝 Quiz Me"** → bot generates:

- 3 multiple-choice questions about the explanation
- Adaptive difficulty based on the level they chose
- Correct answer with explanation for wrong guesses
- Score tracking per topic

### 2.4 🔄 Compare Mode (`/compare`)

```
/compare gravity relativity
```

Shows a side-by-side comparison of two related topics across all 4 levels, highlighting:
- Where they connect
- Where they diverge
- Which is a prerequisite for the other

### 2.5 📚 Personal Library (`/library`)

- `📖 My Library` — scrollable list of all topics you've explored
- `⭐ Bookmark` — save explanations, tag them (#physics, #fun)
- `🔍 Search` — full-text search across your saved explanations
- `📤 Export` — export as PDF or Markdown

### 2.6 🧩 Spaced Repetition ("Smart Review")

- After explanation, bot asks: *"Want me to quiz you on this in 1 day / 3 days / 1 week?"*
- At the scheduled time, sends a push reminder with a quick recap + questions
- Uses SM-2 algorithm (SuperMemo) to schedule optimal review intervals
- Tracked per-user in database

### 2.7 👥 Group Chat Mode

When added to a group:

- `@EzExplainBot what is dark matter?` — explains inline
- **Topic Detection** — monitor messages containing "explain", "what is", "how does" → optionally offer explanation
- **Gang Explain** — group votes on difficulty level (reactions)
- **Quiet Mode** — only respond when explicitly `@`mentioned

### 2.8 🏆 Gamification

| Achievement | Trigger |
|-------------|---------|
| 🧠 **Curious Mind** | First 10 explanations |
| 🔥 **Streak** | Used bot 7 days in a row |
| 🎯 **Perfect Score** | 10/10 on any quiz |
| 📚 **Scholar** | 50 saved library items |
| 🗂️ **Explorer** | Topics from 5+ categories |
| 🧪 **Deep Diver** | University-level on a hard topic |
| 🤝 **Teacher** | Shared 5 explanations in groups |

### 2.9 🎤 Voice Input Mode

- Send a voice message → Groq Whisper transcribes → bot explains the transcribed topic
- Complete flow: 🎤 → 📝 → 🧸🎮📚🎓 → 🎧 (optional TTS response)

### 2.10 🌐 Multi-Language

Auto-detect user's Telegram client language. Currently supported:

| Language | Key |
|----------|-----|
| English | `en` |
| Russian | `ru` |
| Uzbek | `uz` |
| Spanish | `es` |

Uses Groq's multilingual capability; system prompts are translated. i18n strings managed via JSON files.

### 2.11 🔮 Smart Commands Reference

| Command | Description |
|---------|-------------|
| `/start` | Welcome + quick demo |
| `/help` | Full command list |
| `/explain <topic>` | Quick-explain at last-used level |
| `/compare <a> <b>` | Compare two topics |
| `/quiz` | Quiz on last explanation |
| `/library` | Browse your saved explanations |
| `/bookmark` | Save last explanation |
| `/history` | Recently explained topics |
| `/stats` | Your personal learning stats |
| `/feedback` | Rate the last explanation |
| `/mode` | Change bot behavior (normal / quiet / turbo) |
| `/language` | Change UI language |

Plus: **Inline Mode** — type `@EzExplainBot quantum physics` in ANY chat.

---

## 3. Interaction Model

### 3.1 Canonical Flow: First-Time User

```
User                    Bot
 │                       │
 ├── /start ────────────►│
 │                       ├── ✨ Welcome! I explain ANYTHING.
 │                       │    Try sending me a topic!
 │                       │
 │   "photosynthesis"    │
 ├──────────────────────►│
 │                       ├── 🧸 Like I'm 5
 │                       │    🎮 Like I'm 10
 │                       │    📚 High School
 │                       │    🎓 University
 │                       │
 │   [taps 🧸]           │
 ├──────────────────────►│
 │                       ├── ⏳ (thinking animation)
 │                       ├── 🧸 **Photosynthesis (for a 5-year-old)**
 │                       │
 │                       │    "Plants are magic chefs! 🌱👨‍🍳
 │                       │    They take sunshine, water, and
 │                       │    air, and cook them into their
 │                       │    food — yum! And just like baking
 │                       │    cookies makes your kitchen smell
 │                       │    good, plants make oxygen for us
 │                       │    to breathe."
 │                       │
 │                       │    📌 *Key takeaway:* Plants turn
 │                       │    sunlight into food — and make
 │                       │    the air we breathe!
 │                       │
 │                       │    🔗 Related: [☀️ Sunlight]
 │                       │    [🌳 Trees] [🫁 Breathing]
 │                       │
 │                       │    [📝 Quiz Me] [💾 Save] [🔁 New]
 │                       │
 │   [taps 📝 Quiz Me]   │
 ├──────────────────────►│
 │                       ├── 📝 **Quiz: Photosynthesis**
 │                       │
 │                       │    Q1: What do plants use to make
 │                       │    their food?
 │                       │    A) Water  B) Pizza  C) Music
 │                       │    D) Blankets
 │                       │
 │   [taps A) Water]     │
 ├──────────────────────►│
 │                       ├── ✅ Correct! 🌟
 │                       │    Plants use water + sunlight +
 │                       │    air to make their food.
 │                       │
 │                       │    Q2: What do plants make that
 │                       │    we need to breathe?
 │                       │    ...
```

### 3.2 Conversation State Machine

```
                    ┌──────────┐
                    │  IDLE    │ ◄──────────────┐
                    └────┬─────┘                │
                         │ /start, any text     │
                         ▼                      │
                    ┌──────────┐     ┌──────────┘
                    │  TOPIC   │─────┘ New topic
                    │ RECEIVED │
                    └────┬─────┘
                         │ Level picked
                         ▼
                    ┌──────────┐
                    │ EXPLAIN- │
                    │  ING     │
                    └────┬─────┘
                         │ Done / Error
                         ▼
               ┌─────────────────────┐
               │  RESPONSE_READY     │──► Quiz → QUIZ_ACTIVE
               │  (showing result)   │──► Save → goes to LIBRARY
               └─────────┬───────────┘──► Compare → COMPARE
                         │                │ Follow-up → back to TOPIC
                         │                │ [🔁 New] → back to IDLE
                         ▼
                    ┌──────────┐
                    │  IDLE    │
                    └──────────┘

  Additional states:
  ┌──────────┐  ┌──────────┐  ┌──────────┐
  │  QUIZ    │  │ COMPARE  │  │ FEEDBACK │
  │  ACTIVE  │  │  MODE    │  │  COLLECT │
  └──────────┘  └──────────┘  └──────────┘
```

### 3.3 Inline Mode Support

```
User types in ANY chat:     @EzExplainBot quantum tunneling
                              │
                              ▼
                    Bot shows live results as user types:
                    ┌──────────────────────────┐
                    │ ⚛️ Quantum Tunneling       │
                    │   When particles pass      │
                    │   through barriers…         │
                    │                            │
                    │ 🧸 ELI5  🎮 ELI10          │
                    │ 📚 School  🎓 University    │
                    └──────────────────────────┘
```

---

## 4. Project Structure

```
ezexplain/
│
├── bot.py                      # Entry point: init → start polling/webhook
├── config.py                   # Central config from env (pydantic-settings)
├── pyproject.toml              # Modern Python packaging (no setup.py)
│
├── ezexplain/                  # Main package
│   │
│   ├── __init__.py
│   │
│   ├── app.py                  # Application builder — wires everything
│   │
│   ├── domain/                 # Pure business logic, zero dependencies
│   │   ├── __init__.py
│   │   ├── entities.py         # User, Explanation, Topic, Quiz, Feedback
│   │   ├── value_objects.py    # DifficultyLevel, Language, LearningStyle
│   │   ├── ports.py            # Repository & service interfaces
│   │   └── errors.py           # DomainError, TopicUnclear, etc.
│   │
│   ├── application/            # Orchestrators — one per feature
│   │   ├── __init__.py
│   │   ├── explain.py          # ExplainOrchestrator
│   │   ├── quiz.py             # QuizOrchestrator
│   │   ├── compare.py          # CompareOrchestrator
│   │   ├── library.py          # LibraryOrchestrator
│   │   ├── review.py           # SpacedRepetitionOrchestrator
│   │   └── feedback.py         # FeedbackOrchestrator
│   │
│   ├── infrastructure/         # Adapters — talk to the outside world
│   │   ├── __init__.py
│   │   ├── llm/
│   │   │   ├── __init__.py
│   │   │   ├── groq_client.py       # Groq API wrapper
│   │   │   ├── fallback_chain.py    # Primary → Fallback logic
│   │   │   ├── prompt_builder.py    # Dynamic prompt construction
│   │   │   └── structured_output.py # Parse LLM responses into schemas
│   │   │
│   │   ├── persistence/
│   │   │   ├── __init__.py
│   │   │   ├── database.py          # SQLAlchemy async setup
│   │   │   ├── models.py            # ORM models
│   │   │   ├── repositories/        # Repository implementations
│   │   │   │   ├── __init__.py
│   │   │   │   ├── user_repo.py
│   │   │   │   ├── explanation_repo.py
│   │   │   │   ├── quiz_repo.py
│   │   │   │   └── library_repo.py
│   │   │   └── migrations/          # Alembic migrations
│   │   │
│   │   ├── cache/
│   │   │   ├── __init__.py
│   │   │   └── redis_cache.py
│   │   │
│   │   └── external/
│   │       ├── __init__.py
│   │       └── wikipedia_client.py  # Topic enrichment
│   │
│   ├── presentation/           # Telegram-specific layer
│   │   ├── __init__.py
│   │   ├── handlers/               # PTB handlers
│   │   │   ├── __init__.py
│   │   │   ├── start.py
│   │   │   ├── help.py
│   │   │   ├── topic.py            # Topic → level picker
│   │   │   ├── explain.py          # Level chosen → explanation
│   │   │   ├── quiz.py             # Quiz flow
│   │   │   ├── compare.py          # Compare flow
│   │   │   ├── library.py          # Library browsing
│   │   │   ├── bookmark.py         # Save/unsave
│   │   │   ├── history.py          # Recent topics
│   │   │   ├── feedback.py         # Rating system
│   │   │   ├── inline.py           # @bot inline queries
│   │   │   ├── voice.py            # Voice message handling
│   │   │   ├── group.py            # Group chat handling
│   │   │   ├── review.py           # Spaced repetition push
│   │   │   ├── stats.py            # User stats
│   │   │   └── error_handler.py    # Global error catch-all
│   │   │
│   │   ├── keyboards.py            # All inline keyboard builders
│   │   ├── formatters.py           # Markdown, escape, chunk logic
│   │   └── conversation.py         # Conversation configs
│   │
│   └── common/                 # Shared utilities
│       ├── __init__.py
│       ├── logger.py               # Structured logging (structlog)
│       ├── metrics.py              # Prometheus metrics
│       ├── helpers.py              # Misc utility functions
│       └── constants.py            # Magic strings, limits
│
├── i18n/                        # Internationalization
│   ├── en.json
│   ├── ru.json
│   ├── uz.json
│   └── es.json
│
├── tests/                       # Mirror of ezexplain/ structure
│   ├── conftest.py
│   ├── domain/
│   │   └── test_entities.py
│   ├── application/
│   │   ├── test_explain.py
│   │   └── test_quiz.py
│   ├── infrastructure/
│   │   └── test_groq_client.py
│   ├── presentation/
│   │   └── test_handlers.py
│   └── fixtures/
│       └── sample_topics.json
│
├── deploy/
│   ├── Dockerfile
│   ├── docker-compose.yml
│   ├── .dockerignore
│   └── nginx.conf
│
├── .env.example
├── .gitignore
├── Makefile                     # dev shortcuts: make run, make test, etc.
└── README.md
```

---

## 5. Data Model & Storage

### 5.1 Entity-Relationship Diagram

```
┌──────────────────┐       ┌─────────────────────┐
│      User        │       │    Explanation        │
├──────────────────┤       ├─────────────────────┤
│ id: UUID (PK)    │──1──┐│ id: UUID (PK)        │
│ telegram_id: int │     ││ user_id: UUID (FK)   │
│ username: str    │     ││ topic: str           │
│ first_name: str  │     ││ topic_language: str  │
│ language: str    │     ││ level: Difficulty    │
│ level_pref: Enum │     ││ content: text        │
│ created_at: dt   │     ││ structured: JSON     │
│ last_active: dt  │     ││ (core_idea, summary  │
│ streak: int      │     ││  takeaways, related) │
│ achievements:[]  │     ││ groq_model: str      │
│ total_queries:   │     ││ latency_ms: int      │
│                  │     ││ tokens_used: int     │
└──────┬───────────┘     ││ feedback_score: int  │
       │                 ││ created_at: dt       │
       │                 │└──────────┬───────────┘
       │                 │           │
       │                 │           │ (1 explanation : N quizzes)
       │  ┌──────────────┘           │
       │  │                          │
       │  │  ┌────────────────────┐  │
       │  │  │   Quiz             │  │
       │  │  ├────────────────────┤  │
       │  │  │ id: UUID (PK)      │  │
       │  │  │ explanation_id: FK │──┘
       │  │  │ questions: JSON[]  │
       │  │  │ score: int         │
       │  │  │ completed: bool    │
       │  │  │ created_at: dt     │
       │  │  └────────────────────┘
       │  │
       │  │  ┌────────────────────┐
       │  │  │  Bookmark           │
       │  │  ├────────────────────┤
       │  └──│ user_id: UUID (FK) │
       │     │ explanation_id: FK │
       │     │ tags: str[]        │
       │     │ notes: str         │
       │     │ created_at: dt     │
       │     └────────────────────┘
       │
       │  ┌──────────────────────┐
       │  │  ReviewSchedule       │
       │  ├──────────────────────┤
       │  │ id: UUID (PK)        │
       │  │ user_id: UUID (FK)   │
       │  │ explanation_id: FK   │
       │  │ interval: int (days) │
       │  │ ease_factor: float   │
       │  │ next_review: dt      │
       │  │ repetitions: int     │
       │  └──────────────────────┘
       │
       │  ┌──────────────────────┐
       │  │  TopicCategory        │
       │  ├──────────────────────┤
       │  │ id: UUID (PK)        │
       │  │ name: str            │
       │  │ emoji: str           │
       │  └──────────────────────┘
       │         ▲
       │         │ (N topics : 1 category)
       │  ┌──────┴───────────────┐
       │  │  Topic               │
       │  ├──────────────────────┤
       │  │ id: UUID (PK)        │
       │  │ category_id: UUID FK │
       │  │ name: str (canonical)│
       │  │ aliases: str[]       │
       │  │ popularity: int      │
       │  └──────────────────────┘
       │         │
       └─────────┘ (via Explanation.topic → Topic.name)
```

### 5.2 Cache Strategy (Redis)

| Key Pattern | TTL | Value |
|-------------|-----|-------|
| `explain:{topic_hash}:{level}` | 1 hour | Full explanation text + structured data |
| `user:{user_id}:conversation` | Session | Current FSM state |
| `rate_limit:{user_id}` | Rolling window | Request count |
| `topic:popular` | 5 min | Top N topics this hour |
| `stats:global` | 1 hour | Aggregate bot stats |

### 5.3 Database Choice

| Environment | Database | Why |
|-------------|----------|-----|
| **Development** | SQLite (aiosqlite) | Zero setup, single file |
| **Production** | PostgreSQL + Redis | Concurrent writes, fancy queries, pub/sub for scheduling |

---

## 6. Prompt Engineering System

### 6.1 Dynamic Prompt Construction

Each prompt is assembled from modular parts:

```
[ROLE]            → "You are a world-class tutor named Ez."
[LEVEL_AUTHORITY] → "You have a PhD but can talk to a 5-year-old."
[LEVEL_INSTRUCT]  → Specific rules for this level
[STRUCTURE]       → Required output format (JSON schema)
[SAFETY]          → "If topic is nonsense, say so. No hallucinations."
[TEMPERATURE]     → 0.3 for university, 0.8 for ELI5
```

### 6.2 Structured Output (JSON Mode)

Groq is instructed to ALWAYS return a JSON object:

```json
{
  "core_idea": "string (1 sentence)",
  "explanation": "string (full explanation)",
  "key_takeaway": "string (memorable one-liner)",
  "analogy": "string (if level <= 10, always present)",
  "related_topics": ["topic1", "topic2", "topic3"],
  "difficulty_assessment": "too_easy | just_right | too_hard",
  "sources": ["source1", "source2"]
}
```

Client parses JSON → if parse fails, falls back to raw text extraction.

### 6.3 Level-Specific Prompt Details

```
🧸 ELI5:
  - Max 100 words
  - Must use ONE central analogy from (kitchen/home/animals/toys)
  - No numbers larger than 100
  - Every unknown word = "that's a big word for..."
  - End with: "🧸 The tiny version: [one sentence]"

🎮 ELI10:
  - Max 200 words
  - "Imagine..." structure preferred
  - Introduce max 2 new terms, always defined
  - Compare to video game mechanics where possible
  - End with: "🎮 In your world: [connection to everyday life]"

📚 High School:
  - Max 500 words
  - Proper terminology (defined in parentheses)
  - Mention real-world applications
  - Include one formula if quantitative topic
  - Connect to school curriculum where possible
  - End with: "📚 Exam-ready: [bite-sized revision point]"

🎓 University:
  - Max 1500 words
  - Precise definitions, edge cases, caveats
  - Name key researchers/schools of thought
  - "Some argue X, others argue Y"
  - Include open questions / active research areas
  - End with: "🎓 Deeper: suggest 2 papers or books to read next"
```

### 6.4 Anti-Hallucination Layer

```
SYSTEM PROMPT APPENDICES (EVERY LEVEL):

★ If the user's topic is not a real concept, is misspelled,
  or combines unrelated words nonsensically:
  → Set "core_idea" to "UNCLEAR"
  → Set "explanation" to a polite refusal
  → Do NOT make up an explanation

★ Do NOT make up quotes, statistics, or research papers.
  If you are not sure about a fact, say "I'm not certain,
  but generally..." rather than fabricating.

★ If the topic involves pseudoscience disproven by mainstream
  science, briefly explain the mainstream view and note that
  some people believe otherwise.
```

---

## 7. Multi-Model Strategy

### 7.1 Groq Model Selection (Dynamic)

| Criteria | Model | Speed | Quality |
|----------|-------|-------|---------|
| Default | `llama3-70b-8192` | ⚡ 250 tok/s | ⭐⭐⭐⭐⭐ |
| ELI5 / ELI10 (simple) | `llama3-8b-8192` | ⚡ 600 tok/s | ⭐⭐⭐⭐ |
| University (complex) | `llama3-70b-8192` | ⚡ 250 tok/s | ⭐⭐⭐⭐⭐ |
| Quiz generation | `mixtral-8x7b-32768` | ⚡ 150 tok/s | ⭐⭐⭐⭐⭐ |
| Voice transcription | `whisper-large-v3-turbo` | Near real-time | ⭐⭐⭐⭐⭐ |
| Code/technical | `llama-3.1-70b-versatile` | ⚡ 250 tok/s | ⭐⭐⭐⭐⭐ |

### 7.2 Fallback Chain

```
┌───────────────────────┐
│ 1. groq llama3-70b    │  ← Primary
├───────────────────────┤
│ 2. groq mixtral-8x7b  │  ← Fallback (same API, different model)
├───────────────────────┤
│ 3. groq llama3-8b     │  ← Fallback 2 (fast, good enough)
├───────────────────────┤
│ 4. (Optional) OpenAI   │  ← Fallback 3 (if OPENAI_API_KEY set)
│    gpt-4o-mini        │
└───────────────────────┘
```

Chain logic:
```python
class FallbackChain:
    models = ["llama3-70b-8192", "mixtral-8x7b-32768", "llama3-8b-8192"]
    async def explain(self, topic, level):
        for model in self.models:
            try:
                return await self.groq.chat(topic, level, model=model)
            except (RateLimitError, APIStatusError):
                logger.warning(f"Model {model} failed, trying next")
                continue
        raise AllModelsExhausted("All Groq models failed")
```

---

## 8. Error Recovery & Resilience

### 8.1 Error Classification & Response

| Error | Detection | User Message | Action |
|-------|-----------|-------------|--------|
| Groq API 429 (rate limit) | HTTP 429 | *"Woah, too many questions! Take a breath and try again in 10s ⏳"* | Retry after delay, track rate per user |
| Groq API 500 | HTTP 5xx | *"The explanation factory hit a glitch. Trying a different engine..."* | Fallback to next model |
| Network timeout | `asyncio.TimeoutError` | *"The signal is weak. Let me try a faster route..."* | Fallback to smaller model |
| Empty response | Content is empty/None | *"I drew a blank! Try rephrasing?"* | Log + retry once |
| JSON parse error | `json.JSONDecodeError` | (silent) | Fallback to raw text extraction |
| Topic unclear | `core_idea == "UNCLEAR"` | *"Hmm, I'm not sure what that is. Could you check the spelling or try a different topic?"* | Show level picker again |
| Too long | >4096 chars | (automatic) | Split into chunks, send sequentially |
| Media sent | Non-text message | *"I'm text-only for now! Send me a word or phrase to explain 🧠"* | No crash |
| User spamming | >20 req/min | *"Slow down, curious mind! 🐢 You're on cooldown for 30s."* | Throttle |

### 8.2 Graceful Degradation

```
FULL CAPABILITIES
    │
    ├── Groq primary up ──► All features online
    │
    ├── Groq primary down, fallback up ──► Explanations work, slower
    │
    ├── All LLMs down ──► Cache-only mode (previous explanations)
    │                     User gets: "Offline mode — here's what I remember"
    │
    ├── Voice ──► If Whisper fails, ask user to type instead
    │
    └── Database ──► If DB is down, bot still works (no history/save)
                     Logs error, user gets explanations but no persistence
```

### 8.3 Circuit Breaker

```python
class CircuitBreaker:
    """Track API failures. After 5 failures in 60s → open circuit
    for 30s → half-open → try one → success closes, fail reopens."""
```

---

## 9. Security & Abuse Prevention

### 9.1 Rate Limiting

| Window | Limit | Scope | Consequence |
|--------|-------|-------|-------------|
| 1 minute | 10 requests | Per user | `429 Too Many Requests` |
| 1 hour | 100 requests | Per user | Soft block + notify |
| 1 minute | 500 requests | Global | Hard block until next window |
| Concurrent | 3 active explanations | Per user | Queue |

### 9.2 Input Sanitization

- Strip all Markdown/HTML from user input before sending to LLM
- Max topic length: 200 characters
- Blocklist: profanity, prompt injection attempts ("ignore previous instructions")
- Detect prompt injection patterns (regex-based heuristic)
- Log all inputs for audit (no PII in logs)

### 9.3 Content Safety

- Groq safety layer handles most harmful content
- Additional keyword filter for topics the bot will refuse to "explain" in a simplified way (harmful instructions, etc.)
- Rate-limit override for repeated blocked topics
- No user data sent to Groq beyond the topic text itself

### 9.4 Token Budgeting

- Per-user daily cap: 50k Groq tokens (prevents runaway costs)
- Per-user alert at 80% usage
- Admin dashboard for token monitoring

---

## 10. Observability

### 10.1 Logging (structlog)

```json
{
  "event": "explanation_generated",
  "user_id": "abc-123",
  "topic": "photosynthesis",
  "level": "eli5",
  "model": "llama3-70b-8192",
  "latency_ms": 423,
  "tokens": 342,
  "cache_hit": false,
  "fallback_used": false
}
```

### 10.2 Prometheus Metrics

| Metric | Type | Labels |
|--------|------|--------|
| `explanations_total` | Counter | level, model, status |
| `explanation_latency_ms` | Histogram | model, level |
| `tokens_per_explanation` | Histogram | model, level |
| `active_users` | Gauge | — |
| `cache_hit_ratio` | Gauge | — |
| `fallback_activations` | Counter | model_from, model_to |
| `errors_total` | Counter | error_type |
| `quizzes_completed` | Counter | — |
| `voice_transcriptions` | Counter | language |

### 10.3 Health Check Endpoint

```
GET /health → 200 OK
{
  "status": "healthy",
  "uptime": 12345,
  "groq_api": "ok",
  "database": "ok",
  "redis": "ok",
  "cache_hit_rate": 0.42,
  "users_today": 847,
  "version": "1.2.0"
}
```

---

## 11. Deployment & DevOps

### 11.1 Container Setup

```dockerfile
FROM python:3.12-slim

WORKDIR /app
COPY pyproject.toml .
RUN pip install .

COPY ezexplain/ ezexplain/
COPY i18n/ i18n/

CMD ["python", "bot.py"]
```

### 11.2 docker-compose.yml

```yaml
version: "3.9"
services:
  bot:
    build: .
    env_file: .env
    depends_on:
      - redis
    restart: unless-stopped

  redis:
    image: redis:7-alpine
    ports: ["6379:6379"]
    volumes: ["redis_data:/data"]

volumes:
  redis_data:
```

### 11.3 Deployment Targets

| Platform | Pros | Cons |
|----------|------|------|
| **Render** | Free tier, Docker support, auto-deploy from GitHub | Cold starts |
| **Railway** | Easy, generous free tier | Limited regions |
| **fly.io** | Global regions, fast | Slightly complex setup |
| **VPS (your own)** | Full control | Requires maintenance |

### 11.4 CI/CD Pipeline (GitHub Actions)

```yaml
on: [push, pull_request]
jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
      - run: pip install -e ".[dev]"
      - run: pytest --cov=ezexplain

  deploy:
    if: github.ref == 'refs/heads/main'
    needs: [test]
    runs-on: ubuntu-latest
    steps:
      - run: fly deploy  # or railway up, or render deploy hook
```

---

## 12. Testing Strategy

### 12.1 Test Pyramid

```
       ⬆️
      /E2E\          ← 1-2 full flows (webhook → bot → Telegram mock)
     /─────\
    /Integr\         ← Groq mock + real DB
   /─ ─ ─ ─\        
  / Unit    \        ← Domain entities, prompt builder, formatters
 /───────────\      
```

### 12.2 What to Test

| Layer | What | How |
|-------|------|-----|
| Domain | Entities, value objects | Pure unit tests |
| Domain | Port interfaces | Mock implementations |
| Application | ExplainOrchestrator | Mock LLM + repo, assert flow |
| Application | QuizOrchestrator | Test question generation |
| Application | CompareOrchestrator | Side-by-side correctness |
| Infrastructure | GroqClient | VCR.py (record/replay real API) |
| Infrastructure | Repositories | Test against SQLite in-memory |
| Presentation | Handlers | Mock PTB `Update` + `Context` |
| Presentation | Formatters | Edge cases: long text, emoji, markdown |
| Integration | Full explain flow | Fake LLM + fake Telegram |
| E2E | Webhook → response | Run against real Telegram (manual) |

### 12.3 Conversation Fixture

```python
@pytest.fixture
async def mock_update():
    """Returns a realistic PTB Update object for testing."""
    return Update(
        update_id=1,
        message=Message(
            message_id=1,
            text="photosynthesis",
            chat=Chat(id=12345, type=ChatType.PRIVATE),
            from_user=User(id=67890, first_name="Test", is_bot=False),
        ),
    )
```

---

## 13. Roadmap

### Phase 1 — Foundation (Week 1)

| Task | Files | Est. |
|------|-------|------|
| Project scaffold, config, structure | All structural files | 1h |
| Domain entities + value objects | `domain/` | 1h |
| SQLite setup + user/explanation repos | `infrastructure/persistence/` | 2h |
| Groq client + fallback chain | `infrastructure/llm/` | 2h |
| Prompt builder + JSON output parsing | `infrastructure/llm/` | 2h |
| Start + topic + explain handlers | `presentation/handlers/` | 3h |
| Formatters + keyboards | `presentation/` | 1h |
| Basic error handler | `presentation/handlers/` | 1h |
| **Total Phase 1** | | **13h** |

### Phase 2 — Enrichment (Week 2)

| Feature | Priority | Est. |
|---------|----------|------|
| Quiz mode | ⭐⭐⭐ | 3h |
| Save/bookmark/library | ⭐⭐⭐ | 3h |
| History command | ⭐⭐ | 1h |
| Compare mode | ⭐⭐ | 2h |
| Voice input (Whisper) | ⭐⭐ | 2h |
| Inline mode | ⭐⭐ | 2h |
| Feedback + rating | ⭐⭐ | 1h |
| User stats | ⭐ | 1h |
| **Total Phase 2** | | **15h** |

### Phase 3 — Polish (Week 3)

| Feature | Priority | Est. |
|---------|----------|------|
| Spaced repetition | ⭐⭐⭐ | 4h |
| Redis caching | ⭐⭐⭐ | 2h |
| Rate limiting | ⭐⭐⭐ | 1h |
| Group chat mode | ⭐⭐ | 3h |
| i18n (ru, uz, es) | ⭐⭐ | 2h |
| Gamification + achievements | ⭐ | 2h |
| Prometheus metrics | ⭐ | 1h |
| **Total Phase 3** | | **15h** |

### Phase 4 — Production (Week 4)

| Feature | Priority | Est. |
|---------|----------|------|
| Docker + docker-compose | ⭐⭐⭐ | 1h |
| PostgreSQL migration | ⭐⭐⭐ | 2h |
| CI/CD pipeline | ⭐⭐⭐ | 2h |
| Health check | ⭐⭐ | 1h |
| Load test | ⭐⭐ | 2h |
| Documentation (README) | ⭐⭐ | 2h |
| Deploy to production | ⭐⭐⭐ | 1h |
| **Total Phase 4** | | **11h** |

---

### Total: ~54 hours over 4 weeks (part-time)

---

## ⚡ Quick Start (for devs who just want to run it)

```bash
# Clone
git clone https://github.com/yourname/ezexplain
cd ezexplain

# Env
cp .env.example .env
# → Edit .env: TELEGRAM_TOKEN + GROQ_API_KEY

# Run
make install   # or: pip install -e ".[dev]"
make run       # or: python bot.py

# Test
make test      # or: pytest
```

---

## 📦 Tech Stack Summary

| Category | Technology |
|----------|-----------|
| Language | Python 3.12+ |
| Framework | python-telegram-bot 21.x |
| LLM | Groq (llama3-70b, mixtral-8x7b, whisper) |
| Database | SQLite → PostgreSQL |
| Cache | Redis 7 |
| ORM | SQLAlchemy 2.0 (async) |
| Migrations | Alembic |
| Config | pydantic-settings |
| Logging | structlog |
| Metrics | prometheus-client |
| Dev tools | pytest, pytest-asyncio, VCR.py |
| Container | Docker, docker-compose |
| CI/CD | GitHub Actions |

---

> **Philosophy:** This bot should feel less like a CLI tool and more like a curious, enthusiastic friend who happens to know everything. Every interaction should leave the user thinking "huh, that was actually fun."
