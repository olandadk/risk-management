import { useEffect } from 'react';
import { useTranslation } from 'react-i18next';
import { useBlocker } from 'react-router';
import { Modal } from './Modal';

/**
 * `UnsavedChangesGuard` (05 §6.3, §11.2): advarer ved navigation væk fra ændrede, ikke-gemte data.
 * In-app-navigation blokeres med en tilgængelig dialog (05 §12 pkt. 2–3); luk/genindlæs af fanen
 * udløser browserens egen `beforeunload`-advarsel.
 *
 * `when` skal være falsk, mens en gemning er i gang eller lige er lykkedes, så en navigation i
 * `onSuccess` ikke blokeres (fx `dirty && !mutation.isPending && !mutation.isSuccess`).
 */
export function UnsavedChangesGuard({ when }: { when: boolean }) {
  const { t } = useTranslation();
  const blocker = useBlocker(
    ({ currentLocation, nextLocation }) =>
      when &&
      (currentLocation.pathname !== nextLocation.pathname || currentLocation.search !== nextLocation.search),
  );

  useEffect(() => {
    if (!when) return undefined;
    function onBeforeUnload(event: BeforeUnloadEvent) {
      event.preventDefault();
      // Ældre browsere kræver returnValue for at vise advarslen.
      event.returnValue = '';
    }
    window.addEventListener('beforeunload', onBeforeUnload);
    return () => window.removeEventListener('beforeunload', onBeforeUnload);
  }, [when]);

  // Ændringerne er gemt eller kasseret, mens dialogen var åben: fortsæt ikke automatisk.
  useEffect(() => {
    if (blocker.state === 'blocked' && !when) blocker.reset();
  }, [blocker, when]);

  if (blocker.state !== 'blocked') return null;
  return (
    <Modal title={t('unsaved.title')} description={t('unsaved.body')} onClose={() => blocker.reset()}>
      <div className="form-actions">
        <button type="button" className="button button--primary" onClick={() => blocker.reset()}>
          {t('unsaved.stay')}
        </button>
        <button type="button" className="button button--danger" onClick={() => blocker.proceed()}>
          {t('unsaved.leave')}
        </button>
      </div>
    </Modal>
  );
}
