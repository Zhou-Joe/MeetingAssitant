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
