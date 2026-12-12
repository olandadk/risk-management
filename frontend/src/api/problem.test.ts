import { describe, expect, it } from 'vitest';
import { createApiClient } from './client';
import { ApiProblemError, classifyStatus, isProblem, toApiProblemError } from './problem';

const problemBody = {
  type: 'about:blank',
  title: 'Precondition Failed',
  status: 412,
  code: 'PRECONDITION_FAILED',
  traceId: 'trace-123',
};

function problemResponse(status: number, body: unknown = { ...problemBody, status }) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/problem+json', 'X-Correlation-ID': 'header-trace' },
  });
}

describe('classifyStatus', () => {
  it.each([
    [400, 'badRequest'],
    [401, 'unauthorized'],
    [403, 'forbidden'],
    [404, 'notFound'],
    [409, 'conflict'],
    [412, 'preconditionFailed'],
    [413, 'payloadTooLarge'],
    [415, 'unsupportedMediaType'],
    [422, 'validation'],
    [429, 'rateLimited'],
    [500, 'server'],
    [503, 'server'],
  ] as const)('%i → %s', (status, kind) => {
    expect(classifyStatus(status)).toBe(kind);
  });
});

describe('toApiProblemError', () => {
  it('bruger Problem.traceId', async () => {
    const error = await toApiProblemError(problemResponse(412));
    expect(error.kind).toBe('preconditionFailed');
    expect(error.traceId).toBe('trace-123');
    expect(error.problem?.code).toBe('PRECONDITION_FAILED');
  });

  it('falder tilbage til X-Correlation-ID ved ikke-problem body', async () => {
    const error = await toApiProblemError(new Response('<html>bad gateway</html>', {
      status: 502,
      headers: { 'X-Correlation-ID': 'header-trace' },
    }));
    expect(error.kind).toBe('server');
    expect(error.problem).toBeNull();
    expect(error.traceId).toBe('header-trace');
  });

  it('genkender kun gyldige problem-objekter', () => {
    expect(isProblem(problemBody)).toBe(true);
    expect(isProblem({ title: 'x', status: 500 })).toBe(false);
    expect(isProblem(null)).toBe(false);
  });
});

describe('createApiClient', () => {
  it('returnerer typed data for getLiveness', async () => {
    const fetchImpl = async (request: Request) => {
      expect(new URL(request.url).pathname).toBe('/api/v1/health/live');
      return new Response(JSON.stringify({ status: 'ok' }), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      });
    };
    const client = createApiClient({ baseUrl: 'http://test/api/v1', fetch: fetchImpl as typeof fetch });
    const { data } = await client.GET('/health/live');
    expect(data?.status).toBe('ok');
  });

  it('kaster ApiProblemError ved problem response', async () => {
    const client = createApiClient({
      baseUrl: 'http://test/api/v1',
      fetch: (async () => problemResponse(503)) as typeof fetch,
    });
    await expect(client.GET('/health/ready')).rejects.toMatchObject({ kind: 'server', status: 503 });
  });

  it('kaster netværksfejl som kind=network', async () => {
    const client = createApiClient({
      baseUrl: 'http://test/api/v1',
      fetch: (async () => {
        throw new TypeError('Failed to fetch');
      }) as typeof fetch,
    });
    const error = await client.GET('/health/live').catch((e: unknown) => e);
    expect(error).toBeInstanceOf(ApiProblemError);
    expect((error as ApiProblemError).kind).toBe('network');
  });
});
