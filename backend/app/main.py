"""FastAPI application entrypoint."""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pathlib import Path

from app.config import settings
from app.db import Base, engine
from app.routers import meetings, series, settings_router, speakers, stream


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Create tables on startup (fine for SQLite/dev; use Alembic in prod).
    Base.metadata.create_all(bind=engine)
    # Lightweight migrations for columns added after first deployment
    # (create_all only creates missing TABLES, never missing COLUMNS).
    from sqlalchemy import text

    with engine.connect() as conn:
        try:
            conn.execute(
                text("ALTER TABLE meeting_series ADD COLUMN frequency VARCHAR(20)")
            )
            conn.commit()
        except Exception:
            pass  # column already exists
    # Load user settings from DB into the runtime cache.
    from app import runtime

    runtime.reset_cache()
    _ = runtime.all_settings()
    yield


app = FastAPI(
    title="MeetingAssistant API",
    version="0.1.0",
    lifespan=lifespan,
)

# Allow the Vite dev server (5173) to call the API during development.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(meetings.router)
app.include_router(stream.router)
app.include_router(settings_router.router)
app.include_router(speakers.router)
app.include_router(series.router)


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/audio/{meeting_id}")
def get_audio(meeting_id: int) -> FileResponse:
    """Serve the saved WAV for a meeting (for playback in the detail view)."""
    path = settings.audio_storage_path / f"meeting-{meeting_id}.wav"
    if not path.exists():
        from fastapi import HTTPException

        raise HTTPException(404, "Audio not found for this meeting.")
    return FileResponse(str(path), media_type="audio/wav")
