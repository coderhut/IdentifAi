from datetime import datetime
from typing import List, Optional

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database.connection import Base


class Person(Base):
    __tablename__ = "persons"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    embeddings: Mapped[List["Embedding"]] = relationship(
        "Embedding", back_populates="person", cascade="all, delete-orphan"
    )
    detection_logs: Mapped[List["DetectionLog"]] = relationship(
        "DetectionLog", back_populates="person"
    )
    alert_rules: Mapped[List["AlertRule"]] = relationship(
        "AlertRule", back_populates="person", cascade="all, delete-orphan"
    )
    alert_logs: Mapped[List["AlertLog"]] = relationship(
        "AlertLog", back_populates="person"
    )

    def __repr__(self) -> str:
        return f"<Person id={self.id} name={self.name!r}>"


class Embedding(Base):
    __tablename__ = "embeddings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    person_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("persons.id", ondelete="CASCADE"), nullable=False
    )
    # 512-dimensional ArcFace embedding stored as a PostgreSQL float array
    embedding: Mapped[List[float]] = mapped_column(ARRAY(Float), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    person: Mapped["Person"] = relationship("Person", back_populates="embeddings")

    def __repr__(self) -> str:
        return f"<Embedding id={self.id} person_id={self.person_id}>"


class DetectionLog(Base):
    __tablename__ = "detection_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    person_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("persons.id", ondelete="SET NULL"), nullable=True
    )
    # Denormalized name for fast log reads even after person deletion
    person_name: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    confidence: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    camera_id: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    source_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("video_sources.id", ondelete="SET NULL"), nullable=True
    )
    job_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("processing_jobs.id", ondelete="SET NULL"), nullable=True
    )
    detected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    person: Mapped[Optional["Person"]] = relationship(
        "Person", back_populates="detection_logs"
    )
    source: Mapped[Optional["VideoSource"]] = relationship(
        "VideoSource", back_populates="detection_logs"
    )
    job: Mapped[Optional["ProcessingJob"]] = relationship(
        "ProcessingJob", back_populates="detection_logs"
    )

    def __repr__(self) -> str:
        return f"<DetectionLog id={self.id} person={self.person_name!r} at={self.detected_at}>"


class AlertRule(Base):
    __tablename__ = "alert_rules"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    person_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("persons.id", ondelete="CASCADE"), nullable=False
    )
    label: Mapped[str] = mapped_column(String(200), nullable=True)
    cooldown_seconds: Mapped[int] = mapped_column(Integer, default=300)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    person: Mapped["Person"] = relationship("Person", back_populates="alert_rules")
    logs: Mapped[List["AlertLog"]] = relationship(
        "AlertLog", back_populates="rule", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"<AlertRule id={self.id} person_id={self.person_id} enabled={self.enabled}>"


class AlertLog(Base):
    __tablename__ = "alert_log"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    rule_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("alert_rules.id", ondelete="CASCADE"), nullable=False
    )
    person_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("persons.id", ondelete="SET NULL"), nullable=True
    )
    person_name: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    confidence: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    camera_id: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    source_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("video_sources.id", ondelete="SET NULL"), nullable=True
    )
    job_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("processing_jobs.id", ondelete="SET NULL"), nullable=True
    )
    fired_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    rule: Mapped["AlertRule"] = relationship("AlertRule", back_populates="logs")
    person: Mapped[Optional["Person"]] = relationship("Person", back_populates="alert_logs")
    source: Mapped[Optional["VideoSource"]] = relationship(
        "VideoSource", back_populates="alert_logs"
    )
    job: Mapped[Optional["ProcessingJob"]] = relationship(
        "ProcessingJob", back_populates="alert_logs"
    )

    def __repr__(self) -> str:
        return f"<AlertLog id={self.id} rule_id={self.rule_id} at={self.fired_at}>"


class VideoSource(Base):
    __tablename__ = "video_sources"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    source_type: Mapped[str] = mapped_column(String(30), nullable=False)
    uri: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    status: Mapped[str] = mapped_column(String(30), default="idle")
    inference_fps: Mapped[float] = mapped_column(Float, default=2.0)
    config_json: Mapped[dict] = mapped_column(JSON, default=dict)
    last_error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    latest_snapshot_path: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    detection_logs: Mapped[List["DetectionLog"]] = relationship(
        "DetectionLog", back_populates="source"
    )
    alert_logs: Mapped[List["AlertLog"]] = relationship(
        "AlertLog", back_populates="source"
    )
    jobs: Mapped[List["ProcessingJob"]] = relationship(
        "ProcessingJob", back_populates="source"
    )
    evidence: Mapped[List["EventEvidence"]] = relationship(
        "EventEvidence", back_populates="source"
    )

    def __repr__(self) -> str:
        return f"<VideoSource id={self.id} name={self.name!r} type={self.source_type}>"


class ProcessingJob(Base):
    __tablename__ = "processing_jobs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    source_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("video_sources.id", ondelete="SET NULL"), nullable=True
    )
    job_type: Mapped[str] = mapped_column(String(30), nullable=False)
    input_path: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(30), default="queued")
    progress: Mapped[float] = mapped_column(Float, default=0.0)
    frame_count: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    processed_frames: Mapped[int] = mapped_column(Integer, default=0)
    detections_count: Mapped[int] = mapped_column(Integer, default=0)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    source: Mapped[Optional["VideoSource"]] = relationship(
        "VideoSource", back_populates="jobs"
    )
    detection_logs: Mapped[List["DetectionLog"]] = relationship(
        "DetectionLog", back_populates="job"
    )
    alert_logs: Mapped[List["AlertLog"]] = relationship(
        "AlertLog", back_populates="job"
    )
    evidence: Mapped[List["EventEvidence"]] = relationship(
        "EventEvidence", back_populates="job"
    )

    def __repr__(self) -> str:
        return f"<ProcessingJob id={self.id} type={self.job_type} status={self.status}>"


class EventEvidence(Base):
    __tablename__ = "event_evidence"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    detection_log_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("detection_logs.id", ondelete="CASCADE"), nullable=True
    )
    source_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("video_sources.id", ondelete="SET NULL"), nullable=True
    )
    job_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("processing_jobs.id", ondelete="SET NULL"), nullable=True
    )
    person_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("persons.id", ondelete="SET NULL"), nullable=True
    )
    person_name: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    confidence: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    camera_id: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    face_crop_path: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    frame_path: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    source: Mapped[Optional["VideoSource"]] = relationship(
        "VideoSource", back_populates="evidence"
    )
    job: Mapped[Optional["ProcessingJob"]] = relationship(
        "ProcessingJob", back_populates="evidence"
    )

    def __repr__(self) -> str:
        return f"<EventEvidence id={self.id} person={self.person_name!r}>"
