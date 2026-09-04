"""
Configuration settings for the Business Analyst AI Agent
"""
import os
from pathlib import Path
from dotenv import load_dotenv

# Load .env from the project folder and the parent workspace folder
_HERE = Path(__file__).resolve().parent
for _env_path in (_HERE / ".env", _HERE.parent / ".env"):
    if _env_path.exists():
        load_dotenv(_env_path, override=False)

# Stop CrewAI from prompting for OpenAI tracing / falling back to OpenAI
os.environ.setdefault("CREWAI_TRACING_ENABLED", "false")
os.environ.setdefault("OTEL_SDK_DISABLED", "true")


class Config:
    """Application configuration."""

    # API Keys
    GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY")
    SERPER_API_KEY = os.getenv("SERPER_API_KEY")
    TAVILY_API_KEY = os.getenv("TAVILY_API_KEY")

    # App access (set APP_PASSWORD for deploy / free-tier protection)
    APP_PASSWORD = os.getenv("APP_PASSWORD", "").strip()

    # LLM Settings (Google Gemini via CrewAI / LiteLLM)
    # Flash-Lite: ~15 RPM on free tier vs 5 RPM on gemini-3.6-flash
    LLM_MODEL = os.getenv("LLM_MODEL", "gemini/gemini-3.5-flash-lite")
    LLM_TEMPERATURE_TOOL = 0.1  # Low for tool agents
    LLM_TEMPERATURE_REASONING = 0.5  # Medium for reasoning
    LLM_TEMPERATURE_CREATIVE = 0.7  # Higher for report writing

    # Analysis Settings
    DEFAULT_PERIOD = "1y"
    MAX_COMPETITORS = 7
    MAX_NEWS_ITEMS = 10

    # Report Settings
    REPORT_MIN_WORDS = 800
    REPORT_MAX_WORDS = 1200

    # Crew Settings
    VERBOSE_MODE = True
    MAX_ITERATIONS = 10

    # SQLite path — set DB_PATH=/data/business_analyst.db on hosts with a volume
    _DEFAULT_DB = str((_HERE / "data" / "business_analyst.db").resolve())

    @classmethod
    def get_db_path(cls) -> str:
        """Resolved SQLite path; creates parent directory if needed."""
        raw = (os.getenv("DB_PATH") or cls._DEFAULT_DB).strip()
        path = Path(raw).expanduser()
        if not path.is_absolute():
            path = (_HERE / path).resolve()
        path.parent.mkdir(parents=True, exist_ok=True)
        return str(path)

    @classmethod
    def get_app_password(cls) -> str:
        """Password from env, or Streamlit secrets when available."""
        pwd = (os.getenv("APP_PASSWORD") or cls.APP_PASSWORD or "").strip()
        if pwd:
            return pwd
        try:
            import streamlit as st

            if hasattr(st, "secrets") and "APP_PASSWORD" in st.secrets:
                return str(st.secrets["APP_PASSWORD"]).strip()
        except Exception:
            pass
        return ""

    @classmethod
    def apply_runtime_env(cls) -> None:
        """Expose Gemini keys the way CrewAI and LiteLLM expect them."""
        # Refresh from environment (covers Streamlit secrets injected as env)
        cls.GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY")
        cls.SERPER_API_KEY = os.getenv("SERPER_API_KEY")
        cls.APP_PASSWORD = os.getenv("APP_PASSWORD", cls.APP_PASSWORD or "").strip()
        try:
            import streamlit as st

            if hasattr(st, "secrets"):
                if not cls.GOOGLE_API_KEY and "GOOGLE_API_KEY" in st.secrets:
                    cls.GOOGLE_API_KEY = str(st.secrets["GOOGLE_API_KEY"]).strip()
                if not cls.SERPER_API_KEY and "SERPER_API_KEY" in st.secrets:
                    cls.SERPER_API_KEY = str(st.secrets["SERPER_API_KEY"]).strip()
                if not cls.APP_PASSWORD and "APP_PASSWORD" in st.secrets:
                    cls.APP_PASSWORD = str(st.secrets["APP_PASSWORD"]).strip()
                if "DB_PATH" in st.secrets and not os.getenv("DB_PATH"):
                    os.environ["DB_PATH"] = str(st.secrets["DB_PATH"]).strip()
        except Exception:
            pass

        if cls.GOOGLE_API_KEY:
            os.environ["GOOGLE_API_KEY"] = cls.GOOGLE_API_KEY
            os.environ["GEMINI_API_KEY"] = cls.GOOGLE_API_KEY
        if cls.SERPER_API_KEY:
            os.environ["SERPER_API_KEY"] = cls.SERPER_API_KEY
        os.environ["MODEL"] = cls.LLM_MODEL
        os.environ["CREWAI_TRACING_ENABLED"] = "false"

    @classmethod
    def validate(cls):
        """Validate required configuration."""
        errors = []

        if not cls.GOOGLE_API_KEY:
            errors.append("GOOGLE_API_KEY is not set (needed for Gemini)")

        if not cls.SERPER_API_KEY:
            errors.append("SERPER_API_KEY is not set (needed for web search)")

        return len(errors) == 0, errors


def get_llm(temperature: float = 0.5):
    """
    Build a CrewAI LLM pointed at Google Gemini.

    Passing api_key on the LLM (and llm= on each agent) prevents
    CrewAI from defaulting to OpenAI for reasoning or tool calls.
    Crew.function_calling_llm must not receive a GeminiCompletion object.
    """
    from crewai import LLM

    Config.apply_runtime_env()

    if not Config.GOOGLE_API_KEY:
        raise ValueError(
            "GOOGLE_API_KEY is not set. Get a free key at https://aistudio.google.com/apikey"
        )

    return LLM(
        model=Config.LLM_MODEL,
        api_key=Config.GOOGLE_API_KEY,
        temperature=temperature,
    )


# Validate on import
def check_config():
    """Check and display configuration status."""
    is_valid, errors = Config.validate()

    if not is_valid:
        print("⚠️  Configuration Issues:")
        for error in errors:
            print(f"   - {error}")
        print("\nPlease set the required environment variables.")
    else:
        print("✅ Configuration validated successfully")

    return is_valid
