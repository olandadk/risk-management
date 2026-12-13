/**
 * 06 §6 Fase 11 exit-kriterie og Gate D: »Ingen hardkodede labels i komponenter« og »Dansk og
 * engelsk er ressourcebaseret« (05 §9, §10.2). Kildekoden parses med TypeScript-compileren:
 * - JSX-tekst med bogstaver og tekstattributter (aria-label, title, placeholder, alt, label)
 *   må ikke være literal tekst;
 * - alle statiske nøgler i `t('…')` skal findes på både dansk og engelsk.
 */
import ts from 'typescript';
import { describe, expect, it } from 'vitest';
import { resources } from './index';

const sources = import.meta.glob<string>(['../**/*.{ts,tsx}', '!../**/*.test.{ts,tsx}', '!../test/**', '!../api/generated/**'], {
  query: '?raw',
  import: 'default',
  eager: true,
});

const TEXT_ATTRIBUTES = new Set(['aria-label', 'title', 'placeholder', 'alt', 'label', 'aria-description']);
const LETTERS = /\p{L}{2,}/u;

function parse(path: string, text: string) {
  return ts.createSourceFile(path, text, ts.ScriptTarget.Latest, true, path.endsWith('.tsx') ? ts.ScriptKind.TSX : ts.ScriptKind.TS);
}

function walk(node: ts.Node, visit: (node: ts.Node) => void) {
  visit(node);
  node.forEachChild((child) => walk(child, visit));
}

function where(file: ts.SourceFile, node: ts.Node): string {
  const { line } = file.getLineAndCharacterOfPosition(node.getStart(file));
  return `${file.fileName.replace(/^\.\.\//, 'src/')}:${line + 1}`;
}

/** Statiske strengværdier i et `t()`-argument: literal eller betinget udtryk med literals. */
function literalKeys(node: ts.Expression): string[] {
  if (ts.isStringLiteral(node) || ts.isNoSubstitutionTemplateLiteral(node)) return [node.text];
  if (ts.isConditionalExpression(node)) return [...literalKeys(node.whenTrue), ...literalKeys(node.whenFalse)];
  if (ts.isParenthesizedExpression(node)) return literalKeys(node.expression);
  return [];
}

function isTranslateCall(node: ts.CallExpression): boolean {
  const callee = node.expression;
  return (
    (ts.isIdentifier(callee) && callee.text === 't') ||
    (ts.isPropertyAccessExpression(callee) && callee.name.text === 't' && ts.isIdentifier(callee.expression))
  );
}

function hasKey(bundle: object, key: string): boolean {
  const lookup = (k: string) =>
    k.split('.').reduce<unknown>((node, part) => (node as Record<string, unknown> | undefined)?.[part], bundle);
  return typeof lookup(key) === 'string' || typeof lookup(`${key}_one`) === 'string';
}

function hardcoded(file: ts.SourceFile): string[] {
  const violations: string[] = [];
  walk(file, (node) => {
    if (ts.isJsxText(node) && LETTERS.test(node.text.trim())) {
      violations.push(`${where(file, node)} tekst »${node.text.trim()}«`);
    }
    if (
      ts.isJsxAttribute(node) &&
      TEXT_ATTRIBUTES.has(node.name.getText(file)) &&
      node.initializer &&
      ts.isStringLiteral(node.initializer) &&
      LETTERS.test(node.initializer.text)
    ) {
      violations.push(`${where(file, node)} ${node.name.getText(file)}="${node.initializer.text}"`);
    }
  });
  return violations;
}

const files = Object.entries(sources).map(([path, text]) => parse(path, text));

describe('lokalisering af komponenter', () => {
  it('finder kildefilerne', () => {
    expect(files.length).toBeGreaterThan(50);
    expect(files.some((f) => f.fileName.endsWith('OnboardingPage.tsx'))).toBe(true);
  });

  it('opdager hardkodet tekst (kontrol af scanneren)', () => {
    const sample = parse('x.tsx', 'const a = <p title="Gem">Ændringer gemt <b>{t("x")}</b> 3</p>;');
    expect(hardcoded(sample)).toHaveLength(2);
  });

  it('har ingen hardkodet JSX-tekst eller tekstattributter', () => {
    expect(files.flatMap(hardcoded)).toEqual([]);
  });

  it('bruger kun i18n-nøgler, der findes på dansk og engelsk', () => {
    const missing: string[] = [];
    let checked = 0;
    for (const file of files) {
      walk(file, (node) => {
        if (!ts.isCallExpression(node) || !isTranslateCall(node) || node.arguments.length === 0) return;
        const [first] = node.arguments;
        if (!first) return;
        for (const key of literalKeys(first)) {
          checked += 1;
          for (const lang of ['da', 'en'] as const) {
            if (!hasKey(resources[lang].common, key)) missing.push(`${where(file, node)} ${lang}:${key}`);
          }
        }
      });
    }
    expect(checked).toBeGreaterThan(300);
    expect(missing).toEqual([]);
  });
});
