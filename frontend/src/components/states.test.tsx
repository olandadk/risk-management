import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { describe, expect, it, vi } from 'vitest';
import { EmptyState } from './EmptyState';
import { ErrorState } from './ErrorState';
import { ForbiddenState } from './ForbiddenState';
import { LoadingSkeleton } from './LoadingSkeleton';
import { NotFoundState } from './NotFoundState';
import { PageHeader } from './PageHeader';

describe('fælles tilstande', () => {
  it('LoadingSkeleton annoncerer indlæsning', () => {
    render(<LoadingSkeleton />);
    expect(screen.getByRole('status')).toHaveAttribute('aria-busy', 'true');
    expect(screen.getByText('Indlæser …')).toBeInTheDocument();
  });

  it('ErrorState viser reference og kalder Prøv igen', async () => {
    const onRetry = vi.fn();
    render(<ErrorState traceId="abc-123" onRetry={onRetry} />);
    expect(screen.getByRole('alert')).toHaveTextContent('Noget gik galt');
    expect(screen.getByText('Reference: abc-123')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Prøv igen' }));
    expect(onRetry).toHaveBeenCalledOnce();
  });

  it('ErrorState skjuler reference, når API ikke leverer den', () => {
    render(<ErrorState />);
    expect(screen.queryByText(/Reference/)).not.toBeInTheDocument();
  });

  it('ForbiddenState og NotFoundState er neutrale og linker til forsiden', () => {
    render(<MemoryRouter><ForbiddenState /><NotFoundState /></MemoryRouter>);
    expect(screen.getByRole('heading', { name: 'Ingen adgang' })).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Siden blev ikke fundet' })).toBeInTheDocument();
    for (const link of screen.getAllByRole('link')) expect(link).toHaveAttribute('href', '/');
  });

  it('EmptyState og PageHeader viser H1, forklaring og handling', () => {
    render(
      <>
        <PageHeader title="Titel" help="Hjælp" />
        <EmptyState title="Tom" body="Forklaring" action={<button type="button">Opret</button>} />
      </>,
    );
    expect(screen.getByRole('heading', { level: 1, name: 'Titel' })).toBeInTheDocument();
    expect(screen.getByText('Forklaring')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Opret' })).toBeInTheDocument();
  });
});
