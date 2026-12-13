"""Loadgenerator: virtuelle brugere, der efterligner frontendens sidevisninger (asyncio + httpx).

En »sidevisning« måles som vægurstid for de kald, frontenden udsender for siden:

- `dashboard` (UX-004, `DashboardPage.tsx`): `getDashboardSummary`, `getDashboardMatrix`
  (riskType=RESIDUAL), `getEffectiveUnitMatrix`, `listDashboardActionsDue` og
  `listDashboardReviewsDue` – parallelt.
- `register` (UX-005, `RiskRegisterPage.tsx`): første side af `listOwnedRisks` (limit=25,
  sort=riskCode asc). Varianter: sortering på residualScore desc og fritekstsøgning.
- `open` (UX-008 overblik, `RiskDetailPage.tsx`): `getRisk`, derefter parallelt
  `listUnitObjectives`, `listUnitCategories` og `listUnitMembers` (redigerbar ejerkontekst).
- `save` (UX-008): `updateRisk` (PATCH med `If-Match`) på den netop åbnede risiko.
- `save_assessment` (UX-009): `saveRiskAssessment` (POST med `Idempotency-Key`).

Hver virtuel bruger gemmer kun på sin egen delmængde af risici, så samtidige brugere aldrig
rammer samme `If-Match`-version (412 tælles som fejl).
"""

import asyncio
import random
import time
import uuid
from dataclasses import dataclass
from typing import Any

import httpx

from perf.auth import TokenSigner
from perf.seed import TenantInfo, UnitInfo, UserInfo

API = "/api/v1"
REGISTER_LIMIT = 25  # RiskRegisterPage.tsx PAGE_SIZE
PAGE_LIMIT = 200  # api/forms.ts PAGE_LIMIT (fetchAllPages)

# Scenariernes vægte pr. iteration og andelen af sidevisninger på tenantens største enhed.
WEIGHTS = (("dashboard", 0.25), ("register", 0.30), ("open", 0.25), ("save_flow", 0.20))
LARGEST_UNIT_SHARE = 0.4


@dataclass(frozen=True)
class Sample:
    phase: str
    scenario: str
    variant: str
    tenant: int
    large_unit: bool
    started: float  # time.time()
    ms: float
    ok: bool
    detail: str


class Recorder:
    def __init__(self, phase: str) -> None:
        self.phase = phase
        self.samples: list[Sample] = []
        self.window: tuple[float, float] = (0.0, 0.0)

    def recording(self, started: float) -> bool:
        return self.window[0] <= started < self.window[1]

    def add(
        self,
        scenario: str,
        variant: str,
        tenant: int,
        large_unit: bool,
        started_wall: float,
        ms: float,
        failures: list[str],
    ) -> None:
        if not self.recording(started_wall):
            return
        self.samples.append(
            Sample(
                self.phase,
                scenario,
                variant,
                tenant,
                large_unit,
                started_wall,
                round(ms, 2),
                not failures,
                "; ".join(failures)[:300],
            )
        )


@dataclass
class OwnRisk:
    risk_id: str
    unit: UnitInfo


class VirtualUser:
    def __init__(
        self,
        client: httpx.AsyncClient,
        tenant: TenantInfo,
        user: UserInfo,
        vu_index: int,
        vu_count: int,
        signer: TokenSigner,
        think: tuple[float, float],
        seed: int,
    ) -> None:
        self.client = client
        self.tenant = tenant
        self.user = user
        self.think = think
        self.rng = random.Random(seed)  # noqa: S311 – belastningsmiks, ikke kryptografi
        units = {u.id: u for u in tenant.units}
        self.units = [units[unit_id] for unit_id in user.unit_ids]
        self.largest = units[tenant.largest_unit_id]
        token = signer.token(uuid.UUID(tenant.entra_tid), uuid.UUID(user.oid), user.name)
        self.headers = {"Authorization": f"Bearer {token}", "X-Tenant-ID": tenant.id}
        self.own: list[OwnRisk] = [
            OwnRisk(risk_id, unit)
            for unit in self.units
            for risk_id in unit.owned_active_risks
            if uuid.UUID(risk_id).int % vu_count == vu_index
        ]
        self.saves = 0

    # -- HTTP -------------------------------------------------------------------------------

    async def _call(
        self,
        method: str,
        path: str,
        expected: int,
        failures: list[str],
        *,
        params: dict[str, Any] | None = None,
        json: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> Any:
        try:
            response = await self.client.request(
                method,
                API + path,
                params=params,
                json=json,
                headers={**self.headers, **(headers or {})},
            )
        except httpx.HTTPError as exc:
            failures.append(f"{method} {path}: {type(exc).__name__}")
            return None
        if response.status_code != expected:
            failures.append(f"{method} {path}: HTTP {response.status_code} {response.text[:120]}")
            return None
        return response.json()

    async def _all_pages(self, path: str, failures: list[str]) -> list[Any]:
        items: list[Any] = []
        cursor: str | None = None
        while True:
            query: dict[str, Any] = {"limit": PAGE_LIMIT}
            if cursor:
                query["cursor"] = cursor
            page = await self._call("GET", path, 200, failures, params=query)
            if not page:
                return items
            items.extend(page["items"])
            cursor = page.get("meta", {}).get("nextCursor")
            if not cursor:
                return items

    # -- Sidevisninger ----------------------------------------------------------------------

    def _pick_unit(self) -> UnitInfo:
        if self.rng.random() < LARGEST_UNIT_SHARE:
            return self.largest
        return self.rng.choice(self.units)

    async def dashboard(self, recorder: Recorder) -> None:
        unit = self._pick_unit()
        base = f"/units/{unit.unit_type}/{unit.id}"
        failures: list[str] = []
        wall, started = time.time(), time.perf_counter()
        await asyncio.gather(
            self._call(
                "GET", f"{base}/dashboard/summary", 200, failures, params={"riskType": "RESIDUAL"}
            ),
            self._call(
                "GET", f"{base}/dashboard/matrix", 200, failures, params={"riskType": "RESIDUAL"}
            ),
            self._call("GET", f"{base}/matrix", 200, failures),
            self._call("GET", f"{base}/dashboard/actions-due", 200, failures),
            self._call("GET", f"{base}/dashboard/reviews-due", 200, failures),
        )
        ms = (time.perf_counter() - started) * 1000
        large = unit.id == self.largest.id
        recorder.add("dashboard", "unit", self.tenant.index, large, wall, ms, failures)

    async def register(self, recorder: Recorder) -> None:
        unit = self._pick_unit()
        roll = self.rng.random()
        query: dict[str, Any] = {"limit": REGISTER_LIMIT, "sort": "riskCode", "direction": "asc"}
        variant = "default"
        if roll < 0.15:
            query.update(sort="residualScore", direction="desc")
            variant = "residualScore"
        elif roll < 0.30:
            query["search"] = self.rng.choice(["leverandør", "milepæl 3", "risiko 1", "PRJ"])
            variant = "search"
        failures: list[str] = []
        wall, started = time.time(), time.perf_counter()
        await self._call(
            "GET", f"/units/{unit.unit_type}/{unit.id}/risks", 200, failures, params=query
        )
        ms = (time.perf_counter() - started) * 1000
        large = unit.id == self.largest.id
        recorder.add("register", variant, self.tenant.index, large, wall, ms, failures)

    async def open(self, recorder: Recorder, risk_id: str, unit: UnitInfo) -> Any:
        base = f"/units/{unit.unit_type}/{unit.id}"
        failures: list[str] = []
        wall, started = time.time(), time.perf_counter()
        risk = await self._call("GET", f"/risks/{risk_id}", 200, failures)
        if risk is not None:
            await asyncio.gather(
                self._all_pages(f"{base}/risk-objectives", failures),
                self._all_pages(f"{base}/risk-categories", failures),
                self._all_pages(f"{base}/members", failures),
            )
        ms = (time.perf_counter() - started) * 1000
        large = unit.id == self.largest.id
        recorder.add("open", "overview", self.tenant.index, large, wall, ms, failures)
        return risk if not failures else None

    async def open_any(self, recorder: Recorder) -> None:
        unit = self._pick_unit()
        if not unit.owned_active_risks:
            unit = self.largest
        await self.open(recorder, self.rng.choice(unit.owned_active_risks), unit)

    async def save_flow(self, recorder: Recorder) -> None:
        if not self.own:
            await self.open_any(recorder)
            return
        own = self.rng.choice(self.own)
        risk = await self.open(recorder, own.risk_id, own.unit)
        if risk is None:
            return
        await asyncio.sleep(self.rng.uniform(*self.think))
        self.saves += 1
        failures: list[str] = []
        large = own.unit.id == self.largest.id
        wall, started = time.time(), time.perf_counter()
        if self.saves % 2:
            body: dict[str, Any] = {
                "title": f"Risiko {risk['riskCode']}: opdateret i belastningstest {self.saves}",
                "cause": f"Årsag revideret ({self.saves}). " + (risk.get("cause") or "")[:400],
            }
            await self._call(
                "PATCH",
                f"/risks/{own.risk_id}",
                200,
                failures,
                json=body,
                headers={"If-Match": f'"{risk["version"]}"'},
            )
            scenario = "save"
        else:
            p, i = self.rng.randint(2, 5), self.rng.randint(2, 5)
            body = {
                "assessmentUnitType": own.unit.unit_type,
                "assessmentUnitId": own.unit.id,
                "inherent": {"probability": p, "impact": i, "rationale": "Ny vurdering."},
                "residual": {
                    "probability": max(1, p - 1),
                    "impact": max(1, i - 1),
                    "rationale": "Effekt af handlingerne.",
                },
            }
            await self._call(
                "POST",
                f"/risks/{own.risk_id}/assessments",
                201,
                failures,
                json=body,
                headers={"Idempotency-Key": str(uuid.uuid4())},
            )
            scenario = "save_assessment"
        ms = (time.perf_counter() - started) * 1000
        recorder.add(scenario, "owner", self.tenant.index, large, wall, ms, failures)

    async def run(self, recorder: Recorder, until: float) -> None:
        # Spred starten, så ikke alle brugere rammer samme sekund.
        await asyncio.sleep(self.rng.uniform(0, self.think[1]))
        names = [name for name, _ in WEIGHTS]
        weights = [w for _, w in WEIGHTS]
        while time.time() < until:
            action = self.rng.choices(names, weights)[0]
            if action == "dashboard":
                await self.dashboard(recorder)
            elif action == "register":
                await self.register(recorder)
            elif action == "open":
                await self.open_any(recorder)
            else:
                await self.save_flow(recorder)
            await asyncio.sleep(self.rng.uniform(*self.think))


async def run_phase(
    *,
    name: str,
    base_url: str,
    tenants: list[TenantInfo],
    users_per_tenant: int,
    signer: TokenSigner,
    warmup: float,
    duration: float,
    think: tuple[float, float],
    log: Any = print,
) -> Recorder:
    recorder = Recorder(name)
    limits = httpx.Limits(max_connections=1000, max_keepalive_connections=1000)
    async with httpx.AsyncClient(
        base_url=base_url, limits=limits, timeout=httpx.Timeout(60.0)
    ) as client:
        vus: list[VirtualUser] = []
        for tenant in tenants:
            # Bruger 0 er virksomhedsadministrator; de virtuelle brugere er bruger 1..N.
            for k in range(users_per_tenant):
                user = tenant.users[1 + k]
                vus.append(
                    VirtualUser(
                        client,
                        tenant,
                        user,
                        k,
                        users_per_tenant,
                        signer,
                        think,
                        seed=tenant.index * 1000 + k,
                    )
                )
        now = time.time()
        recorder.window = (now + warmup, now + warmup + duration)
        log(
            f"  fase {name}: {len(vus)} virtuelle brugere i {len(tenants)} tenant(s);"
            f" opvarmning {warmup:.0f} s, måling {duration:.0f} s"
        )
        await asyncio.gather(*(vu.run(recorder, recorder.window[1]) for vu in vus))
    return recorder
