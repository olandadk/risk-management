import type { ReactNode } from 'react';

interface EmptyStateProps {
  title: string;
  body: string;
  action?: ReactNode;
}

/** Tom tilstand (05 §6.2): forklarer hvorfor og viser relevant handling. */
export function EmptyState({ title, body, action }: EmptyStateProps) {
  return (
    <section className="state-panel" aria-labelledby="empty-state-title">
      <h2 id="empty-state-title">{title}</h2>
      <p>{body}</p>
      {action}
    </section>
  );
}
