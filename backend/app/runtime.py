"""Runtime config — user-editable settings that override the static defaults.

A thin caching layer over the `settings` DB table. The first read in a process
loads from DB (falling back to `app.config.settings`); subsequent reads are
cached. The Settings API invalidates the cache after a write.

Stored values are JSON-encoded, so a bool stays a bool, an int stays an int.
"""

from __future__ import annotations

import json
import logging
from typing import Any

from sqlalchemy import select

from app.config import settings as defaults
from app.db import SessionLocal
from app.models import Setting

logger = logging.getLogger(__name__)

# Keys we know about, with their default source (read from static config).
# Anything not here is ignored on write.
KNOWN_KEYS: dict[str, Any] = {
    "asr_backend": defaults.asr_backend,
    "funasr_ws_url": defaults.funasr_ws_url,
    "translator_enabled": defaults.translator_enabled,
    "translator_base_url": defaults.translator_base_url,
    "translator_model": defaults.translator_model,
    "translator_api_key": defaults.translator_api_key,
}

_cache: dict[str, Any] | None = None


def _load_all() -> dict[str, Any]:
    """Load settings from DB, merging over static defaults."""
    merged = dict(KNOWN_KEYS)  # start with defaults
    db = SessionLocal()
    try:
        rows = db.scalars(select(Setting)).all()
        for row in rows:
            if row.key not in KNOWN_KEYS:
                continue
            try:
                merged[row.key] = json.loads(row.value)
            except (json.JSONDecodeError, TypeError):
                merged[row.key] = row.value
    finally:
        db.close()
    return merged


def all_settings() -> dict[str, Any]:
    """Return the current effective settings (cached after first read)."""
    global _cache
    if _cache is None:
        _cache = _load_all()
    return dict(_cache)


def get(key: str) -> Any:
    return all_settings().get(key, KNOWN_KEYS.get(key))


def update_many(updates: dict[str, Any]) -> dict[str, Any]:
    """Persist a batch of updates, refresh the cache, return effective settings.

    Unknown keys are ignored (with a log warning). Values are JSON-encoded.
    """
    global _cache
    db = SessionLocal()
    try:
        for key, value in updates.items():
            if key not in KNOWN_KEYS:
                logger.warning("ignoring unknown setting key: %s", key)
                continue
            encoded = json.dumps(value)
            row = db.get(Setting, key)
            if row is None:
                db.add(Setting(key=key, value=encoded))
            else:
                row.value = encoded
        db.commit()
    finally:
        db.close()
    _cache = _load_all()  # invalidate + reload
    # Re-apply to singletons that read config at construction time.
    _reapply_to_singletons()
    return dict(_cache)


def reset_cache() -> None:
    """Force a reload on next read. Called on app startup after tables exist."""
    global _cache
    _cache = None


def _reapply_to_singletons() -> None:
    """Push new translator settings into the live translator singleton.

    ASR is per-session (created on the fly by get_asr_client), so it picks up
    new settings automatically. The translator was built once, so we rebuild
    it if its config changed.
    """
    from app.services import translator as _translator

    _translator._translator = None  # force rebuild on next get_translator()
