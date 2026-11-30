"""Append-only audit log: who changed what, with the values before and after."""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Query
from pydantic import BaseModel
from sqlalchemy import inspect, select
from sqlalchemy.orm import Session

from kinsenas.auth import DbSession, Owner
from kinsenas.models import AuditLog, User

router = APIRouter(prefix="/api/v1/audit")


def snapshot(row) -> dict:
    """A row's columns as JSON-safe values (Decimal and dates become strings)."""
    out = {}
    for col in inspect(row).mapper.column_attrs:
        v = getattr(row, col.key)
        if isinstance(v, Decimal | date | datetime | uuid.UUID):
            v = str(v)
        out[col.key] = v
    return out


def record(
    session: Session,
    actor: User,
    action: str,
    row,
    before: dict | None = None,
    after: dict | None = None,
) -> None:
    """Add an audit entry in the caller's transaction, so it commits or rolls back with it."""
    session.add(
        AuditLog(
            business_id=actor.business_id,
            actor_user_id=actor.id,
            action=action,
            entity_type=row.__tablename__,
            entity_id=row.id,
            before=before,
            after=after,
        )
    )


class AuditOut(BaseModel):
    id: uuid.UUID
    actor_user_id: uuid.UUID | None
    action: str
    entity_type: str
    entity_id: uuid.UUID
    before: dict | None
    after: dict | None
    at: datetime


@router.get("")
def list_audit(
    owner: Owner,
    session: DbSession,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[AuditOut]:
    rows = session.scalars(
        select(AuditLog)
        .where(AuditLog.business_id == owner.business_id)
        .order_by(AuditLog.at.desc(), AuditLog.id)
        .limit(limit)
        .offset(offset)
    )
    return [AuditOut.model_validate(r, from_attributes=True) for r in rows]
