/**
 * Fase 12 (01 §23.3, IAM-015): Entra-konfiguration ved runtime fra `/config.js`, så samme image
 * digest kan promoveres mellem miljøer. Tomme runtimeværdier falder tilbage til VITE_ENTRA_*.
 */
import { describe, expect, it } from 'vitest';
import { entraConfigFromEnv } from './msalAuthService';

const env = {
  VITE_ENTRA_CLIENT_ID: 'build-client',
  VITE_ENTRA_AUTHORITY: 'https://login.microsoftonline.com/build',
  VITE_ENTRA_API_SCOPE: 'api://build/access_as_user',
} as unknown as ImportMetaEnv;

describe('entraConfigFromEnv', () => {
  it('runtimeværdier har forrang', () => {
    expect(
      entraConfigFromEnv(env, {
        entraClientId: 'runtime-client',
        entraAuthority: 'https://login.microsoftonline.com/customer',
        entraApiScope: 'api://customer/access_as_user',
      }),
    ).toEqual({
      clientId: 'runtime-client',
      authority: 'https://login.microsoftonline.com/customer',
      apiScope: 'api://customer/access_as_user',
    });
  });

  it('tomme runtimeværdier (ikke sat i containeren) falder tilbage til build-env', () => {
    expect(entraConfigFromEnv(env, { entraClientId: '', entraAuthority: '', entraApiScope: '' })).toEqual({
      clientId: 'build-client',
      authority: 'https://login.microsoftonline.com/build',
      apiScope: 'api://build/access_as_user',
    });
  });

  it('uden nogen konfiguration er login ikke konfigureret, og standarder bruges', () => {
    expect(entraConfigFromEnv({} as ImportMetaEnv, undefined)).toEqual({
      clientId: undefined,
      authority: 'https://login.microsoftonline.com/organizations',
      apiScope: 'api://risk-management/access_as_user',
    });
  });
});
