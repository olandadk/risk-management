/**
 * Autentifikationsabstraktion (IAM-001, IAM-015). Implementeres med MSAL i drift og med en
 * fake i tests. Ingen lokal password-login eller selvregistrering (05 §7.1).
 */
export interface AuthService {
  /** Er en Entra app-registrering konfigureret for denne deployment? */
  readonly isConfigured: boolean;
  /** Fejlede det seneste Entra-redirect (afvist login)? */
  readonly loginFailed: boolean;
  isAuthenticated(): boolean;
  /** Starter Entra Authorization Code Flow med PKCE (redirect). */
  login(): Promise<void>;
  /** Access token til API'et, eller null hvis brugeren skal logge ind igen. */
  getAccessToken(): Promise<string | null>;
  logout(): Promise<void>;
}
