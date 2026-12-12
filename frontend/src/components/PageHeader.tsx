import type { ReactNode } from 'react';

interface PageHeaderProps {
  title: string;
  help?: string;
  breadcrumb?: ReactNode;
  actions?: ReactNode;
}

/** Sideheader (05 §6.1): brødkrumme, entydig H1, hjælpetekst og handlinger. */
export function PageHeader({ title, help, breadcrumb, actions }: PageHeaderProps) {
  return (
    <header className="page-header">
      {breadcrumb ? <nav aria-label="breadcrumb">{breadcrumb}</nav> : null}
      <h1>{title}</h1>
      {help ? <p className="page-header__help">{help}</p> : null}
      {actions ? <div className="page-header__actions">{actions}</div> : null}
    </header>
  );
}
