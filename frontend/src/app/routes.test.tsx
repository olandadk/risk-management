import { screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import type { RouteObject } from 'react-router';
import { describe, expect, it } from 'vitest';
import { ApiProblemError } from '../api/problem';
import { AppShell } from '../components/AppShell';
import { LoadingSkeleton } from '../components/LoadingSkeleton';
import { renderRoute } from '../test/render';
import { RouteError } from './RouteError';

function failingRoutes(error: unknown): RouteObject[] {
  return [
    {
      element: <AppShell />,
      children: [
        {
          errorElement: <RouteError />,
          children: [
            {
              path: '/fails',
              loader: () => {
                throw error;
              },
              element: <p>never</p>,
              hydrateFallbackElement: <LoadingSkeleton />,
            },
          ],
        },
      ],
    },
  ];
}

describe('routing og app-shell', () => {
  it('viser app-shell med produktnavn, sprogskifter og hovedindhold', async () => {
    renderRoute('/login');
    expect(await screen.findByRole('heading', { level: 1, name: 'Log ind' })).toBeInTheDocument();
    expect(screen.getByText('Risk Management')).toBeInTheDocument();
    expect(screen.getByRole('main')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Dansk' })).toHaveAttribute('aria-pressed', 'true');
    expect(screen.getByRole('link', { name: 'Spring til indhold' })).toHaveAttribute('href', '#main-content');
  });

  it('ukendt route giver neutral 404 inden i shellen', async () => {
    // Rapporter blev en rigtig route i Fase 10; en ukendt understi giver stadig neutral 404.
    renderRoute('/u/00000000-0000-0000-0000-000000000000/findes-ikke');
    expect(await screen.findByRole('heading', { name: 'Siden blev ikke fundet' })).toBeInTheDocument();
    expect(screen.getByRole('main')).not.toHaveTextContent('00000000');
  });

  it('sprogskift før login ændrer systemtekst og html lang', async () => {
    renderRoute('/login');
    await userEvent.click(await screen.findByRole('button', { name: 'English' }));
    expect(await screen.findByRole('heading', { name: 'Sign in' })).toBeInTheDocument();
    expect(document.documentElement.lang).toBe('en');
    expect(screen.getByRole('button', { name: 'English' })).toHaveAttribute('aria-pressed', 'true');
  });

  it.each([
    ['forbidden', 403, 'Ingen adgang'],
    ['notFound', 404, 'Siden blev ikke fundet'],
  ] as const)('API-fejl %s giver neutral tilstand', async (kind, status, heading) => {
    renderRoute('/fails', { routeObjects: failingRoutes(new ApiProblemError(kind, status, null, 't-1')) });
    expect(await screen.findByRole('heading', { name: heading })).toBeInTheDocument();
  });

  it('serverfejl viser lokaliseret besked, trace-ID og Prøv igen', async () => {
    renderRoute('/fails', { routeObjects: failingRoutes(new ApiProblemError('server', 503, null, 'trace-503')) });
    expect(await screen.findByText('Tjenesten er midlertidigt utilgængelig. Prøv igen senere.')).toBeInTheDocument();
    expect(screen.getByText('Reference: trace-503')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Prøv igen' })).toBeInTheDocument();
  });

  it('ukendt fejl lækker ikke teknisk tekst', async () => {
    renderRoute('/fails', { routeObjects: failingRoutes(new Error('SQLSTATE 42P01 relation risks does not exist')) });
    expect(await screen.findByRole('alert')).toHaveTextContent('Noget gik galt');
    expect(screen.queryByText(/SQLSTATE/)).not.toBeInTheDocument();
  });
});
