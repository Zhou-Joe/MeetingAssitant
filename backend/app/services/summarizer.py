"""Meeting summarization — uses the configured LLM (LM Studio / vLLM).

Generates a concise bilingual summary of the meeting transcript via the same
OpenAI-compatible endpoint used for translation. Falls back gracefully if the
endpoint is unavailable or translator is in stub mode.
"""

from __future__ import annotations

import logging
from typing import Optional

from app import runtime

logger = logging.getLogger(__name__)

try:
    from openai import AsyncOpenAI  # type: ignore
except Exception:  # pragma: no cover
    AsyncOpenAI = None  # type: ignore


async def summarize(transcript: str, lang_hint: str = "bilingual") -> Optional[str]:
    """Generate a meeting summary from the full transcript text.

    `transcript` is the concatenated utterances (original text only).
    Returns a markdown summary, or None if the LLM is unavailable.
    """
    if AsyncOpenAI is None:
        return None
    cfg = runtime.all_settings()
    if not cfg.get("translator_enabled"):
        return None

    client = AsyncOpenAI(
        base_url=cfg.get("translator_base_url"),
        api_key=cfg.get("translator_api_key", "not-needed"),
    )
    model = cfg.get("translator_model")

    prompt = (
        "You are a meeting assistant. Summarize the following meeting transcript "
        "in 3-5 bullet points. Write in the same language(s) as the transcript "
        "(if bilingual, key points in both English and Chinese). "
        "Be concise and factual.\n\n"
        f"Transcript:\n{transcript[:4000]}"
    )
    try:
        resp = await client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.3,
            max_tokens=2048,
        )
        return (resp.choices[0].message.content or "").strip()
    except Exception as e:
        logger.warning("summarize failed: %s", e)
        return None


async def summarize_series(meetings_data: list[dict]) -> Optional[str]:
    """Generate a cross-meeting progress overview for a series.

    meetings_data: list of {title, date, summary_or_transcript} dicts.
    Returns a markdown overview highlighting achievements, in-progress items,
    what's next, and key decisions across all meetings.
    """
    if AsyncOpenAI is None:
        return None
    cfg = runtime.all_settings()
    if not cfg.get("translator_enabled"):
        return None

    client = AsyncOpenAI(
        base_url=cfg.get("translator_base_url"),
        api_key=cfg.get("translator_api_key", "not-needed"),
    )
    model = cfg.get("translator_model")

    # Build the meeting summaries block (truncate each to keep total manageable)
    blocks: list[str] = []
    for m in meetings_data:
        content = (m.get("summary_or_transcript") or "").strip()
        if not content:
            continue
        # Cap each meeting's content to ~1500 chars so the whole series fits
        if len(content) > 1500:
            content = content[:1500] + "…"
        blocks.append(f"### {m['title']} ({m['date']})\n{content}")

    if not blocks:
        return None

    prompt = (
        "You are a meeting assistant. Below are summaries from a series of "
        "recurring meetings, listed in chronological order. Produce a progress "
        "overview with these sections:\n\n"
        "## ✅ Achieved\nWhat has been completed or resolved.\n"
        "## 🔄 In Progress\nWhat's actively being worked on.\n"
        "## ⏭ What's Next\nAction items and topics for the next meeting.\n"
        "## 📌 Key Decisions\nImportant decisions made across meetings.\n\n"
        "Write in the same language(s) as the content (bilingual if mixed). "
        "Be concise.\n\n"
        + "\n\n".join(blocks)
    )

    try:
        resp = await client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.3,
            max_tokens=2048,
        )
        return (resp.choices[0].message.content or "").strip()
    except Exception as e:
        logger.warning("series summarize failed: %s", e)
        return None
