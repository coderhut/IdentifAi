from datetime import datetime
from typing import List, Optional

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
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
    detected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    person: Mapped[Optional["Person"]] = relationship(
        "Person", back_populates="detection_logs"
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
    fired_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    rule: Mapped["AlertRule"] = relationship("AlertRule", back_populates="logs")
    person: Mapped[Optional["Person"]] = relationship("Person", back_populates="alert_logs")

    def __repr__(self) -> str:
        return f"<AlertLog id={self.id} rule_id={self.rule_id} at={self.fired_at}>"
