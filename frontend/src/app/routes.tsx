import type { RouteObject } from 'react-router';
import { AppShell } from '../components/AppShell';
import { NotFoundState } from '../components/NotFoundState';
import { AuthCallbackPage } from '../features/auth/AuthCallbackPage';
import { LoginPage } from '../features/auth/LoginPage';
import { RequireSession, RequireTenant } from '../features/auth/RequireSession';
import { SelectTenantPage } from '../features/tenants/SelectTenantPage';
import { TenantHomePage } from '../features/tenants/TenantHomePage';
import { RouteError } from './RouteError';

/**
 * Routes fra 05 §4.4. Fejlgrænsen ligger inden i shellen, så navigation og sprogvalg bevares.
 * Enhedsroutes (`/select-unit`, `/u/:unitId/…`) tilføjes i Fase 4+.
 */
export const routes: RouteObject[] = [
  {
    element: <AppShell />,
    children: [
      {
        errorElement: <RouteError />,
        children: [
          { path: 'login', element: <LoginPage /> },
          { path: 'auth/callback', element: <AuthCallbackPage /> },
          {
            element: <RequireSession />,
            children: [
              { path: 'select-tenant', element: <SelectTenantPage /> },
              { element: <RequireTenant />, children: [{ index: true, element: <TenantHomePage /> }] },
            ],
          },
          { path: '*', element: <NotFoundState /> },
        ],
      },
    ],
  },
];
