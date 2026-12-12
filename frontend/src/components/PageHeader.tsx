import type { ReactNode } from 'react';
import { useTranslation } from 'react-i18next';

interface PageHeaderProps {
  title: string;
  help?: string;
  /** Brødkrumme med tenant og enhed (05 §6.1). */
  breadcrumb?: ReactNode[];
  actions?: ReactNode;
}

/** Sideheader (05 §6.1): brødkrumme, entydig H1, hjælpetekst og højst én primær handling. */
export function PageHeader({ title, help, breadcrumb, actions }: PageHeaderProps) {
  const { t } = useTranslation();
  return (
    <header className="page-header">
      <div className="page-header__text">
        {breadcrumb && breadcrumb.length > 0 ? (
          <nav aria-label={t('shell.breadcrumb')}>
            <ol className="breadcrumb">
              {breadcrumb.map((item, index) => (
                <li key={index}>{item}</li>
              ))}
            </ol>
          </nav>
        ) : null}
        <h1>{title}</h1>
        {help ? <p className="page-header__help">{help}</p> : null}
      </div>
      {actions ? <div className="page-header__actions">{actions}</div> : null}
    </header>
  );
}
