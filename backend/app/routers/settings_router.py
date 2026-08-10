"""Settings REST routes — read/write user-editable app configuration."""

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app import runtime
from app.services.translator import StubTranslator, VllmTranslator, get_translator

router = APIRouter(prefix="/api/settings", tags=["settings"])


@router.get("")
def get_settings() -> dict[str, Any]:
    return runtime.all_settings()


class SettingsUpdate(BaseModel):
    asr_backend: str | None = None
    funasr_ws_url: str | None = None
    translator_enabled: bool | None = None
    translator_base_url: str | None = None
    translator_model: str | None = None
    translator_api_key: str | None = None


@router.put("")
def update_settings(payload: SettingsUpdate) -> dict[str, Any]:
    updates = payload.model_dump(exclude_none=True)
    return runtime.update_many(updates)


class TestResult(BaseModel):
    ok: bool
    detail: str
    sample: str | None = None


@router.post("/test-translator", response_model=TestResult)
async def test_translator() -> TestResult:
    """Send a tiny translation probe to the configured translator endpoint.

    Used by the Settings UI's "Test connection" button. Returns ok=False with
    a useful detail if the endpoint is unreachable or the model errors.
    """
    # Force a fresh translator using current settings.
    from app.services import translator as _t

    _t._translator = None
    translator = get_translator()
    if isinstance(translator, StubTranslator):
        return TestResult(
            ok=False,
            detail=(
                "Translator is in stub mode (translator_enabled=false). "
                "Enable it and set an endpoint to test a real connection."
            ),
        )
    try:
        sample = await translator.translate("Hello, world.", "en")
    except Exception as e:
        return TestResult(ok=False, detail=f"Request failed: {e}")
    if not sample:
        return TestResult(
            ok=False,
            detail=(
                "Endpoint responded but returned no translation. "
                "Check the model name and that it's loaded."
            ),
        )
    return TestResult(
        ok=True,
        detail=f"Connected — using {getattr(translator, '_model', 'model')}.",
        sample=sample,
    )


@router.post("/reset", response_model=dict[str, Any])
def reset_settings() -> dict[str, Any]:
    """Restore all known settings to their static defaults."""
    updates = {key: default for key, default in runtime.KNOWN_KEYS.items()}
    return runtime.update_many(updates)
