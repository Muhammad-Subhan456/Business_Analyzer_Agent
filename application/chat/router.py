"""
Gemini-powered chat router for natural-language conversation.
Routes user messages to analyze, follow-up, chat, or clarification flows.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any, Optional

from config import Config, get_llm

# Common company name → ticker hints (extend as needed)
COMPANY_TICKER_MAP = {
    "apple": "AAPL",
    "microsoft": "MSFT",
    "google": "GOOGL",
    "alphabet": "GOOGL",
    "amazon": "AMZN",
    "tesla": "TSLA",
    "nvidia": "NVDA",
    "meta": "META",
    "facebook": "META",
    "netflix": "NFLX",
    "disney": "DIS",
    "intel": "INTC",
    "amd": "AMD",
    "ibm": "IBM",
    "oracle": "ORCL",
    "salesforce": "CRM",
    "adobe": "ADBE",
    "paypal": "PYPL",
    "visa": "V",
    "mastercard": "MA",
    "jpmorgan": "JPM",
    "bank of america": "BAC",
    "coca cola": "KO",
    "pepsi": "PEP",
    "walmart": "WMT",
    "costco": "COST",
    "boeing": "BA",
    "airbnb": "ABNB",
    "uber": "UBER",
    "spotify": "SPOT",
    "netsol": "NTLS",
    "netsol technologies": "NTLS",
}


@dataclass
class RouterResult:
    intent: str  # analyze | followup | chat | need_ticker
    ticker: Optional[str] = None
    company_name: Optional[str] = None
    analysis_type: str = "Quick Analysis"
    period: Optional[str] = None
    reply: Optional[str] = None


class ChatRouter:
    """Classifies messages and generates conversational replies via Gemini."""

    ROUTER_PROMPT = """You are the routing brain for an AI Business Analyst app.
Given the user message and context, respond with JSON ONLY (no markdown fences):
{
  "intent": "analyze" | "followup" | "chat" | "need_ticker",
  "ticker": "AAPL or null",
  "company_name": "Apple Inc. or null",
  "analysis_type": "Quick Analysis" | "Full Analysis",
  "period": "3mo" | "6mo" | "1y" | "3y" | "5y" | null,
  "reply": "only for chat/need_ticker intents — a natural helpful reply"
}

Rules:
- "analyze": user wants a company report. Extract ticker OR company name from natural language.
  Examples: "How is Apple doing?" → AAPL; "Tell me about Tesla stock" → TSLA
- "followup": user asks about the CURRENT report or prior conversation (only if has_report=true)
- "chat": greetings, general finance questions, how the app works — no full crew run
- "need_ticker": user wants analysis but no company identified — ask which company in reply
- Prefer Quick Analysis unless user asks for full/comprehensive/deep analysis
- Period mapping: "3 months"→3mo, "6 months"→6mo, "1 year"/"12 months"→1y, "3 years"→3y, "5 years"→5y
- If period not mentioned, set period to null
- If user mentions a company by name, fill company_name and ticker when known
"""

    CHAT_PROMPT = """You are a friendly, expert AI Business Analyst assistant.
Answer in clear, conversational prose. Use markdown sparingly (bold for emphasis, bullets when helpful).
If the user asks about a specific company and you lack live data, say so and offer to run a full analysis.
Keep answers concise unless they ask for detail."""

    FOLLOWUP_PROMPT = """You are an AI Business Analyst. The user has a report loaded and is asking follow-up questions.
Answer using the report content and conversation history. Be specific and cite data from the report when possible.
Do not invent numbers not present in the report. If the report lacks the answer, say so clearly."""

    def __init__(self):
        self.llm = get_llm(temperature=0.3)

    def route(
        self,
        user_message: str,
        *,
        has_report: bool = False,
        last_ticker: Optional[str] = None,
        analysis_type_setting: str = "Quick Analysis",
        period_setting: Optional[str] = None,
        pdf_attached: bool = False,
    ) -> RouterResult:
        """Classify user intent with one Gemini call."""
        context = (
            f"has_report={has_report}, last_ticker={last_ticker or 'none'}, "
            f"default_analysis_type={analysis_type_setting}, "
            f"default_period={period_setting or '1y'}, pdf_attached={pdf_attached}\n"
            f"User message: {user_message}"
        )
        try:
            raw = self.llm.call(f"{self.ROUTER_PROMPT}\n\n{context}")
            text = str(raw).strip()
            text = re.sub(r"^```(?:json)?\s*", "", text)
            text = re.sub(r"\s*```$", "", text)
            data = json.loads(text)
            intent = data.get("intent", "chat")
            ticker = data.get("ticker") or None
            if ticker:
                ticker = str(ticker).upper().strip()
            company = data.get("company_name") or None
            if not ticker and company:
                ticker = self._resolve_ticker_from_name(company)
            if not ticker:
                ticker = self._resolve_ticker_from_name(user_message)
            atype = data.get("analysis_type") or analysis_type_setting
            lower = user_message.lower()
            if "full" in lower or "comprehensive" in lower:
                atype = "Full Analysis"
            if "quick" in lower:
                atype = "Quick Analysis"
            period = data.get("period") or self._extract_period(user_message) or period_setting
            if period and period not in ("3mo", "6mo", "1y", "3y", "5y"):
                period = period_setting
            return RouterResult(
                intent=intent,
                ticker=ticker,
                company_name=company,
                analysis_type=atype,
                period=period,
                reply=data.get("reply"),
            )
        except Exception:
            return self._fallback_route(
                user_message,
                has_report=has_report,
                analysis_type_setting=analysis_type_setting,
                period_setting=period_setting,
            )

    def _extract_period(self, text: str) -> Optional[str]:
        lower = text.lower()
        patterns = [
            (r"\b5\s*years?\b|\b5y\b", "5y"),
            (r"\b3\s*years?\b|\b3y\b", "3y"),
            (r"\b1\s*years?\b|\b12\s*months?\b|\b1y\b", "1y"),
            (r"\b6\s*months?\b|\b6mo\b", "6mo"),
            (r"\b3\s*months?\b|\b3mo\b", "3mo"),
        ]
        for pattern, value in patterns:
            if re.search(pattern, lower):
                return value
        return None

    def _fallback_route(
        self,
        user_message: str,
        *,
        has_report: bool,
        analysis_type_setting: str = "Quick Analysis",
        period_setting: Optional[str] = None,
    ) -> RouterResult:
        """Regex fallback if Gemini JSON parsing fails."""
        lower = user_message.lower()
        period = self._extract_period(user_message) or period_setting
        atype = analysis_type_setting
        if "full" in lower or "comprehensive" in lower:
            atype = "Full Analysis"
        if "quick" in lower:
            atype = "Quick Analysis"
        if has_report and any(
            w in lower
            for w in ["what does", "explain", "mean", "why", "how about", "tell me more", "pe ratio", "p/e"]
        ):
            return RouterResult(intent="followup", period=period)
        ticker = self._resolve_ticker_from_name(user_message)
        if any(
            w in lower
            for w in ["analyze", "analysis", "report", "research", "look at", "how is", "how's"]
        ):
            if ticker:
                return RouterResult(
                    intent="analyze", ticker=ticker, analysis_type=atype, period=period
                )
            return RouterResult(
                intent="need_ticker",
                reply=(
                    "Which company would you like me to analyze? "
                    "For example: Analyze Apple, or How is MSFT doing?"
                ),
            )
        if lower.strip() in ("hello", "hi", "hey", "help"):
            return RouterResult(
                intent="chat",
                reply=(
                    "Hello. I am your AI Business Analyst. Ask me about stocks, "
                    "or request an analysis such as Analyze Apple for the last 1 year."
                ),
            )
        return RouterResult(intent="chat", period=period)

    def _resolve_ticker_from_name(self, text: str) -> Optional[str]:
        lower = text.lower()
        # Prefer known company names first (avoids false ticker hits like "INC")
        for name, ticker in sorted(
            COMPANY_TICKER_MAP.items(), key=lambda kv: len(kv[0]), reverse=True
        ):
            if name in lower:
                return ticker
        # Explicit ticker tokens (2–5 letters), skip common English words
        skip = {
            "THE", "AND", "FOR", "ARE", "BUT", "NOT", "YOU", "ALL", "CAN",
            "HER", "WAS", "ONE", "OUR", "OUT", "DAY", "GET", "HAS", "HIM",
            "HIS", "HOW", "ITS", "MAY", "NEW", "NOW", "OLD", "SEE", "TWO",
            "WAY", "WHO", "BOY", "DID", "LET", "PUT", "SAY", "SHE", "TOO",
            "USE", "CEO", "CFO", "IPO", "ETF", "USD", "PDF", "INC", "LTD",
            "CORP", "CO", "VS", "ABOUT", "ANALYZE", "ANALYSIS", "QUICK",
            "FULL", "STOCK", "SHARE", "MARKET", "COMPANY", "PLEASE",
        }
        upper = text.upper()
        for m in re.finditer(r"\b([A-Z]{2,5})\b", upper):
            token = m.group(1)
            if token not in skip:
                return token
        return None

    def chat_reply(
        self,
        user_message: str,
        history: list[dict[str, Any]],
        *,
        report: Optional[str] = None,
        pdf_excerpt: Optional[str] = None,
    ) -> str:
        """Generate a conversational reply (followup or general chat)."""
        return "".join(
            self.chat_reply_stream(
                user_message,
                history,
                report=report,
                pdf_excerpt=pdf_excerpt,
            )
        ).strip()

    def _build_chat_prompt(
        self,
        user_message: str,
        history: list[dict[str, Any]],
        *,
        report: Optional[str] = None,
        pdf_excerpt: Optional[str] = None,
    ) -> str:
        history_text = ""
        for msg in history[-8:]:
            role = msg.get("role", "user")
            content = str(msg.get("content", ""))[:1500]
            history_text += f"{role.upper()}: {content}\n\n"

        if report:
            return (
                f"{self.FOLLOWUP_PROMPT}\n\n"
                f"REPORT (excerpt):\n{report[:12000]}\n\n"
                f"CONVERSATION:\n{history_text}\n"
                f"USER: {user_message}\n\n"
                f"Answer the user's question:"
            )
        extra = ""
        if pdf_excerpt:
            extra = f"\n\nUser has uploaded a PDF. Excerpt:\n{pdf_excerpt[:3000]}"
        return (
            f"{self.CHAT_PROMPT}{extra}\n\n"
            f"CONVERSATION:\n{history_text}\n"
            f"USER: {user_message}\n\n"
            f"Reply:"
        )

    def chat_reply_stream(
        self,
        user_message: str,
        history: list[dict[str, Any]],
        *,
        report: Optional[str] = None,
        pdf_excerpt: Optional[str] = None,
    ):
        """
        Yield reply text chunks for Streamlit st.write_stream.
        Uses Gemini streaming when available; falls back to chunked full reply.
        """
        prompt = self._build_chat_prompt(
            user_message, history, report=report, pdf_excerpt=pdf_excerpt
        )
        Config.apply_runtime_env()
        model_id = (Config.LLM_MODEL or "gemini/gemini-3.5-flash-lite").replace(
            "gemini/", ""
        )

        def _soft_yield(text: str):
            """Break large model chunks into smaller pieces for visible streaming."""
            if not text:
                return
            if len(text) <= 24:
                yield text
                return
            words = text.split(" ")
            buf: list[str] = []
            for i, w in enumerate(words):
                buf.append(w)
                if len(buf) >= 4 or i == len(words) - 1:
                    piece = " ".join(buf)
                    if i < len(words) - 1:
                        piece += " "
                    yield piece
                    buf = []

        try:
            from google import genai

            client = genai.Client(api_key=Config.GOOGLE_API_KEY)
            stream = client.models.generate_content_stream(
                model=model_id,
                contents=prompt,
            )
            for event in stream:
                text = getattr(event, "text", None)
                if text:
                    yield from _soft_yield(text)
            return
        except Exception:
            pass

        try:
            import google.generativeai as genai_old

            genai_old.configure(api_key=Config.GOOGLE_API_KEY)
            model = genai_old.GenerativeModel(model_id)
            for chunk in model.generate_content(prompt, stream=True):
                text = getattr(chunk, "text", None)
                if text:
                    yield from _soft_yield(text)
            return
        except Exception:
            pass

        full = str(get_llm(temperature=Config.LLM_TEMPERATURE_REASONING).call(prompt))
        yield from _soft_yield(full)