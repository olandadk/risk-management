import type { RouteObject } from 'react-router';
import { AppShell } from '../components/AppShell';
import { NotFoundState } from '../components/NotFoundState';
import { AuthCallbackPage } from '../features/auth/AuthCallbackPage';
import { LoginPage } from '../features/auth/LoginPage';
import { RequireSession, RequireTenant } from '../features/auth/RequireSession';
import { SelectTenantPage } from '../features/tenants/SelectTenantPage';
import { RequireTenantAdmin } from '../features/auth/RequireTenantAdmin';
import { TenantCatalogPage, UnitCatalogPage } from '../features/catalogs/CatalogPage';
import { TenantMatrixPage, UnitMatrixPage } from '../features/matrix/MatrixPages';
import { TenantMembersPage } from '../features/members/TenantMembersPage';
import { CreateRiskPage } from '../features/risks/CreateRiskPage';
import { RiskDetailPage } from '../features/risks/RiskDetailPage';
import { RiskRegisterPage } from '../features/risks/RiskRegisterPage';
import { TrashPage } from '../features/risks/TrashPage';
import { UnitMembersPage } from '../features/members/UnitMembersPage';
import { SelectUnitPage } from '../features/units/SelectUnitPage';
import { StartRedirect } from '../features/units/StartRedirect';
import { UnitLayout } from '../features/units/UnitLayout';
import { UnitsAdminPage } from '../features/units/UnitsAdminPage';
import { RouteError } from './RouteError';
import { AuditLogPage } from '../features/audit/AuditLogPage';
import { DashboardPage } from '../features/dashboard/DashboardPage';
import { ImportWizardPage } from '../features/imports/ImportWizardPage';
import { ReportsPage } from '../features/reports/ReportsPage';
import { BrandingPage } from '../features/tenants/BrandingPage';
import { OnboardingPage } from '../features/onboarding/OnboardingPage';

/**
 * Routes fra 05 §4.4. Fejlgrænsen ligger inden i shellen, så navigation og sprogvalg bevares.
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
              {
                element: <RequireTenant />,
                children: [
                  { index: true, element: <StartRedirect /> },
                  { path: 'select-unit', element: <SelectUnitPage /> },
                  {
                    // UX-022 (05 §4.4 `/onboarding`, F5-11): kun virksomhedsadministrator.
                    element: <RequireTenantAdmin />,
                    children: [{ path: 'onboarding', element: <OnboardingPage /> }],
                  },
                  {
                    path: 'u/:unitId',
                    element: <UnitLayout />,
                    children: [
                      { path: 'dashboard', element: <DashboardPage /> },
                      { path: 'risks', element: <RiskRegisterPage /> },
                      { path: 'risks/new', element: <CreateRiskPage /> },
                      { path: 'risks/:riskUuid/:section?', element: <RiskDetailPage /> },
                      { path: 'trash', element: <TrashPage /> },
                      { path: 'imports/new', element: <ImportWizardPage /> },
                      { path: 'imports/:batchId', element: <ImportWizardPage /> },
                      { path: 'reports', element: <ReportsPage /> },
                      { path: 'settings/members', element: <UnitMembersPage /> },
                      { path: 'settings/objectives', element: <UnitCatalogPage kind="objectives" /> },
                      { path: 'settings/categories', element: <UnitCatalogPage kind="categories" /> },
                      { path: 'settings/matrix', element: <UnitMatrixPage /> },
                    ],
                  },
                  {
                    path: 'admin',
                    element: <RequireTenantAdmin />,
                    children: [
                      { path: 'units', element: <UnitsAdminPage /> },
                      { path: 'users', element: <TenantMembersPage /> },
                      { path: 'catalogs/:type', element: <TenantCatalogPage /> },
                      { path: 'matrix', element: <TenantMatrixPage /> },
                      { path: 'branding', element: <BrandingPage /> },
                      { path: 'audit', element: <AuditLogPage /> },
                    ],
                  },
                ],
              },
            ],
          },
          { path: '*', element: <NotFoundState /> },
        ],
      },
    ],
  },
];
