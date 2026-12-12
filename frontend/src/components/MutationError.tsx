import { useTranslation } from 'react-i18next';

/**
 * Samtidige ændringer (05 §6.5): gem ikke automatisk, vis besked, tilbyd »Genindlæs seneste
 * version« og bevar brugerens ikke-gemte tekst, så den kan kopieres.
 */
export function ConflictNotice({ unsaved, onReload }: { unsaved?: string | null; onReload(): void }) {
  const { t } = useTranslation();
  return (
    <div className="notice notice--error" role="alert">
      <p>{t('concurrency.message')}</p>
      {unsaved ? (
        <>
          <p>{t('concurrency.unsaved')}</p>
          <pre className="conflict-copy">{unsaved}</pre>
        </>
      ) : null}
      <div className="notice__actions">
        <button type="button" className="button" onClick={onReload}>
          {t('concurrency.reload')}
        </button>
      </div>
    </div>
  );
}
