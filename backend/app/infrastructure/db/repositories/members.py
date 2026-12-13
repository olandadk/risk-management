"""Tenantmedlemmer: `users` + `tenant_user_roles` (04 TenantMember; F4-01/F4-02).

`TenantMember.id` = `users.id`; `version` = `users.row_version`. Rollen er `tenant_admin`, hvis
der findes en sådan række, ellers `member` (samme regel som `resolve_identity_tenants`).
Repositoryet vedligeholder præcis én rollerække pr. medlem.
"""

import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import (
    Select,
    String,
    and_,
    cast,
    delete,
    exists,
    func,
    insert,
    literal,
    select,
    text,
    tuple_,
    update,
)
from sqlalchemy.dialects.postgresql import JSONB

from app.infrastructure.db.enums import TenantRole, UserStatus
from app.infrastructure.db.models import (
    IdempotencyKey,
    Tenant,
    TenantUserRole,
    User,
    UserAnonymizationEvent,
)
from app.infrastructure.db.repository import CasOutcome, CasResult
from app.infrastructure.db.tenant_session import TenantSession

# Transaktionslokal mutex for ændringer af tenantadministratorer (F4-07).
_ADMIN_LOCK = text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))")


@dataclass(frozen=True, slots=True)
class TenantMemberRecord:
    user_id: uuid.UUID
    display_name: str
    email: str | None
    status: UserStatus
    role: TenantRole
    created_at: datetime
    version: int

    @property
    def is_active(self) -> bool:
        return self.status == UserStatus.ACTIVE


class TenantMemberRepository:
    def __init__(self, tx: TenantSession) -> None:
        self._tx = tx

    @property
    def _tenant_id(self) -> uuid.UUID:
        return self._tx.scope.tenant_id

    def _is_admin(self) -> Any:
        return exists().where(
            TenantUserRole.tenant_id == User.tenant_id,
            TenantUserRole.user_id == User.id,
            TenantUserRole.role == TenantRole.TENANT_ADMIN,
        )

    def _select(self) -> Select[Any]:
        return select(
            User.id,
            User.display_name,
            User.email,
            User.status,
            User.created_at,
            User.row_version,
            self._is_admin().label("is_admin"),
        ).where(User.tenant_id == self._tenant_id)

    @staticmethod
    def _record(row: Any) -> TenantMemberRecord:
        return TenantMemberRecord(
            user_id=row.id,
            display_name=row.display_name,
            email=row.email,
            status=UserStatus(row.status),
            role=TenantRole.TENANT_ADMIN if row.is_admin else TenantRole.MEMBER,
            created_at=row.created_at,
            version=int(row.row_version),
        )

    async def list_page(
        self, limit: int, after: tuple[str, uuid.UUID] | None
    ) -> list[TenantMemberRecord]:
        """Keyset-side sorteret på (display_name, id); returnerer op til `limit + 1` rækker."""
        stmt = self._select()
        if after is not None:
            stmt = stmt.where(
                tuple_(User.display_name, User.id) > tuple_(literal(after[0]), literal(after[1]))
            )
        stmt = stmt.order_by(User.display_name, User.id).limit(limit + 1)
        rows = (await self._tx.session.execute(stmt)).all()
        return [self._record(r) for r in rows]

    async def get(self, user_id: uuid.UUID) -> TenantMemberRecord | None:
        row = (await self._tx.session.execute(self._select().where(User.id == user_id))).first()
        return None if row is None else self._record(row)

    async def is_active_user(self, user_id: uuid.UUID) -> bool:
        found = await self._tx.session.scalar(
            select(User.id).where(
                User.tenant_id == self._tenant_id,
                User.id == user_id,
                User.status == UserStatus.ACTIVE,
            )
        )
        return found is not None

    async def identity_exists(self, entra_tenant_id: uuid.UUID, entra_object_id: uuid.UUID) -> bool:
        found = await self._tx.session.scalar(
            select(User.id).where(
                User.tenant_id == self._tenant_id,
                User.entra_tenant_id == entra_tenant_id,
                User.entra_object_id == entra_object_id,
            )
        )
        return found is not None

    async def entra_directory_id(self) -> uuid.UUID | None:
        result: uuid.UUID | None = await self._tx.session.scalar(
            select(Tenant.entra_directory_id).where(Tenant.id == self._tenant_id)
        )
        return result

    async def lock_admin_changes(self) -> None:
        """Serialisér ændringer, der kan fjerne tenantadministratorer (F4-07)."""
        await self._tx.session.execute(_ADMIN_LOCK, {"key": f"tenant-admins:{self._tenant_id}"})

    async def active_admin_ids(self) -> Sequence[uuid.UUID]:
        rows = await self._tx.session.scalars(
            select(User.id).where(
                User.tenant_id == self._tenant_id,
                User.status == UserStatus.ACTIVE,
                self._is_admin(),
            )
        )
        return list(rows)

    async def create(
        self,
        *,
        entra_tenant_id: uuid.UUID,
        entra_object_id: uuid.UUID,
        display_name: str,
        email: str | None,
        role: TenantRole,
        granted_by: uuid.UUID,
    ) -> uuid.UUID:
        user = User(
            tenant_id=self._tenant_id,
            entra_tenant_id=entra_tenant_id,
            entra_object_id=entra_object_id,
            display_name=display_name,
            email=email,
        )
        self._tx.session.add(user)
        await self._tx.session.flush()
        self._tx.session.add(
            TenantUserRole(
                tenant_id=self._tenant_id, user_id=user.id, role=role, granted_by=granted_by
            )
        )
        await self._tx.session.flush()
        return user.id

    async def update_if_version(
        self, user_id: uuid.UUID, expected_version: int, values: Mapping[str, Any]
    ) -> CasResult:
        """Atomisk CAS på `users.row_version` (ADR-0001). Uden værdier »touches« rækken, så
        versionen også øges ved ren rolleændring (F4-01)."""
        allowed = {"status", "deactivated_at"}
        if set(values) - allowed:
            raise ValueError("Kun status/deactivated_at kan sættes")
        assignments: dict[str, Any] = dict(values) or {"display_name": User.display_name}
        new_version = await self._tx.session.scalar(
            update(User)
            .where(
                User.tenant_id == self._tenant_id,
                User.id == user_id,
                User.row_version == expected_version,
            )
            .values(**assignments)
            .returning(User.row_version)
            .execution_options(synchronize_session=False)
        )
        if new_version is not None:
            return CasResult(CasOutcome.UPDATED, int(new_version))
        current = await self._tx.session.scalar(
            select(User.row_version).where(User.tenant_id == self._tenant_id, User.id == user_id)
        )
        return CasResult(CasOutcome.NOT_FOUND if current is None else CasOutcome.VERSION_MISMATCH)

    async def set_role(self, user_id: uuid.UUID, role: TenantRole, granted_by: uuid.UUID) -> None:
        """Erstat medlemmets rollerække (én række pr. medlem, F4-02)."""
        await self._tx.session.execute(
            delete(TenantUserRole).where(
                and_(TenantUserRole.tenant_id == self._tenant_id, TenantUserRole.user_id == user_id)
            )
        )
        self._tx.session.add(
            TenantUserRole(
                tenant_id=self._tenant_id, user_id=user_id, role=role, granted_by=granted_by
            )
        )
        await self._tx.session.flush()

    async def anonymize(
        self, user_id: uuid.UUID, *, display_name: str, performed_by: uuid.UUID, reason: str
    ) -> bool:
        """Irreversibel anonymisering (IAM-014, 02 ck_user_lifecycle/ck_anonymized_identity).

        E-mail og UPN fjernes, visningsnavnet erstattes (F12-02), og Entra-OID erstattes af en
        tilfældig UUID, så koblingen til identiteten brydes (F12-03). En aktiv profil deaktiveres
        samtidig. `users.id` bevares som anonym reference for historik og audit.
        Returnerer False, hvis profilen ikke findes eller allerede er anonymiseret.
        """
        updated = await self._tx.session.scalar(
            update(User)
            .where(
                User.tenant_id == self._tenant_id,
                User.id == user_id,
                User.status != UserStatus.ANONYMIZED,
            )
            .values(
                status=UserStatus.ANONYMIZED,
                anonymized_at=func.now(),
                deactivated_at=func.coalesce(User.deactivated_at, func.now()),
                email=None,
                user_principal_name=None,
                display_name=display_name,
                entra_object_id=func.gen_random_uuid(),
            )
            .returning(User.id)
            .execution_options(synchronize_session=False)
        )
        if updated is None:
            return False
        await self._tx.session.execute(
            insert(UserAnonymizationEvent).values(
                tenant_id=self._tenant_id,
                user_id=user_id,
                event_type="anonymized",
                reason=reason,
                performed_by=performed_by,
            )
        )
        return True

    async def scrub_stored_responses(
        self, user_id: uuid.UUID, *, display_name: str, email: str | None, label: str
    ) -> None:
        """Fjern personoplysninger fra gemte idempotenssvar (24 t TTL), der omtaler brugeren.

        Svarene bevares, så et retry med samme nøgle stadig afspilles uden ny mutation; kun
        JSON-strengværdierne for navn og e-mail erstattes (label hhv. null).
        """

        def json_token(value: str) -> Any:
            return cast(func.to_jsonb(literal(value, String)), String)

        body_text = cast(IdempotencyKey.response_body, String)
        replaced: Any = func.replace(body_text, json_token(display_name), json_token(label))
        if email:
            replaced = func.replace(replaced, json_token(email), literal("null", String))
        await self._tx.session.execute(
            update(IdempotencyKey)
            .where(
                IdempotencyKey.tenant_id == self._tenant_id,
                IdempotencyKey.response_body.is_not(None),
                body_text.contains(str(user_id)),
            )
            .values(response_body=cast(replaced, JSONB))
            .execution_options(synchronize_session=False)
        )

    async def now(self) -> datetime:
        value = await self._tx.session.scalar(select(func.now()))
        assert value is not None  # noqa: S101 – now() er aldrig NULL
        return value
