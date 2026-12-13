/**
 * MSAL-baseret Entra-login: Authorization Code Flow med PKCE (03 »Binding decisions«).
 * Tokens caches i `sessionStorage` (ikke persistent `localStorage`, 05 §15) og sendes kun som
 * Bearer-header. Konfiguration pr. deployment via `VITE_ENTRA_*` (central SaaS-app eller
 * kundens egen app-registrering, IAM-015).
 */
import {
  type AccountInfo,
  InteractionRequiredAuthError,
  PublicClientApplication,
} from '@azure/msal-browser';
import type { AuthService } from './authService';

export const CALLBACK_PATH = '/auth/callback';

interface EntraConfig {
  clientId: string | undefined;
  authority: string;
  apiScope: string;
}

/**
 * Runtime-konfiguration (Fase 12, 01 §23.3): `/config.js` genereres af nginx fra miljøvariabler,
 * så samme image digest kan promoveres mellem miljøer og bruges til SaaS og dedikeret
 * installation (IAM-015). Tomme runtime-værdier falder tilbage til `VITE_ENTRA_*` (lokal udvikling).
 */
export interface RuntimeConfig {
  entraClientId?: string;
  entraAuthority?: string;
  entraApiScope?: string;
}

export function entraConfigFromEnv(env: ImportMetaEnv, runtime: RuntimeConfig = {}): EntraConfig {
  return {
    clientId: runtime.entraClientId || env.VITE_ENTRA_CLIENT_ID || undefined,
    authority:
      runtime.entraAuthority || env.VITE_ENTRA_AUTHORITY || 'https://login.microsoftonline.com/organizations',
    apiScope: runtime.entraApiScope || env.VITE_ENTRA_API_SCOPE || 'api://risk-management/access_as_user',
  };
}

export class MsalAuthService implements AuthService {
  readonly isConfigured: boolean;
  loginFailed = false;
  private readonly pca: PublicClientApplication | null;
  private readonly scopes: string[];

  constructor(config: EntraConfig, origin: string) {
    this.isConfigured = Boolean(config.clientId);
    this.scopes = [config.apiScope];
    this.pca = config.clientId
      ? new PublicClientApplication({
          auth: {
            clientId: config.clientId,
            authority: config.authority,
            redirectUri: `${origin}${CALLBACK_PATH}`,
            postLogoutRedirectUri: `${origin}/login`,
          },
          cache: { cacheLocation: 'sessionStorage' },
        })
      : null;
  }

  /** Initialiserer MSAL og behandler et eventuelt Entra-redirect (callback). */
  async initialize(): Promise<void> {
    if (!this.pca) return;
    await this.pca.initialize();
    try {
      const result = await this.pca.handleRedirectPromise();
      if (result?.account) this.pca.setActiveAccount(result.account);
    } catch {
      // Neutral fejltilstand (05 §7.1); fejldetaljer vises ikke.
      this.loginFailed = true;
    }
    if (!this.pca.getActiveAccount()) {
      const [first] = this.pca.getAllAccounts();
      if (first) this.pca.setActiveAccount(first);
    }
  }

  private account(): AccountInfo | null {
    return this.pca?.getActiveAccount() ?? null;
  }

  isAuthenticated(): boolean {
    return this.account() !== null;
  }

  async login(): Promise<void> {
    if (!this.pca) return;
    await this.pca.loginRedirect({ scopes: this.scopes });
  }

  async getAccessToken(): Promise<string | null> {
    const account = this.account();
    if (!this.pca || !account) return null;
    try {
      const result = await this.pca.acquireTokenSilent({ scopes: this.scopes, account });
      return result.accessToken;
    } catch (error) {
      if (error instanceof InteractionRequiredAuthError) {
        await this.pca.acquireTokenRedirect({ scopes: this.scopes, account });
      }
      return null;
    }
  }

  async logout(): Promise<void> {
    if (!this.pca) return;
    await this.pca.logoutRedirect({ account: this.account() ?? undefined });
  }
}
