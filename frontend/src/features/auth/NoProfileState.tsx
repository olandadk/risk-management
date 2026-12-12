import { useTranslation } from 'react-i18next';
import { useSession } from '../../contexts/session';

/** UX-001 pkt. 4: gyldigt login, men ingen aktiv profil (403 NO_ACTIVE_PROFILE, F3-03). */
export function NoProfileState() {
  const { t } = useTranslation();
  const { logout } = useSession();
  return (
    <section className="state-panel" role="alert" aria-labelledby="no-profile-title">
      <h2 id="no-profile-title">{t('auth.noProfile.title')}</h2>
      <p>{t('auth.noProfile.body')}</p>
      <button type="button" className="button" onClick={() => void logout()}>
        {t('shell.user.logout')}
      </button>
    </section>
  );
}
