# AI Business Analyst Agent

Multi-agent business analysis powered by **CrewAI**, **Google Gemini**, and **Streamlit**.

![Python](https://img.shields.io/badge/Python-3.10+-blue)
![CrewAI](https://img.shields.io/badge/CrewAI-0.86.0-green)
![Gemini](https://img.shields.io/badge/Gemini-Flash--Lite-orange)

## Features

- Chat-first Streamlit UI (Chat + Reports)
- Quick and Full analysis modes with selectable periods
- Multi-agent crew: stock data, web research, financials, competitors, report writer
- SQLite persistence for reports and logs
- Password gate for free-tier API protection
- PDF attach + PDF report download

## Quick Start

From the **repository root** (`Business_Analyzer_Agent`):

```bash
# Create / activate virtual environment (repo root)
python -m venv venv

# Windows
.\venv\Scripts\activate

# macOS/Linux
source venv/bin/activate

# Install dependencies
pip install -r application/requirements.txt
```

### Configure secrets

Create a `.env` file in the **repo root** (next to `application/`):

```env
GOOGLE_API_KEY=your_google_api_key_here
SERPER_API_KEY=your_serper_api_key_here
APP_PASSWORD=choose-a-strong-password

# Optional: cloud volume path for SQLite
# DB_PATH=/data/business_analyst.db
```

Or use Streamlit secrets — see `.streamlit/secrets.toml.example`.

### Run the app

```bash
# From repo root — reactivate after the venv move if needed
deactivate   # if an old shell still points at Assignment-Project---Subhan
.\venv\Scripts\activate

cd application
streamlit run app.py

# Equivalent (always works even if .exe wrappers break):
python -m streamlit run app.py

# or
python run.py
```

Open `http://localhost:8501` and unlock with `APP_PASSWORD`.

## Project structure

```text
Business_Analyzer_Agent/
├── .env                          # secrets (not committed)
├── venv/                         # virtualenv at repo root
└── application/                  # app + deploy root
    ├── app.py                    # Streamlit UI
    ├── run.py                    # launcher
    ├── config.py                 # env, LLM, DB_PATH, APP_PASSWORD
    ├── requirements.txt
    ├── README.md
    ├── .streamlit/
    │   └── secrets.toml.example
    ├── agents/                   # tool + reasoning agents
    ├── chat/                     # intent router + chat replies
    ├── crew/                     # tasks + orchestration
    ├── database/                 # SQLite manager
    ├── models/                   # Pydantic validation
    ├── tools/                    # yfinance, PDF, text tools
    ├── utils/                    # PDF export helpers
    ├── scripts/                  # CLI utilities
    │   ├── view_database.py
    │   └── generate_technical_report.py
    ├── docs/                     # schema + technical report
    └── data/                     # SQLite DB (gitignored)
```

## Scripts

```bash
cd application

# Inspect stored queries / reports
python scripts/view_database.py

# Regenerate Word technical report into docs/
python scripts/generate_technical_report.py
```

## Architecture

```text
Streamlit (app.py)
    → ChatRouter (analyze | followup | chat)
    → BusinessAnalystCrew
         Stock Data ∥ Web Search
         Financial Analyst ∥ Competitor Analyst
         Report Writer
    → SQLite (data/business_analyst.db)
```

### Agents

| Type | Agent | Role |
|------|--------|------|
| Tool | Stock Data | yfinance prices + fundamentals |
| Tool | Web Search | Serper competitors + news |
| Reasoning | Financial Analyst | valuation / health |
| Reasoning | Competitor Analyst | competitive landscape |
| Reasoning | Report Writer | final markdown report |

## Deploy notes (free tier)

- Set `APP_PASSWORD` so strangers cannot burn your Gemini/Serper quota.
- Prefer **Quick Analysis** on free API limits.
- For durable SQLite on Railway/Render/Fly: mount a volume and set `DB_PATH=/data/business_analyst.db`.
- Streamlit Community Cloud has no persistent disk — use `DB_PATH` only if you add an external DB later, or accept ephemeral storage.

## Troubleshooting

| Issue | Fix |
|-------|-----|
| API key not set | Put `.env` in repo root or configure Streamlit secrets |
| Incorrect password | Match `APP_PASSWORD` in `.env` / secrets |
| Rate limit / 429 | Wait and retry; use Quick Analysis + Flash-Lite |
| No ticker data | Check symbol; some tickers are unavailable on yfinance |

## License

MIT
