// Reproducerbarhedstjek (06 §6 Fase 1): regenererer klienttyperne fra docs/04-api-spec.yaml
// i en midlertidig fil og fejler, hvis den committede src/api/generated/schema.d.ts afviger.
import { execFileSync } from 'node:child_process';
import { mkdtempSync, readFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const spec = resolve(root, '../docs/04-api-spec.yaml');
const committed = resolve(root, 'src/api/generated/schema.d.ts');
const dir = mkdtempSync(join(tmpdir(), 'api-check-'));
const fresh = join(dir, 'schema.d.ts');

try {
  execFileSync(resolve(root, 'node_modules/.bin/openapi-typescript'), [spec, '-o', fresh], {
    stdio: 'inherit',
  });
  if (readFileSync(fresh, 'utf8') !== readFileSync(committed, 'utf8')) {
    console.error('FEJL: src/api/generated/schema.d.ts er ikke i sync med docs/04-api-spec.yaml.');
    console.error('Kør `npm run api:generate` og commit resultatet.');
    process.exit(1);
  }
  console.log('OK: genereret API-klient matcher docs/04-api-spec.yaml');
} finally {
  rmSync(dir, { recursive: true, force: true });
}
