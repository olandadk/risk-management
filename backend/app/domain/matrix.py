"""Rene regler for 5×5-risikomatricen (MAT-001–MAT-007, MAT-020; F5-09).

Farvezonen er altid den, der er angivet pr. celle (MAT-007). Score = Probability × Impact
bruges kun som visningsværdi; den afgør aldrig farven.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum

from app.domain.errors import ConflictError, RequestValidationFailedError

LEVELS = (1, 2, 3, 4, 5)


class Zone(StrEnum):
    """04 RiskColor."""

    GREEN = "GREEN"
    YELLOW = "YELLOW"
    ORANGE = "ORANGE"
    RED = "RED"


class MatrixScope(StrEnum):
    """04 MatrixVersion.scope."""

    TENANT = "TENANT"
    LOCAL = "LOCAL"


class UnitMatrixMode(StrEnum):
    """04 UnitMatrixCommand.mode."""

    CREATE_LOCAL_COPY = "CREATE_LOCAL_COPY"
    RETURN_TO_TENANT_DEFAULT = "RETURN_TO_TENANT_DEFAULT"


@dataclass(frozen=True, slots=True)
class Level:
    value: int
    label_da: str
    label_en: str
    description_da: str | None = None
    description_en: str | None = None


@dataclass(frozen=True, slots=True)
class Cell:
    probability: int
    impact: int
    zone: Zone

    @property
    def score(self) -> int:
        return cell_score(self.probability, self.impact)


@dataclass(frozen=True, slots=True)
class MatrixDefinition:
    probability_levels: tuple[Level, ...]
    impact_levels: tuple[Level, ...]
    cells: tuple[Cell, ...]


class LocalMatrixExistsError(ConflictError):
    """F5-03: CREATE_LOCAL_COPY uden matrix på en enhed, der allerede har lokal matrix."""

    default_message = "The unit already uses a local matrix"


class AlreadyInheritsError(ConflictError):
    """F5-03: RETURN_TO_TENANT_DEFAULT på en enhed, der allerede arver tenantstandarden."""

    default_message = "The unit already inherits the tenant default matrix"


class NoTenantMatrixError(ConflictError):
    """Der findes ingen publiceret tenantstandard at kopiere (F5-01 uden skabelon)."""

    default_message = "No tenant default matrix is available"


def cell_score(probability: int, impact: int) -> int:
    """Visningsscore (05 §2 pkt. 10). Må aldrig bruges til at udlede farve (MAT-007)."""
    return probability * impact


def _blank(value: str | None) -> bool:
    return value is None or not value.strip()


def _clean(value: str | None) -> str | None:
    return None if value is None or not value.strip() else value.strip()


def _levels(levels: Sequence[Level], path: str) -> tuple[Level, ...]:
    values = sorted(level.value for level in levels)
    if values != list(LEVELS):
        raise RequestValidationFailedError(path, "Levels 1-5 must each be given exactly once")
    result: list[Level] = []
    for index, level in enumerate(levels):
        if _blank(level.label_da) or _blank(level.label_en):
            raise RequestValidationFailedError(f"{path}[{index}]", "Labels must not be blank")
        result.append(
            Level(
                value=level.value,
                label_da=level.label_da.strip(),
                label_en=level.label_en.strip(),
                description_da=_clean(level.description_da),
                description_en=_clean(level.description_en),
            )
        )
    return tuple(sorted(result, key=lambda level: level.value))


def validate_matrix(definition: MatrixDefinition, path: str = "body") -> MatrixDefinition:
    """Præcis fem niveauer pr. akse og præcis de 25 unikke (P, I)-celler (MAT-001–MAT-004)."""
    probability = _levels(definition.probability_levels, f"{path}.probabilityLevels")
    impact = _levels(definition.impact_levels, f"{path}.impactLevels")
    pairs = {(cell.probability, cell.impact) for cell in definition.cells}
    expected = {(p, i) for p in LEVELS for i in LEVELS}
    if len(definition.cells) != len(expected) or pairs != expected:
        raise RequestValidationFailedError(
            f"{path}.cells", "Exactly one cell for each of the 25 probability/impact pairs"
        )
    cells = tuple(sorted(definition.cells, key=lambda c: (c.probability, c.impact)))
    return MatrixDefinition(probability, impact, cells)
