from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


class Device(Base):
    """One row per IoT device — mirrors the columns of the master dataset CSV."""

    __tablename__ = "devices"

    device_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    # Row position in the source CSV — keeps list/export order identical to what the dashboard showed before.
    seq: Mapped[int] = mapped_column(Integer, unique=True)
    device_type: Mapped[str] = mapped_column(String(64), index=True)
    customer: Mapped[str] = mapped_column(String(128), index=True)
    locality: Mapped[str] = mapped_column(String(64))
    city: Mapped[str] = mapped_column(String(64), index=True)
    firmware: Mapped[str] = mapped_column(String(32))
    applet: Mapped[str] = mapped_column(String(32))
    status: Mapped[str] = mapped_column(String(32), index=True)
    security: Mapped[str] = mapped_column(String(32), index=True)
    issue_category: Mapped[str] = mapped_column(String(32), index=True)

    # Issue / network block — blank ('' or NULL) for devices with no active issue.
    bts: Mapped[str] = mapped_column(String(32), default="")
    problem: Mapped[str] = mapped_column(String(64), default="")
    severity: Mapped[str] = mapped_column(String(16), default="")
    affected_meters: Mapped[int | None] = mapped_column(Integer)
    sinr: Mapped[float | None] = mapped_column(Float)
    rsrp: Mapped[float | None] = mapped_column(Float)
    rssi: Mapped[float | None] = mapped_column(Float)
    rsrq: Mapped[float | None] = mapped_column(Float)
    transport: Mapped[str] = mapped_column(String(32), default="")

    applet_update_status: Mapped[str] = mapped_column(String(32))
    applet_action: Mapped[str] = mapped_column(String(16), index=True)
    last_reported: Mapped[datetime | None] = mapped_column(DateTime)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    history: Mapped[list["DeviceStatusHistory"]] = relationship(
        back_populates="device", cascade="all, delete-orphan", passive_deletes=True
    )


class DeviceStatusHistory(Base):
    """Audit trail: every change to a device's status / security is recorded here."""

    __tablename__ = "device_status_history"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    device_id: Mapped[str] = mapped_column(
        ForeignKey("devices.device_id", ondelete="CASCADE"), index=True
    )
    field: Mapped[str] = mapped_column(String(32))
    old_value: Mapped[str | None] = mapped_column(String(64))
    new_value: Mapped[str] = mapped_column(String(64))
    changed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
    changed_by: Mapped[str] = mapped_column(String(64), default="system")
    note: Mapped[str | None] = mapped_column(Text)

    device: Mapped[Device] = relationship(back_populates="history")


ROLES = ("admin", "operator", "viewer")
WRITE_ROLES = ("admin", "operator")


class User(Base):
    """Dashboard login. Passwords are stored only as bcrypt hashes."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    # Stored lower-cased; login is case-insensitive on the user ID. 64 chars to fit
    # device_status_history.changed_by, where it's recorded on every change.
    username: Mapped[str] = mapped_column(String(64), unique=True)
    full_name: Mapped[str] = mapped_column(String(128))
    role: Mapped[str] = mapped_column(String(16), default="operator")
    password_hash: Mapped[str] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
