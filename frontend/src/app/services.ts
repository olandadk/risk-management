import { createContext, useContext } from 'react';
import type { ApiClient } from '../api/client';
import type { AuthService } from '../auth/authService';

/** Eksterne afhængigheder for UI'et; injiceres, så tests kan bruge fakes. */
export interface Services {
  api: ApiClient;
  auth: AuthService;
}

export const ServicesContext = createContext<Services | null>(null);

export function useServices(): Services {
  const services = useContext(ServicesContext);
  if (!services) throw new Error('ServicesContext mangler');
  return services;
}
