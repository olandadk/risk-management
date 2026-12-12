/**
 * Mapping af den standardiserede problem response (04 components.schemas.Problem)
 * til UX-fejlkategorier (05 §13.3). Kategorierne er UI-tilstande, ikke domæneværdier.
 */
import type { components } from './generated/schema';

export type Problem = components['schemas']['Problem'];

export type ProblemKind =
  | 'badRequest'
  | 'unauthorized'
  | 'forbidden'
  | 'notFound'
  | 'conflict'
  | 'preconditionFailed'
  | 'payloadTooLarge'
  | 'unsupportedMediaType'
  | 'validation'
  | 'rateLimited'
  | 'server'
  | 'network';

const KIND_BY_STATUS: Record<number, ProblemKind> = {
  400: 'badRequest',
  401: 'unauthorized',
  403: 'forbidden',
  404: 'notFound',
  409: 'conflict',
  412: 'preconditionFailed',
  413: 'payloadTooLarge',
  415: 'unsupportedMediaType',
  422: 'validation',
  429: 'rateLimited',
};

export function classifyStatus(status: number): ProblemKind {
  return KIND_BY_STATUS[status] ?? (status >= 500 ? 'server' : 'badRequest');
}

export function isProblem(value: unknown): value is Problem {
  if (typeof value !== 'object' || value === null) return false;
  const v = value as Record<string, unknown>;
  return (
    typeof v.type === 'string' &&
    typeof v.title === 'string' &&
    typeof v.status === 'number' &&
    typeof v.code === 'string' &&
    typeof v.traceId === 'string'
  );
}

export class ApiProblemError extends Error {
  readonly kind: ProblemKind;
  readonly status: number | null;
  readonly problem: Problem | null;
  /** Problem.traceId, ellers X-Correlation-ID-headeren. Vises til brugeren (05 §6.2). */
  readonly traceId: string | null;

  constructor(kind: ProblemKind, status: number | null, problem: Problem | null, traceId: string | null) {
    super(problem?.title ?? kind);
    this.name = 'ApiProblemError';
    this.kind = kind;
    this.status = status;
    this.problem = problem;
    this.traceId = traceId;
  }
}

export async function toApiProblemError(response: Response): Promise<ApiProblemError> {
  let problem: Problem | null = null;
  try {
    const body: unknown = await response.clone().json();
    if (isProblem(body)) problem = body;
  } catch {
    // Ikke-JSON-body (fx proxyfejl): kategoriseres alene på statuskode.
  }
  const traceId = problem?.traceId ?? response.headers.get('X-Correlation-ID');
  return new ApiProblemError(classifyStatus(response.status), response.status, problem, traceId);
}

export function networkError(): ApiProblemError {
  return new ApiProblemError('network', null, null, null);
}
