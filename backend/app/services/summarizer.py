"""Meeting summarization — uses the configured LLM (LM Studio / vLLM).

Generates a concise bilingual summary of the meeting transcript via the same
OpenAI-compatible endpoint used for translation. Falls back gracefully if the
endpoint is unavailable or translator is in stub mode.

The full transcript is sent as-is — no truncation or chunking. Modern models
have large context windows; the serving endpoint applies its own limit if the
input exceeds it, and cutting content ourselves would silently hide most of
the meeting from the model.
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


def _llm():
    """Return (client, model) or None if the LLM is unavailable/disabled."""
    if AsyncOpenAI is None:
        return None
    cfg = runtime.all_settings()
    if not cfg.get("translator_enabled"):
        return None
    client = AsyncOpenAI(
        base_url=cfg.get("translator_base_url"),
        api_key=cfg.get("translator_api_key", "not-needed"),
        # Summaries process the WHOLE transcript through a local model —
        # allow far more headroom than the default request timeout.
        timeout=180.0,
    )
    return client, cfg.get("translator_model")


async def _chat(prompt: str, max_tokens: int) -> Optional[str]:
    client_and_model = _llm()
    if client_and_model is None:
        return None
    client, model = client_and_model
    try:
        resp = await client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.3,
            max_tokens=max_tokens,
        )
        return (resp.choices[0].message.content or "").strip() or None
    except Exception as e:
        logger.warning("LLM call failed: %s", e)
        return None


def _summary_prompt(transcript: str) -> str:
    return (
        "You are a meeting assistant. Summarize the following meeting transcript "
        "in 3-5 bullet points. Write in the same language(s) as the transcript "
        "(if bilingual, key points in both English and Chinese). "
        "Be concise and factual.\n\n"
        f"Transcript:\n{transcript}"
    )


def _series_prompt(blocks: list[str]) -> str:
    return (
        "You are a meeting assistant. Below are the contents from a series of "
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


async def _stream_chat(prompt: str):
    """Yield content deltas from a streaming chat completion."""
    client_and_model = _llm()
    if client_and_model is None:
        return
    client, model = client_and_model
    try:
        stream = await client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.3,
            max_tokens=2048,
            stream=True,
        )
        async for chunk in stream:
            if chunk.choices and chunk.choices[0].delta and chunk.choices[0].delta.content:
                yield chunk.choices[0].delta.content
    except Exception as e:
        logger.warning("LLM stream failed: %s", e)


async def summarize(transcript: str, lang_hint: str = "bilingual") -> Optional[str]:
    """Generate a meeting summary from the full transcript text.

    `transcript` is the concatenated utterances (original text only).
    Returns a markdown summary, or None if the LLM is unavailable.
    """
    if not transcript.strip():
        return None
    return await _chat(_summary_prompt(transcript), max_tokens=2048)


async def summarize_stream(transcript: str):
    """Streaming variant of summarize() — yields summary text deltas."""
    if not transcript.strip():
        return
    async for delta in _stream_chat(_summary_prompt(transcript)):
        yield delta


async def summarize_series_stream(meetings_data: list[dict]):
    """Streaming variant of summarize_series() — yields overview text deltas."""
    blocks: list[str] = []
    for m in meetings_data:
        content = (m.get("summary_or_transcript") or "").strip()
        if not content:
            continue
        blocks.append(f"### {m['title']} ({m['date']})\n{content}")
    if not blocks:
        return
    async for delta in _stream_chat(_series_prompt(blocks)):
        yield delta


async def summarize_series(meetings_data: list[dict]) -> Optional[str]:
    """Generate a cross-meeting progress overview for a series.

    meetings_data: list of {title, date, summary_or_transcript} dicts.
    Returns a markdown overview highlighting achievements, in-progress items,
    what's next, and key decisions across meetings.
    """
    blocks: list[str] = []
    for m in meetings_data:
        content = (m.get("summary_or_transcript") or "").strip()
        if not content:
            continue
        blocks.append(f"### {m['title']} ({m['date']})\n{content}")

    if not blocks:
        return None

    return await _chat(_series_prompt(blocks), max_tokens=2048)
