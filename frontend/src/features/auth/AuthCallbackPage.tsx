import { Navigate } from 'react-router';
import { useServices } from '../../app/services';
import { LoadingSkeleton } from '../../components/LoadingSkeleton';

/**
 * UX-001 callback. MSAL behandler redirectet før appen renderes (main.tsx); siden viser kun en
 * ikke-interaktiv loadingtilstand og sender videre til kontekstvalg eller tilbage til login.
 */
export function AuthCallbackPage() {
  const { auth } = useServices();
  return (
    <>
      <LoadingSkeleton />
      <Navigate to={auth.isAuthenticated() ? '/' : '/login'} replace />
    </>
  );
}
