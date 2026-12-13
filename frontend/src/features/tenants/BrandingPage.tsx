/**
 * UX-023 Rapportbranding (05 §7.23; REP-006; F10-01, F10-16). Kun virksomhedsadministrator
 * (ruten ligger under `RequireTenantAdmin`). Felterne følger 04 `Branding`: logo som https-URL
 * (ingen upload) og primærfarve `#RRGGBB`. Gemmes med `updateTenant` og `If-Match`; 412 giver
 * konfliktbesked med genindlæsning (05 §6.5).
 */
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { ifMatch } from '../../api/client';
import { required } from '../../api/forms';
import type { components } from '../../api/generated/schema';
import { useServices } from '../../app/services';
import { useFeedback } from '../../components/feedback';
import { Field } from '../../components/Field';
import { describedBy, isPreconditionFailed, mutationMessage } from '../../components/formHelpers';
import { ConflictNotice } from '../../components/MutationError';
import { PageHeader } from '../../components/PageHeader';
import { QueryState } from '../../components/QueryState';
import { UnsavedChangesGuard } from '../../components/UnsavedChangesGuard';
import { queryKeys, useSession } from '../../contexts/session';
import { BrandingPreview } from '../reports/BrandingPreview';
import { validateBranding } from './branding';
import { useTenantConfig } from './useTenantConfig';

type Tenant = components['schemas']['Tenant'];
type Branding = components['schemas']['Branding'];

function useUpdateBranding(tenantId: string) {
  const { api } = useServices();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({ tenant, branding }: { tenant: Tenant; branding: Branding }): Promise<Tenant> =>
      required(
        (
          await api.PATCH('/tenants/{tenantId}', {
            params: {
              path: { tenantId },
              header: { 'X-Tenant-ID': tenantId, 'If-Match': ifMatch(tenant.version) },
            },
            body: { branding },
          })
        ).data,
      ),
    // Også ved 412, så »Genindlæs seneste version« henter nyeste data (05 §6.5).
    onSettled: () => queryClient.invalidateQueries({ queryKey: queryKeys.tenantConfig(tenantId) }),
  });
}

export function BrandingPage() {
  const { t } = useTranslation();
  const { activeTenant } = useSession();
  const tenantId = activeTenant?.id ?? '';
  const tenant = useTenantConfig(tenantId);
  return (
    <section className="page branding-page">
      <PageHeader title={t('branding.title')} help={t('branding.help')} breadcrumb={[activeTenant?.name]} />
      {tenant.data ? (
        <BrandingForm key={tenant.data.version} tenant={tenant.data} onReload={() => void tenant.refetch()} />
      ) : (
        <QueryState query={tenant} lines={4} />
      )}
    </section>
  );
}

function BrandingForm({ tenant, onReload }: { tenant: Tenant; onReload(): void }) {
  const { t } = useTranslation();
  const { notify } = useFeedback();
  const update = useUpdateBranding(tenant.id);
  const [logoUrl, setLogoUrl] = useState(tenant.branding.logoUrl ?? '');
  const [primaryColor, setPrimaryColor] = useState(tenant.branding.primaryColor ?? '');
  const [submitted, setSubmitted] = useState(false);
  const errors = validateBranding(logoUrl, primaryColor);
  const shown = submitted ? errors : {};
  const dirty =
    logoUrl.trim() !== (tenant.branding.logoUrl ?? '') ||
    primaryColor.trim().toUpperCase() !== (tenant.branding.primaryColor ?? '').toUpperCase();

  function submit(event: FormEvent) {
    event.preventDefault();
    setSubmitted(true);
    if (Object.keys(errors).length) return;
    update.mutate(
      {
        tenant,
        branding: { logoUrl: logoUrl.trim() || null, primaryColor: primaryColor.trim().toUpperCase() || null },
      },
      { onSuccess: () => notify(t('common.saved')) },
    );
  }

  return (
    <div className="branding-layout">
      <form className="card branding-form" onSubmit={submit} noValidate>
        <UnsavedChangesGuard when={dirty && !update.isPending} />
        <h2>{t('branding.form')}</h2>
        <Field
          id="branding-logo"
          label={t('branding.logoUrl')}
          help={t('branding.logoHelp')}
          error={shown.logoUrl ? t(shown.logoUrl) : undefined}
        >
          <input
            id="branding-logo"
            type="url"
            inputMode="url"
            value={logoUrl}
            onChange={(event) => setLogoUrl(event.target.value)}
            {...describedBy('branding-logo', { help: true, error: shown.logoUrl })}
          />
        </Field>
        <Field
          id="branding-color"
          label={t('branding.primaryColor')}
          help={t('branding.colorHelp')}
          error={shown.primaryColor ? t(shown.primaryColor) : undefined}
        >
          <div className="branding-color">
            <input
              id="branding-color"
              type="text"
              value={primaryColor}
              maxLength={7}
              spellCheck={false}
              onChange={(event) => setPrimaryColor(event.target.value)}
              {...describedBy('branding-color', { help: true, error: shown.primaryColor })}
            />
          </div>
        </Field>
        {update.error && isPreconditionFailed(update.error) ? <ConflictNotice onReload={onReload} /> : null}
        {update.error && !isPreconditionFailed(update.error) ? (
          <p className="form-error" role="alert">
            {mutationMessage(update.error, t)}
          </p>
        ) : null}
        <div className="form-actions">
          <button type="submit" className="button button--primary" disabled={update.isPending}>
            {update.isPending ? t('branding.saving') : t('common.save')}
          </button>
        </div>
      </form>
      <section className="card" aria-labelledby="branding-preview">
        <h2 id="branding-preview">{t('branding.preview')}</h2>
        <BrandingPreview tenantName={tenant.name} primaryColor={primaryColor.trim()} />
        <p className="report-hint">{t('report.branding.noLogo')}</p>
      </section>
    </div>
  );
}
