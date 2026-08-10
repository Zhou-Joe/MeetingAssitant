"""Translation service — EN↔ZH via vLLM (OpenAI-compatible).

On the Mac dev machine there's no GPU for vLLM, so a stub returns canned
translations. On the NVIDIA host, `translator_enabled=True` routes through
the OpenAI client to the vLLM server running Qwen2.5-Instruct.

Cascade architecture (ASR → MT) is what every successful live-subtitle system
uses; this is the MT half.
"""

from __future__ import annotations

from typing import Optional, Protocol

from app.config import settings


class Translator(Protocol):
    async def translate(self, text: str, source_lang: str) -> Optional[str]:
        """Translate `text` to the *other* language (en↔zh). Returns None on failure.

        source_lang is the ASR-detected language: "en" → translate to zh,
        "zh" → translate to en, "mixed"/"unknown" → best-effort (let the model
        decide).
        """
        ...


# ---------------------------------------------------------------------------
# Stub — returns canned translations, no GPU needed.
# ---------------------------------------------------------------------------

_STUB_MAP: dict[str, dict[str, str]] = {
    "大家好，我们开始今天的会议": "Let's all get started with today's meeting",
    "Let's get started with the quarterly review": "我们开始季度回顾吧",
    "首先看一下上季度的营收数据": "First, let's look at last quarter's revenue figures",
    "Revenue is up fifteen percent year over year": "营收同比增长了百分之十五",
    "这个增长主要来自海外市场": "This growth mainly comes from overseas markets",
    "Any questions before we move on?": "在我们继续之前有什么问题吗？",
    "好的，那我们继续讨论下半年的计划": "OK, let's continue discussing the second-half plan",
}


class StubTranslator:
    name = "stub"

    async def translate(self, text: str, source_lang: str) -> Optional[str]:
        # exact match first
        if text in _STUB_MAP:
            return _STUB_MAP[text]
        # reverse match (so partials translate too)
        for zh, en in _STUB_MAP.items():
            if text == en:
                return zh
            if text and (text in zh or text in en):
                return en if source_lang == "zh" else zh
        return None


# ---------------------------------------------------------------------------
# Real translator — vLLM serving Qwen2.5-Instruct, OpenAI-compatible API.
# ---------------------------------------------------------------------------

try:
    from openai import AsyncOpenAI  # type: ignore
except Exception:  # pragma: no cover
    AsyncOpenAI = None  # type: ignore


class VllmTranslator:
    """OpenAI-compatible translator — works with vLLM (GPU) and LM Studio (local).

    Reads its endpoint + model from runtime settings at construction, so the
    Settings UI can switch it between LM Studio and vLLM without a restart.
    """

    name = "openai-compatible"

    def __init__(self) -> None:
        if AsyncOpenAI is None:  # pragma: no cover
            raise RuntimeError("openai package required for the translator")
        from app import runtime

        cfg = runtime.all_settings()
        self._client = AsyncOpenAI(
            base_url=cfg.get("translator_base_url", settings.translator_base_url),
            api_key=cfg.get("translator_api_key", settings.translator_api_key),
        )
        self._model = cfg.get("translator_model", settings.translator_model)

    async def translate(self, text: str, source_lang: str) -> Optional[str]:
        if not text.strip():
            return None
        target = {"en": "中文", "zh": "English"}.get(source_lang, "the other language")
        prompt = (
            f"Translate the following to {target}. "
            "Output only the translation, no explanation, no quotes.\n\n"
            f"{text}"
        )
        try:
            resp = await self._client.chat.completions.create(
                model=self._model,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.3,
                max_tokens=512,
            )
            return (resp.choices[0].message.content or "").strip()
        except Exception:
            # Network/model errors shouldn't break the live transcript.
            return None


# ---------------------------------------------------------------------------
# Singleton accessor.
# ---------------------------------------------------------------------------

_translator: Optional[Translator] = None


def get_translator() -> Translator:
    global _translator
    if _translator is None:
        from app import runtime

        enabled = runtime.get("translator_enabled")
        _translator = VllmTranslator() if enabled else StubTranslator()
    return _translator
