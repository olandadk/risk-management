import type { ReactNode } from 'react';

/**
 * Neutral status-/typebadge (05 §11.1). Bærer altid tekst – farve er aldrig eneste signal, og
 * badges bruger ikke risikofarver.
 */
export function Badge({ children, tone = 'neutral' }: { children: ReactNode; tone?: 'neutral' | 'strong' | 'muted' }) {
  return <span className={tone === 'neutral' ? 'badge' : `badge badge--${tone}`}>{children}</span>;
}
