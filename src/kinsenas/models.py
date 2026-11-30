"""Database tables (SPEC section 5). Money is NUMERIC(12,2), read back as Decimal."""

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from kinsenas.db import Base


def _id() -> Mapped[uuid.UUID]:
    # Random UUIDs, not 1, 2, 3, so nobody can guess other businesses' record IDs.
    return mapped_column(primary_key=True, default=uuid.uuid4)


def _created_at() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), server_default=func.now())


class Business(Base):
    __tablename__ = "businesses"
    __table_args__ = (
        CheckConstraint("pay_frequency IN ('monthly', 'semi_monthly')", name="pay_frequency"),
    )

    id: Mapped[uuid.UUID] = _id()
    name: Mapped[str] = mapped_column(String(200))
    pay_frequency: Mapped[str] = mapped_column(String(20))
    created_at: Mapped[datetime] = _created_at()


class User(Base):
    __tablename__ = "users"
    __table_args__ = (CheckConstraint("role IN ('owner', 'employee')", name="role"),)

    id: Mapped[uuid.UUID] = _id()
    email: Mapped[str] = mapped_column(String(320), unique=True)  # stored lowercase
    password_hash: Mapped[str] = mapped_column(String(200))
    role: Mapped[str] = mapped_column(String(20))
    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("businesses.id"), index=True)
    # Set for employee accounts: the employee record this login belongs to.
    employee_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("employees.id", use_alter=True, name="fk_users_employee_id"),
        unique=True,
    )
    is_active: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = _created_at()


class RefreshToken(Base):
    __tablename__ = "refresh_tokens"

    id: Mapped[uuid.UUID] = _id()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)  # SHA-256, never the token
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    replaced_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("refresh_tokens.id"))
    created_at: Mapped[datetime] = _created_at()


class Employee(Base):
    __tablename__ = "employees"
    __table_args__ = (
        CheckConstraint("rate > 0", name="rate_positive"),
        CheckConstraint("pay_type IN ('monthly', 'daily')", name="pay_type"),
        # DOLE factor: required for daily-rate workers, absent for monthly-rate ones.
        CheckConstraint(
            "(pay_type = 'daily' AND emr_days IN (395, 313, 305, 261, 253))"
            " OR (pay_type = 'monthly' AND emr_days IS NULL)",
            name="emr_days",
        ),
    )

    id: Mapped[uuid.UUID] = _id()
    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("businesses.id"), index=True)
    full_name: Mapped[str] = mapped_column(String(200))
    pay_type: Mapped[str] = mapped_column(String(10))
    rate: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    emr_days: Mapped[int | None]
    is_mwe: Mapped[bool] = mapped_column(default=False)
    hired_on: Mapped[date]
    is_active: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = _created_at()


class Invite(Base):
    __tablename__ = "invites"

    id: Mapped[uuid.UUID] = _id()
    employee_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("employees.id"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = _created_at()


class PayrollRun(Base):
    __tablename__ = "payroll_runs"
    __table_args__ = (
        CheckConstraint("status IN ('draft', 'review', 'approved', 'voided')", name="status"),
        CheckConstraint("cutoff IS NULL OR cutoff IN (1, 2)", name="cutoff"),
        CheckConstraint("period_start <= period_end", name="period_order"),
        # Same key twice = the same request retried, so it must find the first run.
        UniqueConstraint("business_id", "idempotency_key", name="uq_run_idempotency_key"),
        # At most one live run per business and period, whatever the key. Voided runs don't count.
        Index(
            "uq_run_active_period",
            "business_id",
            "period_start",
            "period_end",
            unique=True,
            postgresql_where=text("status <> 'voided'"),
        ),
    )

    id: Mapped[uuid.UUID] = _id()
    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("businesses.id"), index=True)
    period_start: Mapped[date]
    period_end: Mapped[date]
    cutoff: Mapped[int | None]
    pay_date: Mapped[date]
    status: Mapped[str] = mapped_column(String(10), default="draft")
    idempotency_key: Mapped[str] = mapped_column(String(100))
    created_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    approved_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    voided_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    voided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    void_reason: Mapped[str | None] = mapped_column(String(500))
    created_at: Mapped[datetime] = _created_at()


class RunInput(Base):
    __tablename__ = "run_inputs"
    __table_args__ = (
        UniqueConstraint("run_id", "employee_id"),
        CheckConstraint("days_worked >= 0", name="days_worked"),
    )

    id: Mapped[uuid.UUID] = _id()
    run_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("payroll_runs.id"))
    employee_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("employees.id"))
    days_worked: Mapped[Decimal] = mapped_column(Numeric(5, 2))


class Payslip(Base):
    __tablename__ = "payslips"
    __table_args__ = (UniqueConstraint("run_id", "employee_id"),)

    id: Mapped[uuid.UUID] = _id()
    run_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("payroll_runs.id"))
    employee_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("employees.id"), index=True)
    # Snapshot of what the pay was computed from, so later employee edits never change it.
    full_name: Mapped[str] = mapped_column(String(200))
    pay_type: Mapped[str] = mapped_column(String(10))
    rate: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    days_worked: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    gross: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    sss: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    philhealth: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    pagibig: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    taxable: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    withholding_tax: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    net: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    rate_versions: Mapped[dict] = mapped_column(JSONB)
    created_at: Mapped[datetime] = _created_at()


class AuditLog(Base):
    """Append-only. A database trigger (see migrations) refuses UPDATE and DELETE."""

    __tablename__ = "audit_log"

    id: Mapped[uuid.UUID] = _id()
    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("businesses.id"), index=True)
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    action: Mapped[str] = mapped_column(String(50))
    entity_type: Mapped[str] = mapped_column(String(50))
    entity_id: Mapped[uuid.UUID]
    before: Mapped[dict | None] = mapped_column(JSONB)
    after: Mapped[dict | None] = mapped_column(JSONB)
    # clock_timestamp(), not now(): entries made in one transaction still get distinct times.
    at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )
