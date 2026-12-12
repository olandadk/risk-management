import { describe, expect, it } from 'vitest';
import i18n, { detectInitialLanguage, initI18n, resources } from './index';

function keys(obj: object, prefix = ''): string[] {
  return Object.entries(obj).flatMap(([k, v]) =>
    typeof v === 'object' && v !== null ? keys(v, `${prefix}${k}.`) : [`${prefix}${k}`],
  );
}

describe('i18n', () => {
  it('har identiske nøgler på dansk og engelsk', () => {
    expect(keys(resources.en.common).sort()).toEqual(keys(resources.da.common).sort());
  });

  it('har ingen tomme oversættelser', () => {
    for (const lang of [resources.da.common, resources.en.common]) {
      const flat = keys(lang).map((k) => k.split('.').reduce<unknown>((o, p) => (o as Record<string, unknown>)[p], lang));
      expect(flat.every((v) => typeof v === 'string' && v.trim().length > 0)).toBe(true);
    }
  });

  it('opdaterer html lang ved sprogskift', async () => {
    await initI18n('da');
    expect(document.documentElement.lang).toBe('da');
    await i18n.changeLanguage('en');
    expect(document.documentElement.lang).toBe('en');
  });

  it.each([
    [['en-GB', 'da'], 'en'],
    [['da-DK'], 'da'],
    [['de-DE'], 'da'],
    [[], 'da'],
  ] as const)('vælger startsprog for %j → %s', (languages, expected) => {
    expect(detectInitialLanguage(languages)).toBe(expected);
  });
});
