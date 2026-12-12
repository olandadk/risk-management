import { QueryClientProvider, type QueryClient } from '@tanstack/react-query';
import { useState, type ReactNode } from 'react';
import { SessionProvider } from '../contexts/SessionProvider';
import { createQueryClient } from './queryClient';
import { ServicesContext, type Services } from './services';

export function AppProviders({
  services,
  queryClient: provided,
  children,
}: {
  services: Services;
  queryClient?: QueryClient;
  children: ReactNode;
}) {
  const [queryClient] = useState(() => provided ?? createQueryClient());
  return (
    <ServicesContext.Provider value={services}>
      <QueryClientProvider client={queryClient}>
        <SessionProvider>{children}</SessionProvider>
      </QueryClientProvider>
    </ServicesContext.Provider>
  );
}
