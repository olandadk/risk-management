/**
 * Tilbud om opsætningsguiden ved første login (ONB-002, 05 §7.22, §8.1 pkt. 8; F11-01).
 *
 * Vises kun for virksomhedsadministrator, når `getTenant` returnerer `onboardingCompletedAt: null`
 * (guiden er hverken afsluttet eller sprunget over). Meddelelsen er ikke-blokerende: brugeren kan
 * starte guiden eller springe den over (ONB-003); den kan altid genåbnes fra menuen (ONB-004).
 * Status kommer fra API'et; intet gemmes i browseren.
 */
import { useTranslation } from 'react-i18next';
import { Link, useLocation } from 'react-router';
import { useIdempotencyKey } from '../../api/forms';
import { useFeedback } from '../../components/feedback';
import { mutationMessage } from '../../components/formHelpers';
import { useSession } from '../../contexts/session';
import { useTenantConfig } from '../tenants/useTenantConfig';
import { useCompleteOnboarding } from './api';

export function OnboardingOffer() {
  const { activeTenant } = useSession();
  const isAdmin = activeTenant?.tenantRole === 'TENANT_ADMIN';
  if (!activeTenant || !isAdmin) return null;
  return <Offer tenantId={activeTenant.id} />;
}

function Offer({ tenantId }: { tenantId: string }) {
  const { t } = useTranslation();
  const { pathname } = useLocation();
  const { notify } = useFeedback();
  const tenant = useTenantConfig(tenantId);
  const skip = useCompleteOnboarding(tenantId);
  const idempotency = useIdempotencyKey();

  // `undefined` (feltet mangler) behandles ikke som »ikke afsluttet«; kun eksplicit null.
  if (tenant.data?.onboardingCompletedAt !== null || pathname === '/onboarding') return null;

  return (
    <section className="notice onboarding-offer" aria-labelledby="onboarding-offer-title">
      {/* Ikke en overskrift: tilbuddet står før sidens H1 og må ikke bryde overskriftsrækkefølgen. */}
      <p id="onboarding-offer-title" className="onboarding-offer__title">
        {t('onboarding.offer.title')}
      </p>
      <p>{t('onboarding.offer.body')}</p>
      {skip.error ? (
        <p className="form-error" role="alert">
          {mutationMessage(skip.error, t)}
        </p>
      ) : null}
      <div className="notice__actions">
        <Link className="button button--primary" to="/onboarding">
          {t('onboarding.offer.start')}
        </Link>
        <button
          type="button"
          className="button"
          disabled={skip.isPending}
          onClick={() =>
            skip.mutate(
              { skipped: true, idempotencyKey: idempotency.key },
              {
                onSuccess: () => {
                  idempotency.renew();
                  notify(t('onboarding.skipped'));
                },
              },
            )
          }
        >
          {t('onboarding.skip')}
        </button>
      </div>
    </section>
  );
}
