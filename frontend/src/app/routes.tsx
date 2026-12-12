import type { RouteObject } from 'react-router';
import { AppShell } from '../components/AppShell';
import { NotFoundState } from '../components/NotFoundState';
import { RouteError } from './RouteError';
import { StartPage } from './StartPage';

/**
 * Routing-skelet. Skærmroutes fra 05 §4.4 tilføjes i de faser, hvor skærmene bygges.
 * Fejlgrænsen ligger inden i shellen, så navigation og sprogvalg bevares ved fejl.
 */
export const routes: RouteObject[] = [
  {
    element: <AppShell />,
    children: [
      {
        errorElement: <RouteError />,
        children: [
          { index: true, element: <StartPage /> },
          { path: '*', element: <NotFoundState /> },
        ],
      },
    ],
  },
];
