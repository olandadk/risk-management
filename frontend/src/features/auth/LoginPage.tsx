import { useTranslation } from 'react-i18next';
import { Navigate } from 'react-router';
import { useServices } from '../../app/services';
import { PageHeader } from '../../components/PageHeader';

/** UX-001: login med Microsoft Entra ID. Ingen lokale loginfelter eller selvregistrering. */
export function LoginPage() {
  const { t } = useTranslation();
  const { auth } = useServices();

  if (auth.isAuthenticated()) return <Navigate to="/" replace />;

  return (
    <>
      <PageHeader title={t('auth.login.title')} help={t('auth.login.help')} />
      <section className="state-panel">
        {auth.loginFailed ? (
          <p role="alert" className="form-error">
            {t('auth.login.failed')}
          </p>
        ) : null}
        {auth.isConfigured ? (
          <button type="button" className="button button--primary" onClick={() => void auth.login()}>
            {t('auth.login.button')}
          </button>
        ) : (
          <p role="alert">{t('auth.login.notConfigured')}</p>
        )}
      </section>
    </>
  );
}
