import { useCallback, useEffect, useMemo, useState, type ReactNode } from 'react';
import { FeedbackContext } from './feedback';

const TOAST_MS = 5000;

/** Global feedbackregion (05 §4.1, §6.6): synlig toast + ARIA live-region. */
export function FeedbackProvider({ children }: { children: ReactNode }) {
  const [message, setMessage] = useState<string | null>(null);
  const notify = useCallback((text: string) => setMessage(text), []);
  const value = useMemo(() => ({ notify }), [notify]);

  useEffect(() => {
    if (!message) return undefined;
    const timer = window.setTimeout(() => setMessage(null), TOAST_MS);
    return () => window.clearTimeout(timer);
  }, [message]);

  return (
    <FeedbackContext.Provider value={value}>
      {children}
      <div id="feedback-region" className="toast-region" role="status" aria-live="polite">
        {message ? <div className="toast">{message}</div> : null}
      </div>
    </FeedbackContext.Provider>
  );
}
