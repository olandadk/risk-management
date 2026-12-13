"""Realistisk kapacitetsdata (01 §23.4): N tenants × 100 brugere × 5.000 risici.

Små stamdata (tenant, brugere, enheder, medlemskaber, kataloger, matrix) indsættes rækkevis;
bulkdata (risici, vurderinger, værdier, tilknytninger, handlinger og opfølgning) indsættes
mængdebaseret med `INSERT … SELECT generate_series`. Alt sker som ejer-/migrationsrollen i én
transaktion pr. tenant med `SET LOCAL app.tenant_id`, og alle constraints og triggers er aktive
(Risk ID-tildeling, aktiveringsvalidering, zoneopslag i matrixcellen, vurderingsversion,
handlingshistorik osv.). Hver forespørgsel filtrerer desuden eksplicit på `tenant_id`, da en
superuser-ejer ikke er underlagt RLS.

Bemærk (fund F12-11, se rapporten): før migration 0007 afkortede `assign_risk_business_id()`
tal over 999. Rettet ved 0007; loftet på 999 risici pr. enhed bevares, så målingen 2026-12-13
kan reproduceres med samme datafordeling.
"""

import time
import uuid
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
from typing import Any

import psycopg

from perf.database import PerfDatabase, connect_owner

MAX_RISKS_PER_UNIT = 999
RISK_BATCH = 250

# Lange, realistiske tekstfelter (dansk). Gentages for at nå typiske længder (300–600 tegn).
EVENT = (
    "Leverandøren kan ikke levere de aftalte komponenter til tiden, hvilket forsinker "
    "integrationstesten og den samlede plan for idriftsættelse. "
)
CAUSE = (
    "Begrænset leverandørkapacitet, uafklarede krav i kontrakten og afhængighed af en enkelt "
    "underleverandør med lange leveringstider. "
)
CONSEQUENCE = (
    "Forsinkelse på flere måneder, øgede omkostninger til ekstern bistand og risiko for, at "
    "gevinstrealiseringen udskydes til næste budgetår. "
)
RATIONALE = (
    "Vurderingen bygger på erfaringer fra tilsvarende projekter, leverandørens seneste "
    "statusrapport og styregruppens drøftelse. "
)
ACTION = (
    "Etablér ugentlig opfølgning med leverandøren, aftal milepæle med bod og forbered en "
    "alternativ leverandør som plan B. "
)
EFFECT = "Sandsynligheden reduceres, og konsekvensen begrænses ved tidlig eskalering. "
FOLLOW_UP = "Status drøftet på styregruppemødet; handlingerne følger planen, risikoen overvåges. "


@dataclass(frozen=True)
class SeedConfig:
    tenants: int = 50
    full_tenants: int = 50
    users_per_tenant: int = 100
    risks_per_tenant: int = 5_000
    programs: int = 5
    projects: int = 30
    largest_unit_risks: int = 900
    light_risks_per_tenant: int = 200
    jobs: int = 4

    def risks_for(self, index: int) -> int:
        return self.risks_per_tenant if index < self.full_tenants else self.light_risks_per_tenant


@dataclass
class UnitInfo:
    id: str
    unit_type: str  # API-værdi: PROGRAM/PROJECT
    code: str
    owned_active_risks: list[str] = field(default_factory=list)


@dataclass
class UserInfo:
    id: str
    oid: str
    name: str
    unit_ids: list[str]


@dataclass
class TenantInfo:
    index: int
    id: str
    entra_tid: str
    risks: int
    largest_unit_id: str
    units: list[UnitInfo]
    users: list[UserInfo]
    seconds: float


@dataclass
class SeedResult:
    tenants: list[TenantInfo]
    seconds: float
    counts: dict[str, int]
    config: dict[str, Any]

    def to_json(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> "SeedResult":
        tenants = [
            TenantInfo(
                **{
                    **t,
                    "units": [UnitInfo(**u) for u in t["units"]],
                    "users": [UserInfo(**u) for u in t["users"]],
                }
            )
            for t in data["tenants"]
        ]
        return cls(tenants, data["seconds"], data["counts"], data["config"])


def _memberships(user_count: int, unit_count: int) -> list[set[int]]:
    """Enhedsindeks pr. bruger (bruger 0 = virksomhedsadministrator, medlem af alle)."""
    result: list[set[int]] = [set(range(unit_count))]
    for k in range(1, user_count):
        result.append({0, k % unit_count, (k * 7) % unit_count, (k * 13 + 3) % unit_count})
    return result


def _one(cur: psycopg.Cursor[Any]) -> tuple[Any, ...]:
    row = cur.fetchone()
    if row is None:
        raise RuntimeError("INSERT … RETURNING gav ingen række")
    return tuple(row)


def _seed_tenant(database: PerfDatabase, config: SeedConfig, index: int) -> TenantInfo:
    started = time.perf_counter()
    tenant_id, entra_tid = uuid.uuid4(), uuid.uuid4()
    users = [(uuid.uuid4(), uuid.uuid4()) for _ in range(config.users_per_tenant)]
    admin_id = users[0][0]
    user_ids = [u[0] for u in users]
    programs = [uuid.uuid4() for _ in range(config.programs)]
    projects = [uuid.uuid4() for _ in range(config.projects)]
    # Enhedsrækkefølge: projekt 1 er den største enhed (indeks 0); programmer ejer også risici.
    units: list[tuple[uuid.UUID, str, str]] = [
        (p, "PROJECT", f"PRJ{n + 1:02d}") for n, p in enumerate(projects)
    ] + [(p, "PROGRAM", f"PRG{n + 1}") for n, p in enumerate(programs)]
    unit_ids = [u[0] for u in units]
    unit_count = len(units)
    # Enhedens primære administrator: bruger 1..n (unit_admin), ellers bruger 0.
    primary_admins = [user_ids[1 + (k % (len(users) - 1))] for k in range(unit_count)]
    memberships = _memberships(len(users), unit_count)
    risks = config.risks_for(index)
    largest = min(config.largest_unit_risks, MAX_RISKS_PER_UNIT, risks)
    rest_per_unit = -(-(risks - largest) // (unit_count - 1))
    if rest_per_unit > MAX_RISKS_PER_UNIT:
        raise ValueError("For mange risici pr. enhed (lpad-afkortning i Risk ID, se rapporten)")

    with connect_owner(database) as conn, conn.transaction():
        cur = conn.cursor()
        cur.execute("SELECT set_config('app.tenant_id', %s, true)", (str(tenant_id),))
        params: dict[str, Any] = {
            "tid": tenant_id,
            "admin": admin_id,
            "users": user_ids,
            "units": unit_ids,
            "admins": primary_admins,
        }
        cur.execute(
            "INSERT INTO tenants (id, code, name, onboarding_completed_at)"
            " VALUES (%s, %s, %s, now())",
            (tenant_id, f"PERF{index + 1:03d}", f"Perf-virksomhed {index + 1:03d}"),
        )
        cur.executemany(
            "INSERT INTO users (id, tenant_id, entra_tenant_id, entra_object_id, display_name,"
            " email, user_principal_name) VALUES (%s, %s, %s, %s, %s, %s, %s)",
            [
                (
                    uid,
                    tenant_id,
                    entra_tid,
                    oid,
                    f"Bruger {k:03d}",
                    f"bruger{k:03d}@perf{index + 1:03d}.example.test",
                    f"bruger{k:03d}@perf{index + 1:03d}.example.test",
                )
                for k, (uid, oid) in enumerate(users)
            ],
        )
        cur.execute(
            "INSERT INTO tenant_user_roles (tenant_id, user_id, role, granted_by)"
            " SELECT %(tid)s, u, CASE WHEN u = %(admin)s THEN 'tenant_admin' ELSE 'member' END"
            "::tenant_role, %(admin)s FROM unnest(%(users)s::uuid[]) AS u",
            params,
        )
        unit_sql = (
            "INSERT INTO organizational_units (id, tenant_id, unit_type, parent_program_id, code,"
            " name, description, primary_admin_user_id, created_by, updated_by)"
            " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)"
        )
        rows = []
        for k, (uid, unit_type, code) in enumerate(units):
            parent = programs[k % config.programs] if unit_type == "PROJECT" else None
            rows.append(
                (
                    uid,
                    tenant_id,
                    unit_type.lower(),
                    parent,
                    code,
                    f"{'Projekt' if parent else 'Program'} {code}",
                    "Enhed oprettet af belastningsharnessen.",
                    primary_admins[k],
                    admin_id,
                    admin_id,
                )
            )
        # Programmer før projekter (forældreprogrammet valideres ved INSERT).
        cur.executemany(unit_sql, [r for r in rows if r[3] is None])
        cur.executemany(unit_sql, [r for r in rows if r[3] is not None])
        member_rows = []
        for user_index, unit_set in enumerate(memberships):
            for unit_index in sorted(unit_set):
                is_admin = user_index == 0 or primary_admins[unit_index] == user_ids[user_index]
                member_rows.append(
                    (
                        tenant_id,
                        unit_ids[unit_index],
                        user_ids[user_index],
                        "unit_admin" if is_admin else "user",
                        admin_id,
                    )
                )
        for unit_index, primary in enumerate(primary_admins):
            if unit_index not in memberships[user_ids.index(primary)]:
                member_rows.append(
                    (tenant_id, unit_ids[unit_index], primary, "unit_admin", admin_id)
                )
        cur.executemany(
            "INSERT INTO unit_memberships (tenant_id, unit_id, user_id, role, granted_by)"
            " VALUES (%s, %s, %s, %s, %s)",
            member_rows,
        )
        # Kataloger på tenantniveau (8 målsætninger, 12 kategorier) + to lokale pr. enhed.
        cur.execute(
            "INSERT INTO risk_objectives (tenant_id, name, description, created_by, updated_by)"
            " SELECT %(tid)s, 'Målsætning ' || n, 'Strategisk målsætning nr. ' || n,"
            " %(admin)s, %(admin)s FROM generate_series(1, 8) AS n",
            params,
        )
        cur.execute(
            "INSERT INTO risk_categories (tenant_id, code, name, description, created_by,"
            " updated_by) SELECT %(tid)s, 'K' || n, 'Kategori ' || n, 'Risikokategori nr. ' || n,"
            " %(admin)s, %(admin)s FROM generate_series(1, 12) AS n",
            params,
        )
        cur.execute(
            "INSERT INTO risk_objectives (tenant_id, unit_id, name, created_by, updated_by)"
            " SELECT %(tid)s, u, 'Lokal målsætning ' || n, %(admin)s, %(admin)s"
            " FROM unnest(%(units)s::uuid[]) AS u CROSS JOIN generate_series(1, 2) AS n",
            params,
        )
        cur.execute(
            "INSERT INTO risk_categories (tenant_id, unit_id, name, created_by, updated_by)"
            " SELECT %(tid)s, u, 'Lokal kategori ' || n, %(admin)s, %(admin)s"
            " FROM unnest(%(units)s::uuid[]) AS u CROSS JOIN generate_series(1, 2) AS n",
            params,
        )
        # Tenantmatrix fra produktskabelon v1 (farver slås op i cellerne, aldrig intervaller).
        cur.execute(
            "INSERT INTO matrix_configurations (tenant_id, name, created_by, updated_by)"
            " VALUES (%(tid)s, 'Standardmatrix', %(admin)s, %(admin)s) RETURNING id",
            params,
        )
        config_row = _one(cur)
        cur.execute(
            "INSERT INTO matrix_versions (tenant_id, configuration_id, version_no, created_by)"
            " VALUES (%(tid)s, %(cfg)s, 1, %(admin)s) RETURNING id",
            {**params, "cfg": config_row[0]},
        )
        version_row = _one(cur)
        params["mv"] = version_row[0]
        cur.execute(
            "INSERT INTO matrix_cells (tenant_id, matrix_version_id, probability, impact, zone)"
            " SELECT %(tid)s, %(mv)s, c.probability, c.impact, c.zone"
            " FROM product_template_matrix_cells c JOIN product_template_versions v"
            " ON v.id = c.template_version_id WHERE v.version_no = 1",
            params,
        )
        cur.execute(
            "INSERT INTO matrix_level_labels (tenant_id, matrix_version_id, dimension, level,"
            " label_da, label_en) SELECT %(tid)s, %(mv)s, l.dimension, l.level, l.label_da,"
            " l.label_en FROM product_template_level_labels l JOIN product_template_versions v"
            " ON v.id = l.template_version_id WHERE v.version_no = 1",
            params,
        )
        cur.execute(
            "UPDATE matrix_versions SET status = 'published', published_by = %(admin)s"
            " WHERE tenant_id = %(tid)s AND id = %(mv)s",
            params,
        )

    # Bulkdata i batches: hver batch er én transaktion med risici og deres vurderinger (den
    # udskudte aktiveringstrigger kræver begge). `assign_assessment_version()` tager én
    # advisory xact-lock pr. vurdering, så én transaktion pr. tenant ville sprænge
    # låsetabellen (max_locks_per_transaction × max_connections).
    with connect_owner(database) as conn:
        cur = conn.cursor()
        for lo in range(1, risks + 1, RISK_BATCH):
            with conn.transaction():
                cur.execute("SELECT set_config('app.tenant_id', %s, true)", (str(tenant_id),))
                hi = min(risks, lo + RISK_BATCH - 1)
                _seed_risks(cur, params, lo=lo, hi=hi, largest=largest)
        with conn.transaction():
            cur.execute("SELECT set_config('app.tenant_id', %s, true)", (str(tenant_id),))
            cur.execute(
                "SELECT r.id, r.owner_unit_id FROM risks r WHERE r.tenant_id = %(tid)s"
                " AND r.deleted_at IS NULL AND r.status IN ('open', 'mitigating', 'accepted')"
                " ORDER BY r.business_id",
                params,
            )
            active = cur.fetchall()

    unit_infos = [UnitInfo(str(u), t, c) for u, t, c in units]
    by_id = {u.id: u for u in unit_infos}
    for risk_id, owner in active:
        by_id[str(owner)].owned_active_risks.append(str(risk_id))
    user_infos = [
        UserInfo(
            str(uid),
            str(oid),
            f"Bruger {k:03d}",
            [str(unit_ids[i]) for i in sorted(memberships[k])],
        )
        for k, (uid, oid) in enumerate(users)
    ]
    return TenantInfo(
        index=index,
        id=str(tenant_id),
        entra_tid=str(entra_tid),
        risks=risks,
        largest_unit_id=str(unit_ids[0]),
        units=unit_infos,
        users=user_infos,
        seconds=round(time.perf_counter() - started, 2),
    )


def _seed_risks(
    cur: psycopg.Cursor[Any], params: dict[str, Any], *, lo: int, hi: int, largest: int
) -> None:
    p = {**params, "lo": lo, "hi": hi, "big": largest, "ucount": len(params["units"])}
    p.update(event=EVENT * 2, cause=CAUSE * 2, consequence=CONSEQUENCE * 2)
    # Statusfordeling pr. 20: 1 kladde, 2 lukkede, 8 åbne, 6 under afbødning, 3 accepterede;
    # hver 37. risiko ligger i papirkurven (uanset status).
    cur.execute(
        """
        INSERT INTO risks (tenant_id, origin_unit_id, owner_unit_id, risk_objective_id,
            risk_category_id, owner_user_id, title, risk_event, cause, consequence, status,
            next_review_date, closed_at, closed_by, closure_reason, deleted_at, deleted_by,
            created_at, created_by, updated_at, updated_by)
        SELECT %(tid)s, u.unit_id, u.unit_id,
            CASE WHEN s.st = 'draft' AND mod(n, 3) = 0 THEN NULL ELSE o.id END,
            CASE WHEN s.st = 'draft' AND mod(n, 3) = 0 THEN NULL ELSE c.id END,
            CASE WHEN mod(n, 4) = 0 THEN NULL ELSE u.admin_id END,
            'Risiko ' || n || ': forsinket levering fra leverandør ' || mod(n, 17)
                || ' påvirker milepæl ' || mod(n, 9),
            'Hændelse ' || n || ': ' || %(event)s,
            CASE WHEN s.st = 'draft' AND mod(n, 2) = 0 THEN NULL ELSE %(cause)s END,
            CASE WHEN s.st = 'draft' AND mod(n, 2) = 0 THEN NULL ELSE %(consequence)s END,
            s.st,
            CASE WHEN mod(n, 6) = 0 THEN NULL ELSE current_date + (mod(n * 7, 150) - 40) END,
            CASE WHEN s.st = 'closed' THEN now() - make_interval(days => mod(n, 60)) END,
            CASE WHEN s.st = 'closed' THEN %(admin)s::uuid END,
            CASE WHEN s.st = 'closed' THEN 'Risikoen er bortfaldet efter leverancen.' END,
            CASE WHEN mod(n, 37) = 0 THEN now() - make_interval(days => mod(n, 30)) END,
            CASE WHEN mod(n, 37) = 0 THEN %(admin)s::uuid END,
            now() - make_interval(days => 120 + mod(n, 400)), %(admin)s,
            now() - make_interval(days => mod(n, 120)), %(admin)s
        FROM generate_series(%(lo)s::int, %(hi)s::int) AS n
        CROSS JOIN LATERAL (
            SELECT CASE WHEN n <= %(big)s THEN 1
                        ELSE 2 + mod(n - %(big)s - 1, %(ucount)s - 1) END AS idx
        ) AS pick
        CROSS JOIN LATERAL (
            SELECT (%(units)s::uuid[])[pick.idx] AS unit_id,
                   (%(admins)s::uuid[])[pick.idx] AS admin_id
        ) AS u
        CROSS JOIN LATERAL (
            SELECT (CASE mod(n, 20)
                WHEN 0 THEN 'draft' WHEN 1 THEN 'closed' WHEN 2 THEN 'closed'
                WHEN 17 THEN 'accepted' WHEN 18 THEN 'accepted' WHEN 19 THEN 'accepted'
                ELSE CASE WHEN mod(n, 20) <= 10 THEN 'open' ELSE 'mitigating' END
            END)::risk_status AS st
        ) AS s
        CROSS JOIN LATERAL (
            SELECT id FROM risk_objectives
            WHERE tenant_id = %(tid)s AND unit_id IS NULL ORDER BY name
            OFFSET mod(n, 8) LIMIT 1
        ) AS o
        CROSS JOIN LATERAL (
            SELECT id FROM risk_categories
            WHERE tenant_id = %(tid)s AND unit_id IS NULL ORDER BY name
            OFFSET mod(n, 12) LIMIT 1
        ) AS c
        ORDER BY n
        RETURNING id
        """,
        p,
    )
    p["batch"] = [row[0] for row in cur.fetchall()]
    # Vurderinger hos ejerenheden: alle aktiverede risici har én, 40 % to og 15 % tre
    # (historik). Versionsnummer og zone sættes af triggerne.
    for round_no, pct in ((1, 100), (2, 40), (3, 15)):
        cur.execute(
            """
            INSERT INTO risk_assessments (tenant_id, risk_id, unit_id, matrix_version_id,
                assessed_at, assessed_by)
            SELECT r.tenant_id, r.id, r.owner_unit_id, %(mv)s,
                r.created_at + make_interval(days => 40 * %(round)s), r.created_by
            FROM risks r
            WHERE r.tenant_id = %(tid)s AND r.id = ANY(%(batch)s::uuid[]) AND r.status <> 'draft'
              AND mod(abs(hashtext(r.id::text)), 100) < %(pct)s
            """,
            {**p, "round": round_no, "pct": pct},
        )
    # Tværgående risici: ~10 % tilknyttes en anden enhed; halvdelen har en lokal vurdering.
    cur.execute(
        """
        INSERT INTO risk_unit_links (tenant_id, risk_id, unit_id, linked_by)
        SELECT r.tenant_id, r.id,
            (%(units)s::uuid[])[1 + mod(array_position(%(units)s::uuid[], r.owner_unit_id) + 2,
                                        %(ucount)s)],
            %(admin)s
        FROM risks r
        WHERE r.tenant_id = %(tid)s AND r.id = ANY(%(batch)s::uuid[]) AND r.deleted_at IS NULL
          AND mod(abs(hashtext(r.id::text || 'link')), 10) = 0
        """,
        p,
    )
    cur.execute(
        """
        INSERT INTO risk_assessments (tenant_id, risk_id, unit_id, matrix_version_id,
            assessed_at, assessed_by)
        SELECT l.tenant_id, l.risk_id, l.unit_id, %(mv)s, now() - interval '20 days', l.linked_by
        FROM risk_unit_links l JOIN risks r ON r.tenant_id = l.tenant_id AND r.id = l.risk_id
        WHERE l.tenant_id = %(tid)s AND l.risk_id = ANY(%(batch)s::uuid[]) AND r.status <> 'draft'
          AND mod(abs(hashtext(l.risk_id::text || 'local')), 2) = 0
        """,
        p,
    )
    # Inherent og Residual pr. vurdering (Residual ≤ Inherent). Zonen slås op af triggeren.
    cur.execute(
        """
        INSERT INTO risk_assessment_values (tenant_id, assessment_id, assessment_type,
            probability, impact, rationale)
        SELECT a.tenant_id, a.id, t.kind::assessment_type,
            CASE WHEN t.kind = 'inherent' THEN h.ip ELSE greatest(1, h.ip - mod(h.h / 25, 3)) END,
            CASE WHEN t.kind = 'inherent' THEN h.ii ELSE greatest(1, h.ii - mod(h.h / 75, 2)) END,
            %(rationale)s
        FROM risk_assessments a
        CROSS JOIN LATERAL (
            SELECT abs(hashtext(a.id::text)) AS h,
                   1 + mod(abs(hashtext(a.id::text)), 5) AS ip,
                   1 + mod(abs(hashtext(a.id::text)) / 5, 5) AS ii
        ) AS h
        CROSS JOIN (VALUES ('inherent'), ('residual')) AS t(kind)
        WHERE a.tenant_id = %(tid)s AND a.risk_id = ANY(%(batch)s::uuid[])
        """,
        {**p, "rationale": RATIONALE * 2},
    )
    # 1–3 fælles handlinger pr. aktiveret risiko + én lokal handling pr. tilknytning.
    cur.execute(
        """
        INSERT INTO mitigating_actions (tenant_id, risk_id, scope, unit_id, description,
            responsible_user_id, deadline, status, expected_effect, completed_at,
            created_at, created_by, updated_by)
        SELECT r.tenant_id, r.id, 'common', NULL,
            'Handling ' || k || ' for ' || r.business_id || ': ' || %(action)s,
            (%(users)s::uuid[])[1 + mod(h.h + k, cardinality(%(users)s::uuid[]))],
            current_date + (mod(h.h + k * 17, 180) - 60), s.st,
            %(effect)s, CASE WHEN s.st = 'completed' THEN now() - interval '5 days' END,
            r.created_at + interval '1 day', r.created_by, r.created_by
        FROM risks r
        CROSS JOIN LATERAL (SELECT abs(hashtext(r.id::text)) AS h) AS h
        CROSS JOIN LATERAL generate_series(1, 1 + mod(h.h, 3)) AS k
        CROSS JOIN LATERAL (
            SELECT (ARRAY['not_started', 'in_progress', 'in_progress', 'completed',
                          'cancelled'])[1 + mod(h.h + k, 5)]::action_status AS st
        ) AS s
        WHERE r.tenant_id = %(tid)s AND r.id = ANY(%(batch)s::uuid[]) AND r.status <> 'draft'
        """,
        {**p, "action": ACTION * 2, "effect": EFFECT},
    )
    cur.execute(
        """
        INSERT INTO mitigating_actions (tenant_id, risk_id, scope, unit_id, description,
            responsible_user_id, deadline, status, expected_effect, created_by, updated_by)
        SELECT l.tenant_id, l.risk_id, 'local', l.unit_id, 'Lokal handling: ' || %(action)s,
            l.linked_by, current_date + (mod(abs(hashtext(l.risk_id::text)), 120) - 30),
            'in_progress', %(effect)s, l.linked_by, l.linked_by
        FROM risk_unit_links l
        WHERE l.tenant_id = %(tid)s AND l.risk_id = ANY(%(batch)s::uuid[])
        """,
        {**p, "action": ACTION, "effect": EFFECT},
    )
    cur.execute(
        """
        INSERT INTO follow_up_entries (tenant_id, risk_id, entry_type, body, created_at,
            created_by)
        SELECT r.tenant_id, r.id,
            (ARRAY['observation', 'decision', 'status_update', 'follow_up',
                   'comment'])[1 + mod(abs(hashtext(r.id::text)), 5)]::follow_up_type,
            %(body)s, now() - make_interval(days => mod(abs(hashtext(r.id::text)), 90)),
            r.created_by
        FROM risks r
        WHERE r.tenant_id = %(tid)s AND r.id = ANY(%(batch)s::uuid[]) AND r.status <> 'draft'
          AND mod(abs(hashtext(r.id::text || 'fu')), 2) = 0
        """,
        {**p, "body": FOLLOW_UP},
    )


COUNT_TABLES = (
    "tenants",
    "users",
    "organizational_units",
    "unit_memberships",
    "risks",
    "risk_assessments",
    "risk_assessment_values",
    "risk_unit_links",
    "mitigating_actions",
    "mitigating_action_history",
    "follow_up_entries",
    "risk_status_history",
)


def table_counts(database: PerfDatabase) -> dict[str, int]:
    counts: dict[str, int] = {}
    with connect_owner(database) as conn:
        for table in COUNT_TABLES:
            row = conn.execute(f"SELECT count(*) FROM {table}").fetchone()  # noqa: S608
            counts[table] = int(row[0]) if row else 0
    return counts


def seed(
    database: PerfDatabase, config: SeedConfig, log: Callable[[str], None] = print
) -> SeedResult:
    started = time.perf_counter()
    tenants: list[TenantInfo] = []
    with ThreadPoolExecutor(max_workers=max(1, config.jobs)) as pool:
        futures = [
            pool.submit(_seed_tenant, database, config, index) for index in range(config.tenants)
        ]
        for future in futures:
            info = future.result()
            tenants.append(info)
            log(
                f"  tenant {info.index + 1:3d}/{config.tenants}: {info.risks} risici"
                f" på {info.seconds:.1f} s"
            )
    with connect_owner(database, autocommit=True) as conn:
        conn.execute("VACUUM (ANALYZE)")
    seconds = round(time.perf_counter() - started, 1)
    return SeedResult(tenants, seconds, table_counts(database), asdict(config))
