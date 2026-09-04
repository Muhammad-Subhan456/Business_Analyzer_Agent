"""
AI Business Analyst — chat-first Streamlit app.
Navigation: Chat | Reports. Analysis runs inside the chat.
"""
from __future__ import annotations

import os
import re
import signal
import sys
import tempfile
import uuid
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv

_here = Path(__file__).resolve().parent
for _env_path in (_here / ".env", _here.parent / ".env"):
    if _env_path.exists():
        load_dotenv(_env_path, override=False)

if sys.platform == "win32":
    for sig_name, sig_value in {
        "SIGHUP": 1, "SIGQUIT": 3, "SIGTSTP": 20, "SIGCONT": 18,
        "SIGUSR1": 10, "SIGUSR2": 12, "SIGWINCH": 28, "SIGALRM": 14,
        "SIGCHLD": 17, "SIGPIPE": 13,
    }.items():
        if not hasattr(signal, sig_name):
            setattr(signal, sig_name, sig_value)

os.environ["CREWAI_TRACING_ENABLED"] = "false"
os.environ.setdefault("OTEL_SDK_DISABLED", "true")

import streamlit as st

from chat.router import ChatRouter
from config import Config
from utils.pdf_export import markdown_to_pdf

st.set_page_config(
    page_title="Business Analyzer",
    page_icon="BA",
    layout="wide",
    initial_sidebar_state="expanded",
)

PERIOD_LABELS = {
    "3mo": "3 Months",
    "6mo": "6 Months",
    "1y": "1 Year",
    "3y": "3 Years",
    "5y": "5 Years",
}
PERIOD_VALUES = list(PERIOD_LABELS.keys())

WORKFLOW_STAGES = [
    ("prepare", "Preparing analysis"),
    ("data", "Collecting company and market data"),
    ("analysis", "Running financial and competitor analysis"),
    ("report", "Writing final report"),
]

APP_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Sans:ital,opsz,wght@0,9..40,400;0,9..40,500;0,9..40,600;0,9..40,700&display=swap');

:root {
    --bg: #0B0E14;
    --surface: #141820;
    --surface-2: #1A1F2B;
    --border: #2A3142;
    --accent: #2DD4BF;
    --text: #F1F5F9;
    --muted: #94A3B8;
    --dim: #64748B;
}

html, body, [class*="css"] { font-family: 'DM Sans', sans-serif; }
.stApp { background: var(--bg); color: var(--text); }
.main .block-container { padding: 1.5rem 2rem 4rem; max-width: 920px; }

#MainMenu { visibility: hidden; }
footer { visibility: hidden; }
header[data-testid="stHeader"] { background: transparent !important; }
[data-testid="collapsedControl"] { color: var(--accent) !important; visibility: visible !important; }

[data-testid="stSidebar"] {
    background: var(--surface) !important;
    border-right: 1px solid var(--border);
}
[data-testid="stSidebar"] .block-container { padding-top: 1.25rem; }

.brand-row { display: flex; align-items: center; gap: 12px; margin-bottom: 1.25rem; }
.brand-mark {
    width: 36px; height: 36px; border-radius: 9px;
    background: var(--accent); color: #041016;
    display: flex; align-items: center; justify-content: center;
    font-weight: 700; font-size: 0.85rem;
}
.brand-name { margin: 0; font-size: 1rem; font-weight: 700; color: var(--text); }
.brand-sub { margin: 0; font-size: 0.72rem; color: var(--dim); }

.config-box {
    background: var(--surface-2); border: 1px solid var(--border);
    border-radius: 12px; padding: 12px; margin-bottom: 0.85rem;
}
.config-box p { margin: 0 0 6px; font-size: 0.78rem; color: var(--muted); }
.api-line { font-size: 0.8rem; color: var(--muted); margin: 0.75rem 0; }
.api-line strong { color: var(--accent); }

div[data-testid="stSidebar"] div[role="radiogroup"] label {
    background: transparent !important; border-radius: 8px !important;
    padding: 8px 10px !important; color: var(--muted) !important;
}
div[data-testid="stSidebar"] div[role="radiogroup"] label:has(input:checked) {
    background: var(--surface-2) !important; color: var(--text) !important;
}

.chat-hero { text-align: center; padding: 2rem 1rem 1.25rem; }
.chat-hero h1 { font-size: 1.55rem; margin: 0 0 0.4rem; color: var(--text); font-weight: 700; }
.chat-hero p { color: var(--muted); margin: 0; font-size: 0.92rem; }
.hero-rule { width: 40px; height: 3px; background: var(--accent); margin: 0.85rem auto 0; border-radius: 2px; }

.analysis-card {
    background: var(--surface); border: 1px solid var(--border);
    border-radius: 12px; padding: 14px 16px; margin: 0.35rem 0 0.75rem;
}
.analysis-card h4 { margin: 0 0 8px; font-size: 0.9rem; color: var(--text); }
.meta-grid { display: grid; grid-template-columns: 110px 1fr; gap: 4px 10px; font-size: 0.85rem; }
.meta-grid .k { color: var(--dim); }
.meta-grid .v { color: var(--text); font-weight: 600; }

.stage { display: flex; gap: 10px; align-items: flex-start; padding: 6px 0; font-size: 0.85rem; color: var(--muted); }
.stage.done { color: var(--accent); }
.stage.run { color: var(--text); font-weight: 600; }
.stage.fail { color: #f87171; }
.stage-dot {
    width: 18px; height: 18px; border-radius: 50%; border: 1.5px solid var(--border);
    display: flex; align-items: center; justify-content: center; font-size: 0.65rem; flex-shrink: 0;
}
.stage.done .stage-dot { border-color: var(--accent); background: rgba(45,212,191,0.15); }
.stage.run .stage-dot { border-color: var(--accent); }

.result-card {
    background: var(--surface); border: 1px solid var(--border);
    border-radius: 12px; padding: 14px 16px; margin: 0.35rem 0;
}
.disclaimer { text-align: center; color: var(--dim); font-size: 0.72rem; margin-top: 1rem; }

.stSelectbox > div > div, .stTextInput > div > div > input {
    background: var(--surface-2) !important; border: 1px solid var(--border) !important;
    border-radius: 10px !important; color: var(--text) !important;
}
[data-testid="stChatInput"] > div {
    background: var(--surface) !important; border: 1px solid var(--border) !important;
    border-radius: 12px !important;
}
.stDownloadButton > button, .stButton > button {
    border-radius: 10px !important; font-weight: 600 !important;
}
</style>
"""


def inject_css():
    st.markdown(APP_CSS, unsafe_allow_html=True)


def init_session():
    defaults = {
        "messages": [],
        "report": None,
        "ticker": None,
        "timestamp": None,
        "analysis_type_label": None,
        "period_label": None,
        "pdf_content": None,
        "pdf_filename": None,
        "session_id": str(uuid.uuid4()),
        "analysis_type": "Quick Analysis",
        "period": "1y",
        "analysis_running": False,
        "crew_instance": None,
        "router": None,
        "nav_page": "Chat",
        "last_report_id": None,
        "workflow_stages": {},
        "pending_prompt": None,
        "authenticated": False,
    }
    for key, val in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = val


def check_api_keys() -> tuple[bool, list[str]]:
    Config.apply_runtime_env()
    missing = []
    if not Config.GOOGLE_API_KEY:
        missing.append("GOOGLE_API_KEY")
    if not Config.SERPER_API_KEY:
        missing.append("SERPER_API_KEY")
    return len(missing) == 0, missing


def require_password() -> bool:
    """
    Gate the app behind APP_PASSWORD (env or Streamlit secrets).
    Returns True when the user may proceed.
    """
    Config.apply_runtime_env()
    expected = Config.get_app_password()

    if not expected:
        # Local/dev without a password — warn but allow
        return True

    if st.session_state.get("authenticated"):
        return True

    st.markdown(
        """
        <div class="chat-hero">
            <h1>Business Analyzer</h1>
            <p>Enter the access password to continue.</p>
            <div class="hero-rule"></div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    with st.form("login_form"):
        password = st.text_input("Password", type="password")
        submitted = st.form_submit_button("Unlock", use_container_width=True)
        if submitted:
            if password == expected:
                st.session_state.authenticated = True
                st.rerun()
            else:
                st.error("Incorrect password.")
    st.caption(
        "This app is password-protected to protect free-tier API limits. "
        "Set APP_PASSWORD in .env or Streamlit secrets."
    )
    return False


def get_crew():
    """Always import fresh so session_state cannot keep a stale crew class."""
    from crew.business_analyst_crew import BusinessAnalystCrew

    return BusinessAnalystCrew(verbose=False)


def get_router() -> ChatRouter:
    if st.session_state.router is None:
        st.session_state.router = ChatRouter()
    return st.session_state.router


def render_sidebar():
    with st.sidebar:
        st.markdown(
            """
            <div class="brand-row">
                <div class="brand-mark">BA</div>
                <div>
                    <p class="brand-name">Business Analyzer</p>
                    <p class="brand-sub">CrewAI · Gemini</p>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        page = st.radio(
            "Navigation",
            ["Chat", "Reports"],
            index=0 if st.session_state.nav_page == "Chat" else 1,
            label_visibility="collapsed",
        )
        st.session_state.nav_page = page

        st.markdown("---")
        st.markdown(
            '<div class="config-box"><p>Analysis defaults (used when you request an analysis)</p></div>',
            unsafe_allow_html=True,
        )

        if "depth_toggle" not in st.session_state:
            st.session_state.depth_toggle = (
                "Quick" if st.session_state.analysis_type.startswith("Quick") else "Full"
            )
        depth = st.segmented_control(
            "Analysis type",
            options=["Quick", "Full"],
            key="depth_toggle",
        )
        st.session_state.analysis_type = (
            "Quick Analysis" if (depth or "Quick") == "Quick" else "Full Analysis"
        )

        period_label = st.selectbox(
            "Period",
            options=[PERIOD_LABELS[k] for k in PERIOD_VALUES],
            index=PERIOD_VALUES.index(st.session_state.period)
            if st.session_state.period in PERIOD_VALUES
            else 2,
        )
        for code, label in PERIOD_LABELS.items():
            if label == period_label:
                st.session_state.period = code
                break

        keys_ok, missing = check_api_keys()
        if keys_ok:
            st.markdown(
                '<p class="api-line">API status: <strong>Connected</strong></p>',
                unsafe_allow_html=True,
            )
        else:
            st.error(f"Missing keys: {', '.join(missing)}")

        st.markdown("---")
        with st.expander("Attach PDF", expanded=False):
            uploaded = st.file_uploader(
                "PDF document",
                type=["pdf"],
                key="sidebar_pdf",
                label_visibility="collapsed",
            )
            if uploaded is not None:
                _process_pdf(uploaded)
            if st.session_state.pdf_filename:
                st.caption(st.session_state.pdf_filename)
                if st.button("Remove PDF", use_container_width=True):
                    st.session_state.pdf_content = None
                    st.session_state.pdf_filename = None
                    st.rerun()

        if st.session_state.messages and st.button("Clear chat", use_container_width=True):
            st.session_state.messages = []
            st.rerun()

        st.markdown("---")
        if Config.get_app_password():
            if st.button("Lock app", use_container_width=True):
                st.session_state.authenticated = False
                st.rerun()
        else:
            st.warning(
                "APP_PASSWORD is not set. Anyone with the URL can use your API quota. "
                "Add it to .env or Streamlit secrets before deploying."
            )
        try:
            db_path = Config.get_db_path()
            st.caption(f"Database: {Path(db_path).name}")
        except Exception:
            pass


def _process_pdf(uploaded):
    try:
        from tools.pdf_loader_tool import PDFLoaderTool
        with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmp:
            tmp.write(uploaded.getvalue())
            tmp_path = tmp.name
        text = PDFLoaderTool()._run(source=tmp_path, max_pages=50)
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
        st.session_state.pdf_content = text
        st.session_state.pdf_filename = uploaded.name
        st.success(f"Loaded {uploaded.name}")
    except Exception as e:
        st.error("Could not process PDF. Please try another file.")
        print(f"PDF error: {e}")


def _append_message(**kwargs):
    st.session_state.messages.append(kwargs)


def _extract_summary(report: str) -> str:
    m = re.search(
        r"(?:##\s+Executive\s+Summary)(.*?)(?=##|$)",
        report or "",
        re.I | re.S,
    )
    if m:
        text = re.sub(r"[#*_`]", "", m.group(1)).strip()
        return text[:500] + ("…" if len(text) > 500 else "")
    words = (report or "").split()
    return " ".join(words[:80]) + ("…" if len(words) > 80 else "")


def _render_stages(stages: dict):
    html = '<div class="analysis-card"><h4>Analysis progress</h4>'
    for key, label in WORKFLOW_STAGES:
        state = stages.get(key, "pending")
        if state == "completed":
            cls, mark = "done", "OK"
        elif state == "running":
            cls, mark = "run", "…"
        elif state == "failed":
            cls, mark = "fail", "X"
        else:
            cls, mark = "", ""
        html += (
            f'<div class="stage {cls}"><div class="stage-dot">{mark}</div>'
            f"<div>{label}</div></div>"
        )
    html += "</div>"
    st.markdown(html, unsafe_allow_html=True)


def render_message(msg: dict):
    role = msg.get("role", "assistant")
    msg_type = msg.get("type", "text")

    with st.chat_message(role):
        if msg_type == "analysis_config":
            cfg = msg.get("config", {})
            st.markdown(
                f"""
                <div class="analysis-card">
                    <h4>Analysis configured</h4>
                    <div class="meta-grid">
                        <div class="k">Company</div><div class="v">{cfg.get('company', '')}</div>
                        <div class="k">Mode</div><div class="v">{cfg.get('mode', '')}</div>
                        <div class="k">Period</div><div class="v">{cfg.get('period', '')}</div>
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )
        elif msg_type == "analysis_progress":
            _render_stages(msg.get("stages", {}))
            if msg.get("note"):
                st.caption(msg["note"])
        elif msg_type == "analysis_result":
            st.markdown("**Analysis complete**")
            st.markdown(msg.get("summary", ""))
            report = msg.get("report") or st.session_state.get("report")
            ticker = msg.get("ticker") or st.session_state.get("ticker") or "REPORT"
            ts = msg.get("timestamp") or st.session_state.get("timestamp") or ""
            if report:
                with st.expander("View full report"):
                    st.markdown(report)
                try:
                    pdf_bytes = markdown_to_pdf(report, ticker, ts)
                    st.download_button(
                        "Download Report (PDF)",
                        data=pdf_bytes,
                        file_name=f"{ticker}_analysis_{ts.replace(':', '-').replace(' ', '_')}.pdf",
                        mime="application/pdf",
                        key=f"dl_{msg.get('id', ticker)}_{ts}",
                    )
                except Exception:
                    st.download_button(
                        "Download Report (Markdown)",
                        data=report,
                        file_name=f"{ticker}_report.md",
                        mime="text/markdown",
                        key=f"dl_md_{msg.get('id', ticker)}_{ts}",
                    )
            st.caption("Saved to Reports.")
        elif msg_type == "error":
            st.error(msg.get("content", "Something went wrong."))
        else:
            st.markdown(msg.get("content", ""))


def run_analysis_in_chat(
    ticker: str,
    company_name: str | None,
    atype: str,
    period: str,
    stream_container=None,
):
    """Execute crew once; update chat with config, real progress, and result."""
    if st.session_state.analysis_running:
        return

    period_label = PERIOD_LABELS.get(period, period)
    company_display = company_name or ticker

    config_msg = {
        "role": "assistant",
        "type": "analysis_config",
        "config": {
            "company": company_display,
            "mode": atype,
            "period": period_label,
        },
    }
    _append_message(**config_msg)

    stages = {k: "pending" for k, _ in WORKFLOW_STAGES}
    stages["prepare"] = "running"
    progress_msg = {
        "role": "assistant",
        "type": "analysis_progress",
        "stages": dict(stages),
        "note": "Starting workflow…",
    }
    progress_idx = len(st.session_state.messages)
    _append_message(**progress_msg)

    # Paint config + progress immediately in the live assistant bubble
    if stream_container is not None:
        with stream_container:
            st.markdown(
                f"""
                <div class="analysis-card">
                    <h4>Analysis configured</h4>
                    <div class="meta-grid">
                        <div class="k">Company</div><div class="v">{company_display}</div>
                        <div class="k">Mode</div><div class="v">{atype}</div>
                        <div class="k">Period</div><div class="v">{period_label}</div>
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )
            progress_slot = st.empty()
            status_slot = st.empty()

            def _paint_stages():
                html = '<div class="analysis-card"><h4>Analysis progress</h4>'
                for key, label in WORKFLOW_STAGES:
                    state = stages.get(key, "pending")
                    if state == "completed":
                        cls, mark = "done", "OK"
                    elif state == "running":
                        cls, mark = "run", "…"
                    elif state == "failed":
                        cls, mark = "fail", "X"
                    else:
                        cls, mark = "", ""
                    html += (
                        f'<div class="stage {cls}"><div class="stage-dot">{mark}</div>'
                        f"<div>{label}</div></div>"
                    )
                html += "</div>"
                progress_slot.markdown(html, unsafe_allow_html=True)

            _paint_stages()
    else:
        progress_slot = None
        status_slot = None

        def _paint_stages():
            return None

    st.session_state.analysis_running = True
    st.session_state.workflow_stages = stages

    try:
        crew = get_crew()
        pdf = st.session_state.get("pdf_content")
        stage_labels = dict(WORKFLOW_STAGES)

        def on_progress(stage: str, status: str):
            mapping = {
                "prepare": "prepare",
                "data": "data",
                "analysis": "analysis",
                "report": "report",
                "failed": "report",
            }
            ui_stage = mapping.get(stage, stage)
            if status == "running":
                order = [s[0] for s in WORKFLOW_STAGES]
                if ui_stage in order:
                    idx = order.index(ui_stage)
                    for i in range(idx):
                        stages[order[i]] = "completed"
                stages[ui_stage] = "running"
                if status_slot is not None:
                    status_slot.caption(stage_labels.get(ui_stage, ui_stage))
            elif status == "completed":
                stages[ui_stage] = "completed"
            elif status == "failed":
                stages[ui_stage] = "failed"
            st.session_state.workflow_stages = dict(stages)
            if progress_idx < len(st.session_state.messages):
                st.session_state.messages[progress_idx]["stages"] = dict(stages)
                st.session_state.messages[progress_idx]["note"] = None
            _paint_stages()

        if status_slot is not None:
            status_slot.caption("Running analysis…")

        if atype == "Full Analysis":
            report = crew.analyze_company(
                ticker=ticker,
                company_name=company_display,
                period=period,
                additional_context=pdf,
                on_progress=on_progress,
            )
        else:
            report = crew.quick_analysis(
                ticker=ticker,
                company_name=company_display,
                additional_context=pdf,
                period=period,
                on_progress=on_progress,
            )

        for k, _ in WORKFLOW_STAGES:
            stages[k] = "completed"
        if progress_idx < len(st.session_state.messages):
            st.session_state.messages[progress_idx]["stages"] = dict(stages)
            st.session_state.messages[progress_idx]["note"] = "All stages completed."
        _paint_stages()
        if status_slot is not None:
            status_slot.caption("Analysis finished.")

        ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        st.session_state.report = report
        st.session_state.ticker = ticker
        st.session_state.timestamp = ts
        st.session_state.analysis_type_label = atype
        st.session_state.period_label = period_label

        summary = _extract_summary(report)
        result_msg = {
            "role": "assistant",
            "type": "analysis_result",
            "id": str(uuid.uuid4())[:8],
            "ticker": ticker,
            "timestamp": ts,
            "summary": summary,
            "report": report,
        }
        _append_message(**result_msg)

        if stream_container is not None:
            with stream_container:
                st.markdown("**Analysis complete**")
                st.markdown(summary)
                with st.expander("View full report"):
                    st.markdown(report)
                try:
                    pdf_bytes = markdown_to_pdf(report, ticker, ts)
                    st.download_button(
                        "Download Report (PDF)",
                        data=pdf_bytes,
                        file_name=f"{ticker}_analysis_{ts.replace(':', '-').replace(' ', '_')}.pdf",
                        mime="application/pdf",
                        key=f"live_dl_{ticker}_{ts}",
                    )
                except Exception:
                    st.download_button(
                        "Download Report (Markdown)",
                        data=report,
                        file_name=f"{ticker}_report.md",
                        mime="text/markdown",
                        key=f"live_dl_md_{ticker}_{ts}",
                    )
                st.caption("Saved to Reports.")

    except Exception as e:
        err = str(e)
        print(f"Analysis error: {err}")
        for k, v in list(stages.items()):
            if v == "running":
                stages[k] = "failed"
        if progress_idx < len(st.session_state.messages):
            st.session_state.messages[progress_idx]["stages"] = dict(stages)
        _paint_stages()
        user_msg = "Analysis failed. Please try again in a minute."
        if "async_task_count" in err or "asynchronous task" in err.lower():
            user_msg = (
                "Analysis workflow configuration error. Please refresh and try again."
            )
        elif "429" in err or "quota" in err.lower():
            user_msg = (
                "The language model rate limit was reached. "
                "Wait about a minute, then try again."
            )
        elif "no data" in err.lower() or "ticker" in err.lower():
            user_msg = (
                f"Could not retrieve market data for {ticker}. "
                "Check the ticker symbol and try again."
            )
        _append_message(role="assistant", type="error", content=user_msg)
        if stream_container is not None:
            with stream_container:
                st.error(user_msg)
    finally:
        st.session_state.analysis_running = False


def handle_user_message(prompt: str, *, stream_container=None):
    """
    Process a user prompt. Text replies stream into stream_container when provided.
    """
    router = get_router()
    text_history = [
        m
        for m in st.session_state.messages
        if m.get("type", "text") == "text" and m.get("role") in ("user", "assistant")
    ]

    routed = router.route(
        prompt,
        has_report=bool(st.session_state.report),
        last_ticker=st.session_state.ticker,
        analysis_type_setting=st.session_state.analysis_type,
        period_setting=st.session_state.period,
        pdf_attached=bool(st.session_state.pdf_content),
    )

    def _stream_text_reply(generator) -> str:
        if stream_container is not None:
            with stream_container:
                return st.write_stream(generator)
        return "".join(list(generator)).strip()

    if routed.intent == "need_ticker":
        content = routed.reply or "Which company should I analyze?"
        if stream_container is not None:
            with stream_container:
                st.markdown(content)
        _append_message(role="assistant", type="text", content=content)
        return

    if routed.intent == "chat":
        if routed.reply and len(prompt.split()) <= 3:
            if stream_container is not None:
                with stream_container:
                    st.markdown(routed.reply)
            _append_message(role="assistant", type="text", content=routed.reply)
            return
        reply = _stream_text_reply(
            router.chat_reply_stream(
                prompt,
                text_history,
                pdf_excerpt=st.session_state.pdf_content,
            )
        )
        _append_message(role="assistant", type="text", content=str(reply).strip())
        return

    if routed.intent == "followup":
        reply = _stream_text_reply(
            router.chat_reply_stream(
                prompt,
                text_history,
                report=st.session_state.report,
            )
        )
        _append_message(role="assistant", type="text", content=str(reply).strip())
        return

    if routed.intent == "analyze":
        if not routed.ticker:
            content = "I can run an analysis — which company or ticker should I use?"
            if stream_container is not None:
                with stream_container:
                    st.markdown(content)
            _append_message(role="assistant", type="text", content=content)
            return
        keys_ok, missing = check_api_keys()
        if not keys_ok:
            content = f"Cannot run analysis. Missing configuration: {', '.join(missing)}"
            if stream_container is not None:
                with stream_container:
                    st.error(content)
            _append_message(role="assistant", type="error", content=content)
            return

        atype = routed.analysis_type or st.session_state.analysis_type
        period = routed.period or st.session_state.period
        if period not in PERIOD_VALUES:
            period = st.session_state.period
        st.session_state.analysis_type = atype
        st.session_state.period = period

        run_analysis_in_chat(
            ticker=routed.ticker,
            company_name=routed.company_name,
            atype=atype,
            period=period,
            stream_container=stream_container,
        )
        return

    reply = _stream_text_reply(router.chat_reply_stream(prompt, text_history))
    _append_message(role="assistant", type="text", content=str(reply).strip())


def render_chat_page():
    if "pending_prompt" not in st.session_state:
        st.session_state.pending_prompt = None

    if not st.session_state.messages and not st.session_state.pending_prompt:
        st.markdown(
            """
            <div class="chat-hero">
                <h1>Business Analyzer</h1>
                <p>Ask questions or request a company analysis in plain language.</p>
                <div class="hero-rule"></div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        with st.chat_message("assistant"):
            st.markdown(
                "You can chat normally, or ask me to analyze a company.\n\n"
                "Examples:\n"
                "- Analyze Apple\n"
                "- Give me a full analysis of Microsoft for the last 1 year\n"
                "- Quick analysis of Tesla for the last 6 months\n\n"
                "Use the sidebar to set default analysis type and period. "
                "Completed reports are saved under Reports."
            )

    for msg in st.session_state.messages:
        render_message(msg)

    if st.session_state.pdf_filename:
        st.caption(f"Attached: {st.session_state.pdf_filename}")

    # Two-step flow: (1) store user message + rerun so it paints immediately
    # (2) on next run, stream / run the assistant reply
    if prompt := st.chat_input("Ask about a company, ticker, or market trend…"):
        if st.session_state.analysis_running or st.session_state.pending_prompt:
            st.warning("Please wait for the current reply to finish.")
        else:
            _append_message(role="user", type="text", content=prompt)
            st.session_state.pending_prompt = prompt
            st.rerun()

    if st.session_state.pending_prompt:
        pending = st.session_state.pending_prompt
        assistant_box = st.chat_message("assistant")
        try:
            handle_user_message(pending, stream_container=assistant_box)
            _persist_last_exchange()
        finally:
            st.session_state.pending_prompt = None
        st.rerun()

    st.markdown(
        '<p class="disclaimer">AI-generated analysis can be imperfect. '
        "Verify important information before making decisions.</p>",
        unsafe_allow_html=True,
    )


def render_reports_page():
    st.markdown("## Reports")
    st.caption("Historical analyses saved from chat. Start new analyses from Chat.")

    try:
        from database.db_manager import DatabaseManager
        db = DatabaseManager()
        catalog = db.get_reports_catalog(limit=40)
    except Exception as e:
        st.error("Could not load saved reports.")
        print(f"Reports load error: {e}")
        return

    if not catalog:
        st.info("No reports yet. Run an analysis from Chat to generate one.")
        return

    for item in catalog:
        ticker = item.get("ticker") or "N/A"
        atype = item.get("analysis_type") or "Analysis"
        period = item.get("period") or ""
        period_disp = PERIOD_LABELS.get(period, period)
        generated = item.get("generated_at") or ""
        status = item.get("status") or "completed"
        content = item.get("report_content") or ""
        rid = item.get("report_id")

        with st.container(border=True):
            c1, c2 = st.columns([3, 1])
            with c1:
                st.markdown(f"**{ticker}** · {atype} · {period_disp}")
                st.caption(f"{generated} · Status: {status}")
            with c2:
                if content:
                    try:
                        pdf_bytes = markdown_to_pdf(content, ticker, str(generated))
                        st.download_button(
                            "Download",
                            data=pdf_bytes,
                            file_name=f"{ticker}_report_{rid}.pdf",
                            mime="application/pdf",
                            key=f"rep_dl_{rid}",
                            use_container_width=True,
                        )
                    except Exception:
                        st.download_button(
                            "Download",
                            data=content,
                            file_name=f"{ticker}_report_{rid}.md",
                            mime="text/markdown",
                            key=f"rep_dl_md_{rid}",
                            use_container_width=True,
                        )
            with st.expander("Preview"):
                st.markdown(content[:4000] + ("…" if len(content) > 4000 else ""))


def _persist_last_exchange():
    try:
        msgs = st.session_state.messages
        if len(msgs) < 2:
            return
        user_msg = next(
            (m["content"] for m in reversed(msgs) if m.get("role") == "user" and m.get("type") == "text"),
            None,
        )
        asst = next(
            (
                m.get("content") or m.get("summary") or ""
                for m in reversed(msgs)
                if m.get("role") == "assistant"
            ),
            "",
        )
        if not user_msg:
            return
        from database.db_manager import DatabaseManager
        db = DatabaseManager()
        conn = db._get_connection()
        cur = conn.cursor()
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS conversation_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_message TEXT NOT NULL,
                assistant_message TEXT NOT NULL,
                timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                session_id TEXT
            )
            """
        )
        cur.execute(
            "INSERT INTO conversation_history (user_message, assistant_message, session_id) "
            "VALUES (?, ?, ?)",
            (user_msg[:1000], str(asst)[:8000], st.session_state.session_id),
        )
        conn.commit()
        conn.close()
    except Exception:
        pass


def main():
    init_session()
    inject_css()
    Config.apply_runtime_env()
    _migrate_legacy_db_if_needed()
    if not require_password():
        return
    render_sidebar()
    if st.session_state.nav_page == "Reports":
        render_reports_page()
    else:
        render_chat_page()


def _migrate_legacy_db_if_needed():
    """Move project-root business_analyst.db into data/ once, if present."""
    try:
        legacy = _here / "business_analyst.db"
        target = Path(Config.get_db_path())
        if legacy.is_file() and not target.exists():
            target.parent.mkdir(parents=True, exist_ok=True)
            legacy.replace(target)
    except Exception:
        pass


if __name__ == "__main__":
    main()