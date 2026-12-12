import { createContext, useContext } from 'react';

export interface Feedback {
  /** Kort bekræftelse efter bekræftet API-svar (05 §6.3, §6.6); annonceres i live-region. */
  notify(message: string): void;
}

export const FeedbackContext = createContext<Feedback>({ notify: () => undefined });

export function useFeedback(): Feedback {
  return useContext(FeedbackContext);
}
