"""Opfølgningslog og dokumentlinks (02 `follow_up_entries`, `document_links`).

Opfølgningsposter er append-only (trigger `trg_follow_up_immutable`; FOL-010/FOL-011).
Dokumentlinks er eksterne HTTPS-links; indholdet hentes aldrig (DOC-002, F7-07).
"""

import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import delete, insert, literal, select, tuple_

from app.infrastructure.db.enums import FollowUpType, UserStatus
from app.infrastructure.db.models import DocumentLink, FollowUpEntry, User
from app.infrastructure.db.repositories.risks import UserRecord
from app.infrastructure.db.tenant_session import TenantSession


@dataclass(frozen=True, slots=True)
class FollowUpRecord:
    id: uuid.UUID
    risk_id: uuid.UUID
    entry_type: FollowUpType
    text: str
    created_at: datetime
    created_by: UserRecord


@dataclass(frozen=True, slots=True)
class DocumentLinkRecord:
    id: uuid.UUID
    risk_id: uuid.UUID
    title: str
    url: str
    document_type: str | None
    created_at: datetime
    created_by: UserRecord


def _user(row: Any) -> UserRecord:
    return UserRecord(
        id=row.user_id,
        display_name=row.user_display_name,
        email=row.user_email,
        is_active=UserStatus(row.user_status) == UserStatus.ACTIVE,
    )


def _user_columns() -> tuple[Any, ...]:
    return (
        User.id.label("user_id"),
        User.display_name.label("user_display_name"),
        User.email.label("user_email"),
        User.status.label("user_status"),
    )


class FollowUpRepository:
    def __init__(self, tx: TenantSession) -> None:
        self._tx = tx

    @property
    def _tenant_id(self) -> uuid.UUID:
        return self._tx.scope.tenant_id

    def _select(self) -> Any:
        f = FollowUpEntry
        return (
            select(f.id, f.risk_id, f.entry_type, f.body, f.created_at, *_user_columns())
            .join(User, (User.tenant_id == f.tenant_id) & (User.id == f.created_by))
            .where(f.tenant_id == self._tenant_id)
        )

    @staticmethod
    def _record(row: Any) -> FollowUpRecord:
        return FollowUpRecord(
            id=row.id,
            risk_id=row.risk_id,
            entry_type=FollowUpType(row.entry_type),
            text=row.body,
            created_at=row.created_at,
            created_by=_user(row),
        )

    async def list_for_risk(
        self, risk_id: uuid.UUID, limit: int, after: tuple[datetime, uuid.UUID] | None
    ) -> list[FollowUpRecord]:
        """UX-011: omvendt kronologisk (nyeste først)."""
        f = FollowUpEntry
        stmt = self._select().where(f.risk_id == risk_id)
        if after is not None:
            stmt = stmt.where(
                tuple_(f.created_at, f.id) < tuple_(literal(after[0]), literal(after[1]))
            )
        stmt = stmt.order_by(f.created_at.desc(), f.id.desc()).limit(limit + 1)
        return [self._record(r) for r in (await self._tx.session.execute(stmt)).all()]

    async def get(self, entry_id: uuid.UUID) -> FollowUpRecord | None:
        row = (
            await self._tx.session.execute(self._select().where(FollowUpEntry.id == entry_id))
        ).first()
        return self._record(row) if row is not None else None

    async def create(
        self, risk_id: uuid.UUID, entry_type: FollowUpType, text: str, actor_user_id: uuid.UUID
    ) -> uuid.UUID:
        stmt = (
            insert(FollowUpEntry)
            .values(
                tenant_id=self._tenant_id,
                risk_id=risk_id,
                entry_type=entry_type,
                body=text,
                created_by=actor_user_id,
            )
            .returning(FollowUpEntry.id)
        )
        return (await self._tx.session.execute(stmt)).scalar_one()


class DocumentLinkRepository:
    def __init__(self, tx: TenantSession) -> None:
        self._tx = tx

    @property
    def _tenant_id(self) -> uuid.UUID:
        return self._tx.scope.tenant_id

    def _select(self) -> Any:
        d = DocumentLink
        return (
            select(d.id, d.risk_id, d.title, d.url, d.document_type, d.created_at, *_user_columns())
            .join(User, (User.tenant_id == d.tenant_id) & (User.id == d.created_by))
            .where(d.tenant_id == self._tenant_id)
        )

    @staticmethod
    def _record(row: Any) -> DocumentLinkRecord:
        return DocumentLinkRecord(
            id=row.id,
            risk_id=row.risk_id,
            title=row.title,
            url=row.url,
            document_type=row.document_type,
            created_at=row.created_at,
            created_by=_user(row),
        )

    async def list_for_risk(
        self, risk_id: uuid.UUID, limit: int, after: tuple[datetime, uuid.UUID] | None
    ) -> list[DocumentLinkRecord]:
        """Ældste først (02 `ix_document_links_risk`)."""
        d = DocumentLink
        stmt = self._select().where(d.risk_id == risk_id)
        if after is not None:
            stmt = stmt.where(
                tuple_(d.created_at, d.id) > tuple_(literal(after[0]), literal(after[1]))
            )
        stmt = stmt.order_by(d.created_at, d.id).limit(limit + 1)
        return [self._record(r) for r in (await self._tx.session.execute(stmt)).all()]

    async def get(self, risk_id: uuid.UUID, link_id: uuid.UUID) -> DocumentLinkRecord | None:
        row = (
            await self._tx.session.execute(
                self._select().where(DocumentLink.id == link_id, DocumentLink.risk_id == risk_id)
            )
        ).first()
        return self._record(row) if row is not None else None

    async def create(
        self,
        risk_id: uuid.UUID,
        title: str,
        url: str,
        document_type: str | None,
        actor_user_id: uuid.UUID,
    ) -> uuid.UUID:
        stmt = (
            insert(DocumentLink)
            .values(
                tenant_id=self._tenant_id,
                risk_id=risk_id,
                title=title,
                url=url,
                document_type=document_type,
                created_by=actor_user_id,
            )
            .returning(DocumentLink.id)
        )
        return (await self._tx.session.execute(stmt)).scalar_one()

    async def delete(self, link_id: uuid.UUID) -> None:
        await self._tx.session.execute(
            delete(DocumentLink).where(
                DocumentLink.tenant_id == self._tenant_id, DocumentLink.id == link_id
            )
        )
