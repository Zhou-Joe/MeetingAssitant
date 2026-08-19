"""Database models.

Schema mirrors PLAN.md §6. Defined early so the scaffold is end-to-end wired,
but routers only surface a subset in Phase 0 (health + meetings list).
"""

from datetime import datetime
from typing import Literal, Optional

from sqlalchemy import DateTime, Float, ForeignKey, Integer, LargeBinary, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


class Meeting(Base):
    __tablename__ = "meetings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    ended_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    # live | processing | done
    status: Mapped[str] = mapped_column(String(20), default="live")
    audio_path: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    series_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("meeting_series.id"), nullable=True
    )

    utterances: Mapped[list["Utterance"]] = relationship(
        back_populates="meeting", cascade="all, delete-orphan"
    )
    series: Mapped[Optional["MeetingSeries"]] = relationship(back_populates="meetings")


class MeetingSeries(Base):
    """A grouping for recurring meetings (e.g. 'Weekly Standup')."""

    __tablename__ = "meeting_series"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    # Recurrence: "weekly" | "biweekly" | "monthly" | NULL (irregular).
    # Drives the automatic title suffix (W## / B## / YYYY-MM) on new meetings.
    frequency: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    meetings: Mapped[list["Meeting"]] = relationship(back_populates="series")


class Utterance(Base):
    __tablename__ = "utterances"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    meeting_id: Mapped[int] = mapped_column(ForeignKey("meetings.id"), nullable=False)
    seq: Mapped[int] = mapped_column(Integer, nullable=False)
    start_ts: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    end_ts: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    # en | zh | mixed | unknown (auto-detected)
    lang: Mapped[str] = mapped_column(String(10), default="unknown")
    translation: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    speaker_label: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    is_final: Mapped[bool] = mapped_column(default=True)

    meeting: Mapped["Meeting"] = relationship(back_populates="utterances")


class Speaker(Base):
    __tablename__ = "speakers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    color: Mapped[str] = mapped_column(String(7), default="#6b7280")  # hex
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    voiceprints: Mapped[list["Voiceprint"]] = relationship(
        back_populates="speaker", cascade="all, delete-orphan"
    )


class Voiceprint(Base):
    __tablename__ = "voiceprints"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    speaker_id: Mapped[int] = mapped_column(ForeignKey("speakers.id"), nullable=False)
    # CAM++ embedding blob (numpy → bytes)
    embedding: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    sample_path: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    speaker: Mapped["Speaker"] = relationship(back_populates="voiceprints")


class Setting(Base):
    """Key-value application settings, editable from the UI.

    A single row keyed table — values are JSON-encoded strings so we can store
    strings, bools, ints, etc. without a schema change per setting.
    """

    __tablename__ = "settings"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[str] = mapped_column(Text, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )
