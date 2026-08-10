"""FastAPI application entrypoint."""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.db import Base, engine
from app.routers import meetings, settings_router, speakers, stream


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Create tables on startup (fine for SQLite/dev; use Alembic in prod).
    Base.metadata.create_all(bind=engine)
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


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
