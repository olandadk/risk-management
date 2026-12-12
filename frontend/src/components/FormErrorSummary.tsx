import { useEffect, useRef } from 'react';
import { useTranslation } from 'react-i18next';

interface FormErrorSummaryProps {
  /** Feltnavn → fejltekst; felter skal have `id` = `${idPrefix}-${navn}`. */
  errors: Record<string, string | undefined>;
  labels: Record<string, string>;
  idPrefix: string;
  /** Øges ved hvert mislykket submit, så fokus flyttes til resuméet (05 §6.3, §12 pkt. 2). */
  submitCount: number;
  message?: string | null;
}

/** Fejlresumé øverst efter mislykket submit med links til felterne (05 §6.3). */
export function FormErrorSummary({ errors, labels, idPrefix, submitCount, message }: FormErrorSummaryProps) {
  const { t } = useTranslation();
  const ref = useRef<HTMLDivElement>(null);
  const entries = Object.entries(errors).filter((entry): entry is [string, string] => Boolean(entry[1]));
  const visible = entries.length > 0 || Boolean(message);

  useEffect(() => {
    if (submitCount > 0 && visible) ref.current?.focus();
  }, [submitCount, visible]);

  if (!visible) return null;
  return (
    <div ref={ref} className="notice notice--error" role="alert" tabIndex={-1}>
      <p>{message ?? t('form.errorSummary')}</p>
      {entries.length > 0 ? (
        <ul>
          {entries.map(([field, text]) => (
            <li key={field}>
              <a href={`#${idPrefix}-${field}`}>
                {labels[field] ?? field}: {text}
              </a>
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}
