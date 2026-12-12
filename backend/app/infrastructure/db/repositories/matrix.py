"""Matrixkonfigurationer og uforanderlige versioner (02 `matrix_*`; MAT-010–MAT-023).

En publiceret version oprettes som kladde med 10 labels og 25 celler og publiceres i samme
transaktion; 02 `validate_matrix_version_change` kræver præcis 25 celler og 10 labels. Herefter
er versionen og dens komponenter uforanderlige (02 triggere). Farven ligger kun i cellen.
"""

import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import func, select, text, update

from app.infrastructure.db.enums import MatrixDimension, MatrixVersionStatus, RiskZone, UserStatus
from app.infrastructure.db.models import (
    MatrixCell,
    MatrixConfiguration,
    MatrixLevelLabel,
    MatrixVersion,
    User,
)
from app.infrastructure.db.tenant_session import TenantSession

# Transaktionslokal mutex pr. tenant/konfiguration (samtidig publicering, F5-09; seeding, F5-01).
_LOCK = text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))")


@dataclass(frozen=True, slots=True)
class LevelRow:
    dimension: MatrixDimension
    level: int
    label_da: str
    label_en: str
    description_da: str | None
    description_en: str | None


@dataclass(frozen=True, slots=True)
class CreatorRecord:
    id: uuid.UUID
    display_name: str
    email: str | None
    is_active: bool


@dataclass(frozen=True, slots=True)
class MatrixVersionRecord:
    id: uuid.UUID
    configuration_id: uuid.UUID
    unit_id: uuid.UUID | None
    version_no: int
    created_at: datetime
    published_at: datetime
    created_by: CreatorRecord
    levels: tuple[LevelRow, ...]
    cells: tuple[tuple[int, int, RiskZone], ...]


class MatrixRepository:
    def __init__(self, tx: TenantSession) -> None:
        self._tx = tx

    @property
    def _tenant_id(self) -> uuid.UUID:
        return self._tx.scope.tenant_id

    async def lock(self, purpose: str) -> None:
        await self._tx.session.execute(_LOCK, {"key": f"matrix:{self._tenant_id}:{purpose}"})

    async def tenant_configuration_exists(self) -> bool:
        """Markør for F5-01: tenanten har (eller har haft) en tenantniveau-konfiguration."""
        found = await self._tx.session.scalar(
            select(MatrixConfiguration.id)
            .where(
                MatrixConfiguration.tenant_id == self._tenant_id,
                MatrixConfiguration.unit_id.is_(None),
            )
            .limit(1)
        )
        return found is not None

    async def active_configuration(self, unit_id: uuid.UUID | None) -> uuid.UUID | None:
        """Aktiv konfiguration for tenanten (`unit_id=None`) eller enheden (02 uq_active_*)."""
        c = MatrixConfiguration
        found = await self._tx.session.scalar(
            select(c.id).where(
                c.tenant_id == self._tenant_id,
                c.is_active.is_(True),
                c.unit_id.is_(None) if unit_id is None else c.unit_id == unit_id,
            )
        )
        return None if found is None else uuid.UUID(str(found))

    async def create_configuration(
        self, unit_id: uuid.UUID | None, name: str, actor_user_id: uuid.UUID
    ) -> uuid.UUID:
        configuration = MatrixConfiguration(
            tenant_id=self._tenant_id,
            unit_id=unit_id,
            name=name,
            created_by=actor_user_id,
            updated_by=actor_user_id,
        )
        self._tx.session.add(configuration)
        await self._tx.session.flush()
        return configuration.id

    async def deactivate_configuration(
        self, configuration_id: uuid.UUID, actor_user_id: uuid.UUID
    ) -> None:
        """F5-03: lokal konfiguration deaktiveres; versionerne bevares til historik (MAT-023)."""
        await self._tx.session.execute(
            update(MatrixConfiguration)
            .where(
                MatrixConfiguration.tenant_id == self._tenant_id,
                MatrixConfiguration.id == configuration_id,
            )
            .values(is_active=False, updated_by=actor_user_id)
            .execution_options(synchronize_session=False)
        )

    async def latest_published_id(self, configuration_id: uuid.UUID) -> uuid.UUID | None:
        v = MatrixVersion
        found = await self._tx.session.scalar(
            select(v.id)
            .where(
                v.tenant_id == self._tenant_id,
                v.configuration_id == configuration_id,
                v.status == MatrixVersionStatus.PUBLISHED,
            )
            .order_by(v.version_no.desc())
            .limit(1)
        )
        return None if found is None else uuid.UUID(str(found))

    async def effective_version_id(self, unit_id: uuid.UUID) -> uuid.UUID | None:
        """Samme opslag som vurderinger bruger (02 effective_matrix_version_id, F5-13)."""
        found = await self._tx.session.scalar(
            select(func.risk_management.effective_matrix_version_id(self._tenant_id, unit_id))
        )
        return None if found is None else uuid.UUID(str(found))

    async def publish(
        self,
        configuration_id: uuid.UUID,
        levels: list[LevelRow],
        cells: list[tuple[int, int, RiskZone]],
        actor_user_id: uuid.UUID,
    ) -> uuid.UUID:
        """Ny version = højeste `version_no` + 1, publiceret med præcis 25 celler og 10 labels."""
        session = self._tx.session
        await self.lock(f"config:{configuration_id}")
        current = await session.scalar(
            select(func.max(MatrixVersion.version_no)).where(
                MatrixVersion.tenant_id == self._tenant_id,
                MatrixVersion.configuration_id == configuration_id,
            )
        )
        version = MatrixVersion(
            tenant_id=self._tenant_id,
            configuration_id=configuration_id,
            version_no=int(current or 0) + 1,
            created_by=actor_user_id,
        )
        session.add(version)
        await session.flush()
        session.add_all(
            MatrixLevelLabel(
                tenant_id=self._tenant_id,
                matrix_version_id=version.id,
                dimension=level.dimension,
                level=level.level,
                label_da=level.label_da,
                label_en=level.label_en,
                description_da=level.description_da,
                description_en=level.description_en,
            )
            for level in levels
        )
        session.add_all(
            MatrixCell(
                tenant_id=self._tenant_id,
                matrix_version_id=version.id,
                probability=probability,
                impact=impact,
                zone=zone,
            )
            for probability, impact, zone in cells
        )
        await session.flush()
        await session.execute(
            update(MatrixVersion)
            .where(MatrixVersion.tenant_id == self._tenant_id, MatrixVersion.id == version.id)
            .values(status=MatrixVersionStatus.PUBLISHED, published_by=actor_user_id)
            .execution_options(synchronize_session=False)
        )
        return version.id

    async def load(self, version_id: uuid.UUID) -> MatrixVersionRecord | None:
        session = self._tx.session
        v, c = MatrixVersion, MatrixConfiguration
        row = (
            await session.execute(
                select(
                    v.id,
                    v.configuration_id,
                    c.unit_id,
                    v.version_no,
                    v.created_at,
                    v.published_at,
                    User.id.label("user_id"),
                    User.display_name,
                    User.email,
                    User.status,
                )
                .join(c, (c.tenant_id == v.tenant_id) & (c.id == v.configuration_id))
                .join(User, (User.tenant_id == v.tenant_id) & (User.id == v.created_by))
                .where(
                    v.tenant_id == self._tenant_id,
                    v.id == version_id,
                    v.status == MatrixVersionStatus.PUBLISHED,
                )
            )
        ).first()
        if row is None or row.published_at is None:
            return None
        labels = (
            await session.scalars(
                select(MatrixLevelLabel).where(
                    MatrixLevelLabel.tenant_id == self._tenant_id,
                    MatrixLevelLabel.matrix_version_id == version_id,
                )
            )
        ).all()
        cells = (
            await session.scalars(
                select(MatrixCell).where(
                    MatrixCell.tenant_id == self._tenant_id,
                    MatrixCell.matrix_version_id == version_id,
                )
            )
        ).all()
        return MatrixVersionRecord(
            id=row.id,
            configuration_id=row.configuration_id,
            unit_id=row.unit_id,
            version_no=int(row.version_no),
            created_at=row.created_at,
            published_at=row.published_at,
            created_by=CreatorRecord(
                id=row.user_id,
                display_name=row.display_name,
                email=row.email,
                is_active=UserStatus(row.status) == UserStatus.ACTIVE,
            ),
            levels=tuple(
                LevelRow(
                    MatrixDimension(label.dimension),
                    label.level,
                    label.label_da,
                    label.label_en,
                    label.description_da,
                    label.description_en,
                )
                for label in sorted(labels, key=lambda lbl: (lbl.dimension, lbl.level))
            ),
            cells=tuple(
                (cell.probability, cell.impact, RiskZone(cell.zone))
                for cell in sorted(cells, key=lambda cl: (cl.probability, cl.impact))
            ),
        )
