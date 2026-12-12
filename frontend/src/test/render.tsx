import type { QueryClient } from '@tanstack/react-query';
import { render } from '@testing-library/react';
import { RouterProvider, createMemoryRouter, type RouteObject } from 'react-router';
import { AppProviders } from '../app/providers';
import { createQueryClient } from '../app/queryClient';
import { routes } from '../app/routes';
import type { Services } from '../app/services';
import { FakeAuthService, makeServices } from './fakes';

interface RenderOptions {
  services?: Services;
  routeObjects?: RouteObject[];
  queryClient?: QueryClient;
}

export function renderRoute(path: string, options: RenderOptions = {}) {
  const services = options.services ?? makeServices(new FakeAuthService(false)).services;
  const queryClient = options.queryClient ?? createQueryClient();
  const router = createMemoryRouter(options.routeObjects ?? routes, { initialEntries: [path] });
  return {
    router,
    queryClient,
    ...render(
      <AppProviders services={services} queryClient={queryClient}>
        <RouterProvider router={router} />
      </AppProviders>,
    ),
  };
}
