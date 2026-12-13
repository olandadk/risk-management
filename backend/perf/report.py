"""Statistik (p50/p95/p99/max), serverlog-analyse, miljøoplysninger og markdown-rapport."""

import json
import math
import platform
import shutil
import subprocess
from collections import defaultdict
from collections.abc import Iterable
from datetime import datetime
from pathlib import Path
from typing import Any

from perf.load import Sample

# 01 §23.4 / 06 §6 Fase 12 exit-kriterier (ms).
TARGETS_MS = {
    "dashboard": 3000.0,
    "register": 2000.0,
    "open": 2000.0,
    "save": 2000.0,
    "save_assessment": 2000.0,
}
SCENARIO_LABELS = {
    "dashboard": "Dashboard (5 parallelle kald)",
    "register": "Risikoregister (første side)",
    "open": "Åbn risiko (getRisk + kataloger/medlemmer)",
    "save": "Gem risiko (updateRisk, PATCH)",
    "save_assessment": "Gem vurdering (saveRiskAssessment, POST)",
}


def percentile(values: list[float], pct: float) -> float:
    """Nearest-rank-percentil."""
    if not values:
        return math.nan
    ordered = sorted(values)
    rank = max(1, math.ceil(pct / 100 * len(ordered)))
    return ordered[rank - 1]


def summarize(values: list[float], errors: int = 0) -> dict[str, Any]:
    return {
        "samples": len(values),
        "errors": errors,
        "p50": round(percentile(values, 50), 1),
        "p95": round(percentile(values, 95), 1),
        "p99": round(percentile(values, 99), 1),
        "max": round(max(values), 1) if values else math.nan,
    }


def scenario_stats(samples: Iterable[Sample]) -> dict[str, Any]:
    by_scenario: dict[str, list[Sample]] = defaultdict(list)
    for sample in samples:
        by_scenario[sample.scenario].append(sample)
    result: dict[str, Any] = {}
    for scenario, items in sorted(by_scenario.items()):
        ok = [s.ms for s in items if s.ok]
        stats = summarize(ok, errors=sum(1 for s in items if not s.ok))
        target = TARGETS_MS.get(scenario)
        stats["target_ms"] = target
        stats["passed"] = bool(
            target is not None and ok and stats["p95"] <= target and stats["errors"] == 0
        )
        variants: dict[str, Any] = {}
        for key in sorted({s.variant for s in items}):
            variants[key] = summarize([s.ms for s in items if s.ok and s.variant == key])
        for large, label in ((True, "largest_unit"), (False, "other_units")):
            variants[label] = summarize([s.ms for s in items if s.ok and s.large_unit is large])
        stats["breakdown"] = variants
        stats["error_examples"] = sorted({s.detail for s in items if not s.ok})[:5]
        result[scenario] = stats
    return result


def server_route_stats(log_file: Path, window: tuple[float, float]) -> dict[str, Any]:
    """Serverside `durationMs` pr. rute-template fra RequestTimingMiddleware (F8-12)."""
    durations: dict[str, list[float]] = defaultdict(list)
    statuses: dict[str, int] = defaultdict(int)
    if not log_file.exists():
        return {}
    for line in log_file.read_text(errors="replace").splitlines():
        if not line.startswith("{"):
            continue
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            continue
        if entry.get("msg") != "request completed" or "durationMs" not in entry:
            continue
        ts = datetime.fromisoformat(entry["ts"]).timestamp()
        if not window[0] <= ts < window[1]:
            continue
        key = f"{entry.get('method')} {entry.get('route')}"
        durations[key].append(float(entry["durationMs"]))
        if int(entry.get("status", 0)) >= 400:
            statuses[key] += 1
    return {
        key: summarize(values, errors=statuses.get(key, 0))
        for key, values in sorted(durations.items())
    }


def _run(cmd: list[str]) -> str:
    if shutil.which(cmd[0]) is None:
        return "ukendt"
    try:
        out = subprocess.run(  # noqa: S603 – faste diagnosekommandoer
            cmd, capture_output=True, text=True, timeout=15, check=False
        )
    except (OSError, subprocess.SubprocessError):
        return "ukendt"
    return out.stdout.strip() or "ukendt"


def environment(postgres_version: str, workers: int) -> dict[str, Any]:
    mem = _run(["sysctl", "-n", "hw.memsize"])
    docker = _run(["docker", "info", "--format", "{{.NCPU}} {{.MemTotal}} {{.ServerVersion}}"])
    docker_parts = docker.split()
    return {
        "hw_model": _run(["sysctl", "-n", "hw.model"]),
        "cpu": _run(["sysctl", "-n", "machdep.cpu.brand_string"]),
        "cpu_count": _run(["sysctl", "-n", "hw.ncpu"]),
        "ram_gib": round(int(mem) / 2**30, 1) if mem.isdigit() else "ukendt",
        "os": platform.platform(),
        "python": platform.python_version(),
        "docker_cpus": docker_parts[0] if len(docker_parts) == 3 else "ukendt",
        "docker_mem_gib": (
            round(int(docker_parts[1]) / 2**30, 1)
            if len(docker_parts) == 3 and docker_parts[1].isdigit()
            else "ukendt"
        ),
        "docker_version": docker_parts[2] if len(docker_parts) == 3 else "ukendt",
        "postgres": postgres_version,
        "uvicorn_workers": workers,
    }


def _fmt(value: Any) -> str:
    if isinstance(value, float):
        return "–" if math.isnan(value) else f"{value:,.0f}".replace(",", ".")
    return str(value)


def _num(value: int) -> str:
    return f"{value:,}".replace(",", ".")


CAVEATS = (
    "Målingen er lokal (Apple Silicon, Docker Desktop) – ikke Azure. Netværkslatens mellem "
    "klient, Container App og Azure Database for PostgreSQL samt TLS indgår ikke. Gentagelse i "
    "Azure-testmiljøet med samme harness er en driftsopgave før produktion (F12-07).",
    "Loadgenerator, API og database deler samme maskine og konkurrerer om CPU; det trækker "
    "snarere svartiderne op end ned.",
    "Kun backend-svartider måles. Browserens rendering, Entra-tokenhentning og statiske "
    "frontendfiler indgår ikke; rapport- og importfunktioner er bevidst udeladt (01 §23.4).",
    "Frontendens delte forespørgsler (fx `getMe`, `getTenant`, enhedslister i navigationen) "
    "caches af TanStack Query og er ikke medregnet i den enkelte sidevisning.",
    "PostgreSQL kører med standardkonfiguration (shared_buffers 128 MB); data er varme i "
    "cachen efter opvarmning. Statistik er opdateret med `VACUUM ANALYZE` efter seeding.",
    "Gemninger tilføjer vurderinger og ændrer titler i den midlertidige database; den slettes "
    "efter kørslen, medmindre `--keep-db` er angivet.",
)


def render_markdown(results: dict[str, Any], command: str, notes: str | None = None) -> str:
    env = results["environment"]
    seed = results["seed"]
    cfg = results["config"]
    counts = seed["counts"]
    lines: list[str] = []
    add = lines.append
    overall = "BESTÅET" if results["passed"] else "IKKE BESTÅET"
    add(f"# Performance-rapport – Fase 12 ({results['date']})")
    add("")
    add(
        "Verifikation af 01 §23.4 og 06 §6 Fase 12 exit-kriterier (dashboard p95 ≤ 3 s; "
        "risikoregister p95 ≤ 2 s; åbning og gemning af risiko p95 ≤ 2 s) med realistiske data. "
        "Rapporten er genereret af `backend/perf` (F12-07)."
    )
    add("")
    add(f"**Samlet resultat: {overall}.**")
    add("")
    add("## 1. Testmiljø")
    add("")
    add("| Parameter | Værdi |")
    add("|---|---|")
    add(f"| Maskine | {env['hw_model']} ({env['cpu']}) |")
    add(f"| CPU-kerner (vært) | {env['cpu_count']} |")
    add(f"| RAM (vært) | {env['ram_gib']} GiB |")
    add(f"| Operativsystem | {env['os']} |")
    add(
        f"| Docker | {env['docker_version']}; VM med {env['docker_cpus']} CPU'er og "
        f"{env['docker_mem_gib']} GiB RAM |"
    )
    add(f"| Database | {env['postgres']} (Docker, standardkonfiguration) |")
    add(
        f"| API | uvicorn, {env['uvicorn_workers']} workers, `create_app()` uændret "
        "(SQLAlchemy-pool 5 + 5 overflow pr. worker) |"
    )
    add(f"| Python | {env['python']} |")
    add(
        "| Loadgenerator | Separat proces (asyncio + httpx) på samme maskine; "
        "HTTP/1.1 keep-alive mod 127.0.0.1 |"
    )
    add("")
    add("## 2. Datavolumen")
    add("")
    add(
        f"Seedet på {seed['seconds']:.0f} s ({cfg['seed_jobs']} parallelle tenant-transaktioner, "
        "alle constraints og triggers aktive). Data pr. fuld tenant: "
        f"{cfg['users']} brugere, {cfg['programs']} programmer og {cfg['projects']} projekter "
        f"med medlemskaber, {_num(cfg['risks'])} risici, heraf {cfg['largest_unit_risks']} i "
        "den største enhed og resten fordelt jævnt; statusfordeling 5 % kladder, 10 % lukkede, "
        "40 % åbne, 30 % under afbødning og 15 % accepterede; ca. 2,7 % i papirkurven; ca. 10 % "
        "tilknyttet en anden enhed (halvdelen med lokal vurdering og lokal handling); 1–3 "
        "vurderinger (historik) og 1–3 fælles handlinger pr. aktiveret risiko; lange tekstfelter."
    )
    add("")
    add("| Tabel | Rækker i alt |")
    add("|---|---|")
    for table, count in counts.items():
        add(f"| `{table}` | {_num(count)} |")
    add("")
    full = cfg["full_tenants"]
    add(
        f"{cfg['tenants']} tenants, heraf {full} med fuld størrelse "
        f"({_num(cfg['risks'])} risici)"
        + (
            "."
            if full >= cfg["tenants"]
            else f"; de øvrige med {cfg['light_risks']} risici for realistisk"
            " RLS-/indeksselektivitet."
        )
    )
    add("")
    add("## 3. Metode")
    add("")
    add(
        "- API'et kører som separat uvicorn-proces (`perf.app:create_perf_app`, samme opbygning "
        "som integrationstesternes `api`-fixture; kun tokenvalidatoren er erstattet af en lokal "
        "RSA-nøgle). Runtime-roller er LOGIN-roller med medlemskab af `risk_app` og "
        "`risk_identity_resolver` (FORCE RLS aktiv)."
    )
    add(
        "- Hver virtuel bruger er en rigtig bruger i tenanten (enhedsadministrator i én enhed og "
        "bruger i 3–4 andre, herunder den største) og gentager tilfældigt: dashboard (25 %), "
        "risikoregister (30 %), åbn risiko (25 %) og åbn + gem (20 %; skiftevis `updateRisk` og "
        f"`saveRiskAssessment`). Tænketid {cfg['think_min']}–{cfg['think_max']} s mellem "
        f"handlinger. {40} % af sidevisningerne rammer tenantens største enhed."
    )
    add(
        "- En sidevisning måles som vægurstid for de kald, frontenden udsender for siden "
        "(se `backend/perf/load.py`): dashboard = `getDashboardSummary`, `getDashboardMatrix`, "
        "`getEffectiveUnitMatrix`, `listDashboardActionsDue` og `listDashboardReviewsDue` "
        "parallelt; register = `listOwnedRisks` (limit 25; 15 % sorteret på residualScore, "
        "15 % med søgning); åbn = `getRisk` efterfulgt af `listUnitObjectives`, "
        "`listUnitCategories` og `listUnitMembers` parallelt; gem = én PATCH/POST-rundtur."
    )
    add(
        f"- Opvarmning {cfg['warmup']:.0f} s pr. fase (ikke målt), derefter måling i "
        f"{cfg['duration']:.0f} s. Fase `single`: {cfg['vus']} samtidige brugere i én tenant "
        f"(kravet pr. tenant). Fase `multi`: {cfg['multi_tenants']} tenants × {cfg['vus']} "
        "samtidige brugere."
    )
    add(
        "- p50/p95/p99 er nearest-rank-percentiler over vellykkede sidevisninger; enhver "
        "HTTP-status ud over den forventede tælles som fejl. Kriteriet er p95 ≤ mål og 0 fejl."
    )
    add("")
    add("## 4. Resultater")
    for phase in results["phases"]:
        add("")
        add(f"### Fase `{phase['name']}` – {phase['description']}")
        add("")
        add("| Scenarie | Mål p95 | Antal | p50 | p95 | p99 | Max | Fejl | Resultat |")
        add("|---|---|---|---|---|---|---|---|---|")
        for scenario, stats in phase["scenarios"].items():
            verdict = "OK" if stats["passed"] else "**IKKE OK**"
            add(
                f"| {SCENARIO_LABELS.get(scenario, scenario)} | "
                f"{_fmt(stats['target_ms'])} ms | {stats['samples']} | {_fmt(stats['p50'])} | "
                f"{_fmt(stats['p95'])} | {_fmt(stats['p99'])} | {_fmt(stats['max'])} | "
                f"{stats['errors']} | {verdict} |"
            )
        add("")
        add("Opdeling (ms, p50 / p95 / max):")
        add("")
        add("| Scenarie | Variant | Antal | p50 | p95 | Max |")
        add("|---|---|---|---|---|---|")
        for scenario, stats in phase["scenarios"].items():
            for variant, b in stats["breakdown"].items():
                add(
                    f"| {scenario} | {variant} | {b['samples']} | {_fmt(b['p50'])} | "
                    f"{_fmt(b['p95'])} | {_fmt(b['max'])} |"
                )
        add("")
        add("Serverside varighed pr. rute (`durationMs` fra request-timing-loggen, ms):")
        add("")
        add("| Rute | Antal | p50 | p95 | p99 | Max | 4xx/5xx |")
        add("|---|---|---|---|---|---|---|")
        for route, s in phase["server_routes"].items():
            add(
                f"| `{route}` | {s['samples']} | {_fmt(s['p50'])} | {_fmt(s['p95'])} | "
                f"{_fmt(s['p99'])} | {_fmt(s['max'])} | {s['errors']} |"
            )
        errors = {
            k: v["error_examples"] for k, v in phase["scenarios"].items() if v["error_examples"]
        }
        if errors:
            add("")
            add("Fejleksempler:")
            add("")
            for scenario, examples in errors.items():
                for example in examples:
                    add(f"- `{scenario}`: `{example}`")
    add("")
    add("## 5. Forbehold")
    add("")
    for caveat in CAVEATS:
        add(f"- {caveat}")
    if notes:
        add("")
        add("## 6. Fund og anbefalinger")
        add("")
        add(notes.strip())
    add("")
    add(f"## {7 if notes else 6}. Reproduktion")
    add("")
    add("```bash")
    add("cd backend")
    add(command)
    add("```")
    add("")
    add(
        "Kræver `RISK_TEST_DATABASE_URL` (rolle med CREATEDB/CREATEROLE). Resultater: "
        f"`{results['json_file']}`; rå målinger pr. sidevisning: `{results['samples_file']}` "
        "(ikke versioneret)."
    )
    add("")
    return "\n".join(lines)
