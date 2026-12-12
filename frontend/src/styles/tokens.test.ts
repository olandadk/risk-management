// @vitest-environment node
import { readFileSync, readdirSync, statSync } from 'node:fs';
import { join, relative } from 'node:path';
import { fileURLToPath } from 'node:url';
import { describe, expect, it } from 'vitest';

const SRC = fileURLToPath(new URL('..', import.meta.url));
const TOKENS = join(SRC, 'styles', 'tokens.css');
/** F5-12: eneste sted for zonepræsentation (05 §11.3); nøglet på API-værdien. */
const ZONES = join(SRC, 'styles', 'zones.css');
const API_ZONES = ['GREEN', 'YELLOW', 'ORANGE', 'RED'];

function files(dir: string): string[] {
  return readdirSync(dir).flatMap((name) => {
    const path = join(dir, name);
    if (statSync(path).isDirectory()) return name === 'generated' ? [] : files(path);
    return /\.(css|tsx?)$/.test(name) && !name.endsWith('.test.ts') ? [path] : [];
  });
}

const COLOR_LITERAL = /#[0-9a-fA-F]{3,8}\b|\b(?:rgb|hsl)a?\(\s*\d/;

describe('design tokens', () => {
  it('definerer ingen risikofarver eller farvezoner', () => {
    const tokens = readFileSync(TOKENS, 'utf8');
    const names = [...tokens.matchAll(/--([a-z0-9-]+)\s*:/g)].map((m) => m[1]);
    expect(names.length).toBeGreaterThan(0);
    expect(names.filter((n) => /risk|zone|matrix|appetite|green|amber|yellow|orange|red/.test(n ?? ''))).toEqual([]);
  });

  it('har ingen hardkodede farver uden for tokens.css', () => {
    const offenders = files(SRC)
      .filter((path) => path !== TOKENS && path !== ZONES)
      .filter((path) => COLOR_LITERAL.test(readFileSync(path, 'utf8')))
      .map((path) => relative(SRC, path));
    expect(offenders).toEqual([]);
  });

  it('zonepræsentation er kun nøglet på API-zoner (MAT-007)', () => {
    const zones = readFileSync(ZONES, 'utf8');
    const selectors = [...zones.matchAll(/\.zone--([A-Za-z]+)/g)].map((m) => m[1]);
    expect([...new Set(selectors)].sort()).toEqual([...API_ZONES].sort());
    expect(zones).not.toMatch(/score/i);
  });

  it('frontend udleder aldrig farve af scoreintervaller (UX-A14)', () => {
    const offenders = files(SRC)
      .filter((path) => /\.tsx?$/.test(path))
      .filter((path) => /\bscore\s*(?:[<>]=?)\s*\d/.test(readFileSync(path, 'utf8')))
      .map((path) => relative(SRC, path));
    expect(offenders).toEqual([]);
  });
});
