"""CLI: `python -m perf.run` (køres fra `backend/`).

1. Opretter en midlertidig database (eller genbruger en bevaret via `--reuse-db`) og seeder
   realistisk kapacitet (01 §23.4).
2. Starter API'et som separat uvicorn-proces med `--workers N`.
3. Kører faserne `single` (N brugere i én tenant) og `multi` (flere tenants samtidig).
4. Skriver JSON-resultater og markdown-rapport og returnerer exit-kode 1, hvis et p95-mål
   overskrides, eller der er fejl.
"""

import argparse
import asyncio
import json
import os
import shlex
import subprocess
import sys
import tempfile
import time
import uuid
from dataclasses import asdict
from datetime import date
from pathlib import Path
from typing import Any

import httpx

from perf.auth import KEY_FILE_ENV, TokenSigner, write_private_key
from perf.database import (
    BACKEND_DIR,
    PerfDatabase,
    create_database,
    drop_database,
    server_version,
)
from perf.load import API, run_phase
from perf.report import environment, render_markdown, scenario_stats, server_route_stats
from perf.seed import SeedConfig, SeedResult, seed

REPO_DIR = BACKEND_DIR.parent
DEFAULT_REPORT = REPO_DIR / "docs" / "operations" / f"performance-report-{date.today()}.md"
DEFAULT_OUTPUT = BACKEND_DIR / "perf" / "results"


def log(message: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {message}", flush=True)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python -m perf.run",
        description="Belastningstest af p95-målene i 01 §23.4 / 06 Fase 12.",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    db = parser.add_argument_group("database og data")
    db.add_argument(
        "--admin-url",
        default=os.environ.get("RISK_TEST_DATABASE_URL"),
        help="Admin-URL (CREATEDB/CREATEROLE); standard er $RISK_TEST_DATABASE_URL",
    )
    db.add_argument("--tenants", type=int, default=50)
    db.add_argument(
        "--full-tenants",
        type=int,
        default=None,
        help="Antal tenants i fuld størrelse (standard: alle)",
    )
    db.add_argument("--risks", type=int, default=5_000, help="Risici pr. fuld tenant")
    db.add_argument("--light-risks", type=int, default=200, help="Risici pr. øvrig tenant")
    db.add_argument("--users", type=int, default=100, help="Brugere pr. tenant")
    db.add_argument("--programs", type=int, default=5)
    db.add_argument("--projects", type=int, default=30)
    db.add_argument("--largest-unit-risks", type=int, default=900)
    db.add_argument("--seed-jobs", type=int, default=4, help="Parallelle seed-transaktioner")
    db.add_argument(
        "--keep-db",
        action="store_true",
        help="Bevar database og roller (oplysninger skrives til <output-dir>/database.json)",
    )
    db.add_argument(
        "--reuse-db",
        type=Path,
        default=None,
        help="Genbrug en bevaret database (database.json fra en kørsel med --keep-db)",
    )
    db.add_argument("--seed-only", action="store_true", help="Seed og stop (kræver --keep-db)")

    load = parser.add_argument_group("belastning")
    load.add_argument("--workers", type=int, default=2, help="uvicorn-workers")
    load.add_argument("--port", type=int, default=8765)
    load.add_argument("--vus", type=int, default=20, help="Samtidige brugere pr. tenant")
    load.add_argument("--multi-tenants", type=int, default=3, help="Tenants i fasen multi")
    load.add_argument("--phases", default="single,multi", help="Kommasepareret: single,multi")
    load.add_argument("--warmup", type=float, default=30.0, help="Opvarmning pr. fase (s)")
    load.add_argument("--duration", type=float, default=180.0, help="Måling pr. fase (s)")
    load.add_argument("--think-min", type=float, default=0.5, help="Min. tænketid (s)")
    load.add_argument("--think-max", type=float, default=2.0, help="Maks. tænketid (s)")

    out = parser.add_argument_group("output")
    out.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    out.add_argument("--report", type=Path, default=DEFAULT_REPORT, help="Markdown-rapport")
    out.add_argument("--no-report", action="store_true", help="Skriv ikke markdown-rapporten")
    out.add_argument(
        "--notes", type=Path, default=None, help="Markdown med fund, der indsættes i rapporten"
    )
    return parser.parse_args(argv)


def start_server(
    database: PerfDatabase, args: argparse.Namespace, key_file: Path, log_file: Path
) -> subprocess.Popen[bytes]:
    env = {
        **os.environ,
        "RISK_DATABASE_URL": database.app_url,
        "RISK_IDENTITY_RESOLVER_DATABASE_URL": database.resolver_url,
        "RISK_LOG_LEVEL": "INFO",
        "RISK_ENVIRONMENT": "perf",
        KEY_FILE_ENV: str(key_file),
    }
    env.pop("RISK_ENTRA_AUDIENCE", None)
    cmd = [
        sys.executable,
        "-m",
        "uvicorn",
        "perf.app:create_perf_app",
        "--factory",
        "--host",
        "127.0.0.1",
        "--port",
        str(args.port),
        "--workers",
        str(args.workers),
        "--no-access-log",
        "--log-level",
        "warning",
    ]
    with log_file.open("wb") as sink:
        return subprocess.Popen(  # noqa: S603 – fast kommando, ingen brugerinput i shell
            cmd, cwd=BACKEND_DIR, env=env, stdout=sink, stderr=subprocess.STDOUT
        )


def wait_ready(base_url: str, process: subprocess.Popen[bytes], timeout: float = 90.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if process.poll() is not None:
            raise RuntimeError("uvicorn stoppede under opstart (se serverloggen)")
        try:
            if httpx.get(f"{base_url}{API}/health/ready", timeout=2).status_code == 200:
                return
        except httpx.HTTPError:
            pass
        time.sleep(0.5)
    raise RuntimeError("API'et blev ikke klar")


def smoke_check(base_url: str, seeded: SeedResult, signer: TokenSigner) -> None:
    """Fejl tidligt, hvis auth/tenantkontekst ikke virker (fx forkert nøgle)."""
    tenant = seeded.tenants[0]
    user = tenant.users[1]
    token = signer.token(uuid.UUID(tenant.entra_tid), uuid.UUID(user.oid), user.name)
    response = httpx.get(
        f"{base_url}{API}/me", headers={"Authorization": f"Bearer {token}"}, timeout=10
    )
    if response.status_code != 200:
        raise RuntimeError(f"getMe fejlede: HTTP {response.status_code} {response.text[:200]}")


def _display(path: Path) -> str:
    resolved = path.resolve()
    return str(resolved.relative_to(REPO_DIR)) if resolved.is_relative_to(REPO_DIR) else str(path)


def stop_server(process: subprocess.Popen[bytes]) -> None:
    process.terminate()
    try:
        process.wait(timeout=30)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    args.full_tenants = args.tenants if args.full_tenants is None else args.full_tenants
    phases = [p.strip() for p in args.phases.split(",") if p.strip()]
    if not set(phases) <= {"single", "multi"}:
        raise SystemExit("--phases må kun indeholde single og multi")
    if args.multi_tenants > min(args.tenants, args.full_tenants) and "multi" in phases:
        raise SystemExit("--multi-tenants må ikke overstige antallet af fulde tenants")
    if args.vus >= args.users:
        raise SystemExit("--vus skal være mindre end --users (bruger 0 er administrator)")
    args.output_dir.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    manifest_file = args.output_dir / "seed-manifest.json"
    db_file = args.output_dir / "database.json"

    if args.reuse_db:
        database = PerfDatabase.load(args.reuse_db)
        seeded = SeedResult.from_json(json.loads(manifest_file.read_text()))
        keep = True
        log(f"Genbruger database {database.name} ({len(seeded.tenants)} tenants)")
    else:
        if not args.admin_url:
            raise SystemExit("Angiv --admin-url eller RISK_TEST_DATABASE_URL")
        keep = args.keep_db
        log("Opretter midlertidig database og kører alembic upgrade head …")
        database = create_database(args.admin_url)
        log(f"Database {database.name} klar")
        try:
            config = SeedConfig(
                tenants=args.tenants,
                full_tenants=args.full_tenants,
                users_per_tenant=args.users,
                risks_per_tenant=args.risks,
                programs=args.programs,
                projects=args.projects,
                largest_unit_risks=args.largest_unit_risks,
                light_risks_per_tenant=args.light_risks,
                jobs=args.seed_jobs,
            )
            log(f"Seeder {args.tenants} tenants ({args.full_tenants} i fuld størrelse) …")
            seeded = seed(database, config, log=lambda m: log(m))
            log(f"Seeding færdig på {seeded.seconds:.0f} s: {seeded.counts}")
            manifest_file.write_text(json.dumps(seeded.to_json()))
            if keep:
                database.save(db_file)
                log(f"Database bevares; genbrug med --reuse-db {db_file}")
        except BaseException:
            drop_database(database)  # ufuldstændig seeding kan ikke genbruges
            raise
    if args.seed_only:
        if not keep:
            drop_database(database)
        return 0

    passed = True
    try:
        with tempfile.TemporaryDirectory(prefix="risk-perf-") as tmp:
            key_file = Path(tmp) / "perf-key.pem"
            write_private_key(key_file)
            signer = TokenSigner(key_file)
            log_file = args.output_dir / f"server-{stamp}.log"
            base_url = f"http://127.0.0.1:{args.port}"
            log(f"Starter uvicorn ({args.workers} workers) – log: {log_file}")
            process = start_server(database, args, key_file, log_file)
            try:
                wait_ready(base_url, process)
                smoke_check(base_url, seeded, signer)
                phase_results = []
                for name in phases:
                    tenants = seeded.tenants[: 1 if name == "single" else args.multi_tenants]
                    recorder = asyncio.run(
                        run_phase(
                            name=name,
                            base_url=base_url,
                            tenants=tenants,
                            users_per_tenant=args.vus,
                            signer=signer,
                            warmup=args.warmup,
                            duration=args.duration,
                            think=(args.think_min, args.think_max),
                            log=log,
                        )
                    )
                    stats = scenario_stats(recorder.samples)
                    time.sleep(1.0)  # lad serverloggen blive skrevet færdig
                    description = (
                        f"{args.vus} samtidige brugere i 1 tenant"
                        if name == "single"
                        else f"{len(tenants)} tenants × {args.vus} samtidige brugere"
                    )
                    phase_results.append(
                        {
                            "name": name,
                            "description": description,
                            "window": recorder.window,
                            "scenarios": stats,
                            "server_routes": server_route_stats(log_file, recorder.window),
                            "samples": [asdict(s) for s in recorder.samples],
                        }
                    )
                    for scenario, s in stats.items():
                        log(
                            f"    {scenario:16s} n={s['samples']:5d} p50={s['p50']:7.1f}"
                            f" p95={s['p95']:7.1f} p99={s['p99']:7.1f} max={s['max']:7.1f}"
                            f" fejl={s['errors']} {'OK' if s['passed'] else 'IKKE OK'}"
                        )
            finally:
                stop_server(process)
        passed = all(s["passed"] for p in phase_results for s in p["scenarios"].values())
        results: dict[str, Any] = {
            "date": str(date.today()),
            "passed": passed,
            "environment": environment(server_version(database), args.workers),
            "config": {
                "tenants": args.tenants,
                "full_tenants": args.full_tenants,
                "risks": args.risks,
                "light_risks": args.light_risks,
                "users": args.users,
                "programs": args.programs,
                "projects": args.projects,
                "largest_unit_risks": args.largest_unit_risks,
                "seed_jobs": seeded.config.get("jobs", args.seed_jobs),
                "workers": args.workers,
                "vus": args.vus,
                "multi_tenants": args.multi_tenants,
                "warmup": args.warmup,
                "duration": args.duration,
                "think_min": args.think_min,
                "think_max": args.think_max,
            },
            "seed": {
                "seconds": seeded.seconds,
                "counts": seeded.counts,
                "tenant_seconds": [t.seconds for t in seeded.tenants],
            },
            "phases": phase_results,
        }
        json_file = args.output_dir / f"results-{stamp}.json"
        samples_file = args.output_dir / f"samples-{stamp}.jsonl"
        with samples_file.open("w") as sink:
            for phase in phase_results:
                for sample in phase.pop("samples"):
                    sink.write(json.dumps(sample) + "\n")
        results["json_file"] = _display(json_file)
        results["samples_file"] = _display(samples_file)
        json_file.write_text(json.dumps(results, indent=1, default=str))
        log(f"Resultater: {json_file}")
        if not args.no_report:
            command = ".venv/bin/python -m perf.run " + shlex.join(
                argv if argv is not None else sys.argv[1:]
            )
            notes = args.notes.read_text() if args.notes else None
            args.report.parent.mkdir(parents=True, exist_ok=True)
            args.report.write_text(render_markdown(results, command, notes))
            log(f"Rapport: {args.report}")
    finally:
        if not keep:
            log(f"Sletter database {database.name} og midlertidige roller")
            drop_database(database)
    log("BESTÅET" if passed else "IKKE BESTÅET")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
