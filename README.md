# 🤖 EzExplain Bot

[![Python](https://img.shields.io/badge/python-3.12+-blue.svg)]()
[![License](https://img.shields.io/badge/license-MIT-green.svg)]()

**Telegram bot that explains any topic at any difficulty level using Groq AI.**  
Chat with it: [@ezzexbot](https://t.me/ezzexbot)

---

## Features

- **🧒 4 difficulty levels** — ELI5, ELI10, High School, University
- **🗣️ Voice support** — Speak your topic, bot transcribes and explains
- **📝 Quizzes** — Test your understanding after an explanation
- **🔍 Compare mode** — Compare any two topics side-by-side
- **📚 Library** — Save and browse your favorite explanations
- **💬 Inline mode** — Use `@ezzexbot` in any chat
- **🌍 Multi-language** — English, Russian, Uzbek, Spanish
- **📊 Stats** — Track your learning progress

## Commands

| Command | Description |
|---|---|
| `/start` | Welcome message |
| `/explain <topic>` | Get an explanation |
| `/quiz` | Take a quiz on the last topic |
| `/compare <a> vs <b>` | Compare two topics |
| `/library` | Browse saved explanations |
| `/history` | Recent topics |
| `/stats` | Your usage statistics |
| `/feedback` | Rate the last explanation |
| `/language` | Change language |
| `/help` | Show this help |

## Quick Start

```bash
# Clone
git clone https://github.com/IQ601/ezExplain-bot.git
cd ezExplain-bot

# Set up
python -m venv .venv
.venv\Scripts\activate         # Windows
# source .venv/bin/activate    # Linux/Mac

# Install
pip install -e ".[dev]"

# Configure
copy .env.example .env         # Windows
# cp .env.example .env         # Linux/Mac
# Edit .env — add your TELEGRAM_TOKEN and GROQ_API_KEY

# Run
python bot.py
```

Or just double-click `run.bat` on Windows — it handles everything automatically.

## Tech Stack

- **[python-telegram-bot](https://github.com/python-telegram-bot/python-telegram-bot)** — Telegram Bot API framework
- **[Groq](https://groq.com)** — Fast LLM inference (free tier works great)
- **[aiosqlite](https://github.com/omnilib/aiosqlite)** — Async SQLite storage (zero setup)
- **[Pydantic](https://docs.pydantic.dev/)** — Configuration management
- **[structlog](https://www.structlog.org/)** — Structured logging

## License

MIT
