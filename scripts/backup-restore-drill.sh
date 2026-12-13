#!/usr/bin/env bash
# Backup/restore-drill (01 §23.5, 06 Gate F »Backup/restore er testet«).
#
# Kører mod den lokale Docker-PostgreSQL (container `risk-mvp-postgres`):
#   1. Opretter en frisk kildedatabase og kører `alembic upgrade head`.
#   2. Indsætter et lille, realistisk datasæt via runtime-rollen (risk_app) med tenantkontekst.
#   3. `pg_dump -Fc` (inde i containeren) → restore i en ny, tom database med `pg_restore`.
#   4. Verificerer: alembic_version, rækketal pr. tabel, FORCE RLS-flag, funktionsejere,
#      SECURITY DEFINER, search_path, grants til risk_app/risk_identity_resolver samt
#      RLS fail-closed (runtime-rolle uden app.tenant_id ser 0 rækker; med kontekst ses rækkerne).
#   5. Udskriver dump- og restore-varighed og rydder op.
#
# Klyngeroller (risk_app, risk_identity_resolver, risk_identity_definer) er IKKE en del af en
# enkelt databases pg_dump. De oprettes af 02b (migration 0002) eller gendannes med
# `pg_dumpall --roles-only`. Drillen restorer i samme klynge, hvor rollerne allerede findes.
#
# Miljø:
#   RISK_TEST_DATABASE_URL  admin-URL (SQLAlchemy-format), lokalt
#                           postgresql+psycopg://risk_owner:local_dev_password@localhost:5432/risk_mvp
#   RISK_PG_CONTAINER       containernavn (standard: risk-mvp-postgres)
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CONTAINER="${RISK_PG_CONTAINER:-risk-mvp-postgres}"
ADMIN_URL="${RISK_TEST_DATABASE_URL:-postgresql+psycopg://risk_owner:local_dev_password@localhost:5432/risk_mvp}"
PY="$ROOT/backend/.venv/bin/python"
ALEMBIC="$ROOT/backend/.venv/bin/alembic"

# URL-dele (bruger, password, host, port) – uden at udskrive password.
read -r PGUSER_ADMIN PGPASS_ADMIN PGHOSTPORT < <("$PY" - "$ADMIN_URL" <<'EOF'
import sys
from sqlalchemy.engine import make_url
u = make_url(sys.argv[1])
print(u.username, u.password or "", f"{u.host or 'localhost'}:{u.port or 5432}")
EOF
)

SUFFIX="$("$PY" -c 'import secrets; print(secrets.token_hex(4))')"
SRC_DB="risk_drill_src_${SUFFIX}"
DST_DB="risk_drill_dst_${SUFFIX}"
APP_ROLE="risk_app_drill_${SUFFIX}"
APP_PW="$("$PY" -c 'import secrets; print(secrets.token_hex(16))')"
DUMP_PATH="/tmp/${SRC_DB}.dump"

sa_url() { echo "postgresql+psycopg://${PGUSER_ADMIN}:${PGPASS_ADMIN}@${PGHOSTPORT}/$1"; }
app_url() { echo "postgresql+psycopg://${APP_ROLE}:${APP_PW}@${PGHOSTPORT}/$1"; }

psql_c() { # psql_c <db> <sql>  (unaligned, tuples only, fejl stopper)
  docker exec -i -e PGPASSWORD="$PGPASS_ADMIN" "$CONTAINER" \
    psql -X -q -v ON_ERROR_STOP=1 -At -U "$PGUSER_ADMIN" -d "$1" -c "$2"
}

now_ms() { "$PY" -c 'import time; print(int(time.time()*1000))'; }

cleanup() {
  set +e
  docker exec "$CONTAINER" rm -f "$DUMP_PATH" >/dev/null 2>&1
  for db in "$SRC_DB" "$DST_DB"; do
    psql_c postgres "DROP DATABASE IF EXISTS \"$db\" WITH (FORCE)" >/dev/null 2>&1
  done
  psql_c postgres "DROP ROLE IF EXISTS \"$APP_ROLE\"" >/dev/null 2>&1
}
trap cleanup EXIT

FAILURES=0
check_equal() { # check_equal <navn> <kilde> <mål>
  if [[ "$2" == "$3" ]]; then
    echo "  OK    $1"
  else
    echo "  FEJL  $1"
    diff <(echo "$2") <(echo "$3") | sed 's/^/        /' || true
    FAILURES=$((FAILURES + 1))
  fi
}
check_same_query() { # check_same_query <navn> <sql>: samme resultat i kilde og mål (SQL-fejl stopper)
  local src dst
  src="$(psql_c "$SRC_DB" "$2")"
  dst="$(psql_c "$DST_DB" "$2")"
  [[ -n "$src" ]] || { echo "  FEJL  $1 (tomt resultat i kilden)"; FAILURES=$((FAILURES + 1)); return; }
  check_equal "$1" "$src" "$dst"
}
check_true() { # check_true <navn> <0|1>
  if [[ "$2" == "1" ]]; then echo "  OK    $1"; else echo "  FEJL  $1"; FAILURES=$((FAILURES + 1)); fi
}
check_query_true() { # check_query_true <navn> <sql, der returnerer 0|1 i gendannet DB>
  local result
  result="$(psql_c "$DST_DB" "$2")"
  check_true "$1" "$result"
}

echo "== 1. Kildedatabase $SRC_DB + alembic upgrade head"
psql_c postgres "CREATE DATABASE \"$SRC_DB\""
(cd "$ROOT/backend" && RISK_MIGRATION_DATABASE_URL="$(sa_url "$SRC_DB")" "$ALEMBIC" -c alembic.ini upgrade head) \
  2>&1 | sed 's/^/  /'
psql_c postgres "CREATE ROLE \"$APP_ROLE\" LOGIN PASSWORD '$APP_PW' IN ROLE risk_app"

echo "== 2. Datasæt via runtime-rollen (risk_app) med tenantkontekst"
(cd "$ROOT/backend" && PYTHONPATH=. DRILL_APP_URL="$(app_url "$SRC_DB")" "$PY" - <<'EOF'
import asyncio, os
from app.infrastructure.database import create_engine, create_session_factory
from app.infrastructure.db.tenant_session import tenant_transaction
from tests.integration.factories import add_assessment, add_draft_risk, add_unit, add_user, create_world

async def main() -> None:
    engine = create_engine(os.environ["DRILL_APP_URL"])
    factory = create_session_factory(engine)
    try:
        for t in range(3):
            world = await create_world(factory, name=f"Drill tenant {t + 1}")
            async with tenant_transaction(factory, world.tenant.scope) as tx:
                admin = world.tenant.admin_user_id
                for _ in range(4):
                    await add_user(tx, entra_tenant_id=world.tenant.entra_tenant_id)
                second_unit = await add_unit(tx, admin)
                for i in range(10):
                    unit = world.unit_id if i % 2 == 0 else second_unit
                    risk = await add_draft_risk(tx, unit, admin, title=f"Drill-risiko {i + 1}")
                    if i < 6:
                        await add_assessment(tx, risk.id, unit, world.matrix_version_id, admin)
        print("  3 tenants, 15 brugere, 6 enheder, 30 risici, 18 vurderinger indsat")
    finally:
        await engine.dispose()

asyncio.run(main())
EOF
)

# Verifikationsforespørgsler (køres identisk mod kilde og mål).
Q_ALEMBIC="SELECT version_num FROM public.alembic_version ORDER BY 1"
Q_TABLES="SELECT n.nspname||'.'||c.relname FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
  WHERE c.relkind IN ('r','p') AND n.nspname='risk_management' ORDER BY 1"
Q_RLS="SELECT c.relname||' rls='||c.relrowsecurity||' force='||c.relforcerowsecurity||' owner='||pg_get_userbyid(c.relowner)
  FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
  WHERE c.relkind IN ('r','p') AND n.nspname='risk_management' ORDER BY 1"
Q_POLICIES="SELECT tablename||' '||policyname||' '||cmd||' '||array_to_string(roles,',')||' '||coalesce(qual,'')||' '||coalesce(with_check,'')
  FROM pg_policies WHERE schemaname='risk_management' ORDER BY 1"
Q_FUNCS="SELECT p.oid::regprocedure::text||' owner='||pg_get_userbyid(p.proowner)||' secdef='||p.prosecdef
  ||' config='||coalesce(array_to_string(p.proconfig,';'),'')||' acl='||coalesce(p.proacl::text,'')
  FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace WHERE n.nspname='risk_management' ORDER BY 1"
Q_TABLE_GRANTS="SELECT grantee||' '||table_name||' '||string_agg(privilege_type,',' ORDER BY privilege_type)
  FROM information_schema.role_table_grants WHERE table_schema='risk_management'
  AND grantee IN ('risk_app','risk_identity_resolver','risk_identity_definer','PUBLIC')
  GROUP BY grantee, table_name ORDER BY 1"
Q_SCHEMA_ACL="SELECT nspname||' owner='||pg_get_userbyid(nspowner)||' acl='||coalesce(nspacl::text,'')
  FROM pg_namespace WHERE nspname IN ('risk_management','public') ORDER BY 1"
Q_VIEWS="SELECT c.relname||' '||coalesce(array_to_string(c.reloptions,','),'') FROM pg_class c
  JOIN pg_namespace n ON n.oid=c.relnamespace WHERE c.relkind='v' AND n.nspname='risk_management' ORDER BY 1"
Q_TRIGGERS="SELECT tgrelid::regclass::text||' '||tgname||' '||tgenabled::text FROM pg_trigger
  WHERE NOT tgisinternal ORDER BY 1"

row_counts() { # row_counts <db>
  local tables sql=""
  tables="$(psql_c "$1" "$Q_TABLES")"
  while IFS= read -r t; do
    [[ -z "$t" ]] && continue
    sql+="SELECT '$t', count(*) FROM $t UNION ALL "
  done <<<"$tables"
  psql_c "$1" "${sql% UNION ALL } ORDER BY 1"
}

echo "== 3. pg_dump -Fc ($SRC_DB)"
t0="$(now_ms)"
docker exec -e PGPASSWORD="$PGPASS_ADMIN" "$CONTAINER" \
  pg_dump -U "$PGUSER_ADMIN" -d "$SRC_DB" -Fc -f "$DUMP_PATH"
t1="$(now_ms)"
DUMP_MS=$((t1 - t0))
DUMP_SIZE="$(docker exec "$CONTAINER" stat -c %s "$DUMP_PATH")"
echo "  dump: ${DUMP_MS} ms, ${DUMP_SIZE} bytes"

echo "== 4. pg_restore i tom database $DST_DB"
psql_c postgres "CREATE DATABASE \"$DST_DB\""
t0="$(now_ms)"
docker exec -e PGPASSWORD="$PGPASS_ADMIN" "$CONTAINER" \
  pg_restore -U "$PGUSER_ADMIN" -d "$DST_DB" --exit-on-error "$DUMP_PATH"
t1="$(now_ms)"
RESTORE_MS=$((t1 - t0))
echo "  restore: ${RESTORE_MS} ms"

echo "== 5. Verifikation (kilde vs. gendannet)"
for pair in \
  "alembic_version:$Q_ALEMBIC" \
  "tabeller:$Q_TABLES" \
  "RLS/FORCE RLS/ejer pr. tabel:$Q_RLS" \
  "RLS-policies:$Q_POLICIES" \
  "funktioner (ejer, SECURITY DEFINER, search_path, EXECUTE-acl):$Q_FUNCS" \
  "tabelgrants (risk_app/resolver/definer/PUBLIC):$Q_TABLE_GRANTS" \
  "schema-ejer og -acl:$Q_SCHEMA_ACL" \
  "views (security_invoker):$Q_VIEWS" \
  "triggere:$Q_TRIGGERS"; do
  name="${pair%%:*}"; q="${pair#*:}"
  check_same_query "$name" "$q"
done
SRC_COUNTS="$(row_counts "$SRC_DB")"
DST_COUNTS="$(row_counts "$DST_DB")"
check_equal "rækketal pr. tabel" "$SRC_COUNTS" "$DST_COUNTS"

check_query_true "alembic head findes i gendannet DB" \
  "SELECT (count(*)=1)::int FROM public.alembic_version"
check_query_true "alle tabeller med tenant_id har FORCE RLS" \
  "SELECT (count(*)=0)::int FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
     WHERE n.nspname='risk_management' AND c.relkind IN ('r','p') AND NOT c.relforcerowsecurity
     AND EXISTS (SELECT 1 FROM pg_attribute a WHERE a.attrelid=c.oid AND a.attname='tenant_id' AND NOT a.attisdropped)"
check_query_true "SECURITY DEFINER-funktioner ejes af risk_identity_definer" \
  "SELECT (count(*)>0 AND bool_and(pg_get_userbyid(p.proowner)='risk_identity_definer'))::int
     FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace WHERE n.nspname='risk_management' AND p.prosecdef"
check_query_true "risk_identity_resolver har EXECUTE på resolve_identity_tenants" \
  "SELECT bool_or(has_function_privilege('risk_identity_resolver', p.oid, 'EXECUTE'))::int
     FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
     WHERE n.nspname='risk_management' AND p.proname='resolve_identity_tenants'"
check_query_true "risk_app har IKKE EXECUTE på resolve_identity_tenants" \
  "SELECT (NOT bool_or(has_function_privilege('risk_app', p.oid, 'EXECUTE')))::int
     FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
     WHERE n.nspname='risk_management' AND p.proname='resolve_identity_tenants'"

echo "== 6. RLS fail-closed i gendannet DB (runtime-rolle $APP_ROLE)"
RLS_RESULT="$(cd "$ROOT/backend" && DRILL_URL="$(app_url "$DST_DB")" "$PY" - <<'EOF'
import os
import psycopg
from sqlalchemy.engine import make_url

url = make_url(os.environ["DRILL_URL"]).set(drivername="postgresql").render_as_string(hide_password=False)
with psycopg.connect(url) as conn:
    risks = conn.execute("SELECT count(*) FROM risk_management.risks").fetchone()[0]
    tenants = conn.execute("SELECT count(*) FROM risk_management.tenants").fetchone()[0]
print(risks, tenants)
EOF
)"
read -r NO_CTX_RISKS NO_CTX_TENANTS <<<"$RLS_RESULT"
check_true "uden app.tenant_id: 0 risici synlige (fik $NO_CTX_RISKS)" "$([[ "$NO_CTX_RISKS" == "0" && "$NO_CTX_TENANTS" == "0" ]] && echo 1 || echo 0)"

TENANT_IDS="$(psql_c "$DST_DB" "SELECT id FROM risk_management.tenants ORDER BY id")"
EXPECTED_PER_TENANT="$(psql_c "$DST_DB" "SELECT tenant_id||' '||count(*) FROM risk_management.risks GROUP BY tenant_id ORDER BY tenant_id")"
WITH_CTX="$(cd "$ROOT/backend" && DRILL_URL="$(app_url "$DST_DB")" DRILL_TENANTS="$TENANT_IDS" "$PY" - <<'EOF'
import os
import psycopg
from sqlalchemy.engine import make_url

url = make_url(os.environ["DRILL_URL"]).set(drivername="postgresql").render_as_string(hide_password=False)
with psycopg.connect(url) as conn:
    for tenant_id in os.environ["DRILL_TENANTS"].split():
        with conn.transaction():
            conn.execute("SELECT set_config('app.tenant_id', %s, true)", (tenant_id,))
            n = conn.execute("SELECT count(*) FROM risk_management.risks").fetchone()[0]
            foreign = conn.execute(
                "SELECT count(*) FROM risk_management.risks WHERE tenant_id <> %s::uuid", (tenant_id,)
            ).fetchone()[0]
        print(f"{tenant_id} {n}" if foreign == 0 else f"{tenant_id} LAEK:{foreign}")
EOF
)"
check_equal "med app.tenant_id: præcis tenantens egne risici" "$EXPECTED_PER_TENANT" "$WITH_CTX"

echo
echo "== Resultat"
echo "  Rækketal (kilde):"
echo "$SRC_COUNTS" | awk -F'|' '$2 != "0" {printf "    %-45s %s\n", $1, $2}'
echo "  pg_dump -Fc:  ${DUMP_MS} ms (${DUMP_SIZE} bytes)"
echo "  pg_restore:   ${RESTORE_MS} ms"
echo "  PostgreSQL:   $(psql_c postgres 'SHOW server_version')"
if [[ "$FAILURES" -gt 0 ]]; then
  echo "  DRILL FEJLEDE: $FAILURES kontrol(ler)"
  exit 1
fi
echo "  DRILL BESTÅET"
