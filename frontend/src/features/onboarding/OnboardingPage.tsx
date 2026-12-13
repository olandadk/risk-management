/**
 * UX-022 Opsætningsguide (05 §7.22; ONB-002–ONB-005; UX-A40; F5-11, F11-02–F11-05).
 *
 * Kun virksomhedsadministrator (ruten ligger under `RequireTenantAdmin`; API'et er autoritativt).
 * Hvert trin gemmer direkte mod sit domæne-endpoint og genbruger Fase 5's editorer; guiden
 * afsluttes eller springes over med `completeTenantOnboarding` og kan altid genåbnes fra menuen.
 *
 * TODO-CONTRACT: F11-01 – 04 eksponerer ikke onboardingstatus, så guiden kan ikke tilbydes
 * automatisk ved første login (ONB-002, 05 §8.1 pkt. 8). Den nås via menupunktet.
 */
import { useEffect, useRef, useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { useNavigate, useSearchParams } from 'react-router';
import { useIdempotencyKey } from '../../api/forms';
import type { components } from '../../api/generated/schema';
import { useFeedback } from '../../components/feedback';
import { Field } from '../../components/Field';
import { describedBy, hasQueryState, isPreconditionFailed, mutationMessage } from '../../components/formHelpers';
import { ConflictNotice } from '../../components/MutationError';
import { PageHeader } from '../../components/PageHeader';
import { QueryState } from '../../components/QueryState';
import { UnsavedChangesGuard } from '../../components/UnsavedChangesGuard';
import { useSession } from '../../contexts/session';
import { useCatalog, type CatalogKind } from '../catalogs/api';
import { TenantCatalogSection } from '../catalogs/CatalogPage';
import { toCreate, usePublishTenantMatrix, useTenantMatrix } from '../matrix/api';
import { MatrixEditor, type MatrixSection } from '../matrix/MatrixEditor';
import { MatrixGrid } from '../matrix/MatrixGrid';
import { useTenantConfig } from '../tenants/useTenantConfig';
import { ONBOARDING_STEPS, stepIndex, useCompleteOnboarding, useUpdateTenantName, type OnboardingStep } from './api';

type Tenant = components['schemas']['Tenant'];

export function OnboardingPage() {
  const { t } = useTranslation();
  const { activeTenant } = useSession();
  const tenantId = activeTenant?.id ?? '';
  const navigate = useNavigate();
  const { notify } = useFeedback();
  const [params, setParams] = useSearchParams();
  const index = stepIndex(params.get('step'));
  const step = ONBOARDING_STEPS[index] ?? 'tenant';
  const complete = useCompleteOnboarding(tenantId);
  const idempotency = useIdempotencyKey();
  const headingRef = useRef<HTMLHeadingElement>(null);
  const firstRender = useRef(true);

  // Flyt fokus til trinoverskriften ved trinskift (05 §12 pkt. 2), ikke ved første visning.
  useEffect(() => {
    if (firstRender.current) {
      firstRender.current = false;
      return;
    }
    headingRef.current?.focus();
  }, [index]);

  function goTo(next: number) {
    setParams({ step: String(next + 1) });
  }

  function finish(skipped: boolean) {
    complete.mutate(
      { skipped, idempotencyKey: idempotency.key },
      {
        onSuccess: () => {
          idempotency.renew();
          notify(t(skipped ? 'onboarding.skipped' : 'onboarding.completed'));
          void navigate('/');
        },
      },
    );
  }

  const total = ONBOARDING_STEPS.length;
  return (
    <section className="page onboarding-page">
      <PageHeader
        title={t('onboarding.title')}
        help={t('onboarding.help')}
        breadcrumb={[activeTenant?.name]}
        actions={
          <button type="button" className="button" disabled={complete.isPending} onClick={() => finish(true)}>
            {t('onboarding.skip')}
          </button>
        }
      />
      {complete.error ? (
        <div className="notice notice--error" role="alert">
          <p>{mutationMessage(complete.error, t)}</p>
        </div>
      ) : null}
      <nav aria-label={t('onboarding.progressLabel')}>
        <p className="onboarding-progress" aria-hidden="true">
          {t('onboarding.progress', { current: index + 1, total })}
        </p>
        <ol className="import-stepper onboarding-stepper">
          {ONBOARDING_STEPS.map((name, i) => (
            <li
              key={name}
              className={`import-stepper__step${i === index ? ' is-current' : ''}${i < index ? ' is-done' : ''}`}
            >
              <button
                type="button"
                className="onboarding-stepper__button"
                aria-current={i === index ? 'step' : undefined}
                onClick={() => goTo(i)}
              >
                <span className="import-stepper__number" aria-hidden="true">
                  {i + 1}
                </span>
                <span className="import-stepper__label">{t(`onboarding.steps.${name}.title`)}</span>
              </button>
            </li>
          ))}
        </ol>
      </nav>
      <section className="panel onboarding-step" aria-labelledby="onboarding-step-title">
        <div className="panel__header">
          <h2 id="onboarding-step-title" className="panel__title" ref={headingRef} tabIndex={-1}>
            {t('onboarding.stepTitle', {
              current: index + 1,
              total,
              title: t(`onboarding.steps.${step}.title`),
            })}
          </h2>
        </div>
        <p className="panel__help">{t(`onboarding.steps.${step}.help`)}</p>
        <StepContent key={step} step={step} tenantId={tenantId} />
        <div className="form-actions onboarding-nav">
          {index > 0 ? (
            <button type="button" className="button" onClick={() => goTo(index - 1)}>
              {t('onboarding.previous')}
            </button>
          ) : null}
          {index < total - 1 ? (
            <button type="button" className="button button--primary" onClick={() => goTo(index + 1)}>
              {t('onboarding.next')}
            </button>
          ) : (
            <button
              type="button"
              className="button button--primary"
              disabled={complete.isPending}
              onClick={() => finish(false)}
            >
              {complete.isPending ? t('onboarding.finishing') : t('onboarding.finish')}
            </button>
          )}
        </div>
      </section>
    </section>
  );
}

function StepContent({ step, tenantId }: { step: OnboardingStep; tenantId: string }) {
  switch (step) {
    case 'tenant':
      return <TenantStep tenantId={tenantId} />;
    case 'probabilityLevels':
    case 'impactLevels':
    case 'colors':
      return <MatrixStep tenantId={tenantId} section={step} />;
    case 'categories':
    case 'objectives':
      return <TenantCatalogSection kind={step} />;
    case 'summary':
      return <SummaryStep tenantId={tenantId} />;
  }
}

// --------------------------------------------------------------------------- trin 1

function TenantStep({ tenantId }: { tenantId: string }) {
  const tenant = useTenantConfig(tenantId);
  if (!tenant.data) return <QueryState query={tenant} lines={2} />;
  return <TenantForm key={tenant.data.version} tenant={tenant.data} onReload={() => void tenant.refetch()} />;
}

function TenantForm({ tenant, onReload }: { tenant: Tenant; onReload(): void }) {
  const { t } = useTranslation();
  const { notify } = useFeedback();
  const update = useUpdateTenantName(tenant.id);
  const [name, setName] = useState(tenant.name);
  const [submitted, setSubmitted] = useState(false);
  const trimmed = name.trim();
  const error = !trimmed ? 'form.validation.required' : trimmed.length > 200 ? 'form.validation.tooLong' : null;
  const shown = submitted ? error : null;
  const dirty = trimmed !== tenant.name;
  const conflict = update.error && isPreconditionFailed(update.error);

  function submit(event: FormEvent) {
    event.preventDefault();
    setSubmitted(true);
    if (error || !dirty) return;
    update.mutate({ tenant, name: trimmed }, { onSuccess: () => notify(t('common.saved')) });
  }

  return (
    <form className="onboarding-form" onSubmit={submit} noValidate>
      <UnsavedChangesGuard when={dirty && !update.isPending && !update.isSuccess} />
      <Field id="onboarding-tenant-name" label={t('onboarding.tenantName')} required error={shown ? t(shown) : undefined}>
        <input
          id="onboarding-tenant-name"
          className="input"
          value={name}
          maxLength={200}
          autoComplete="organization"
          onChange={(event) => setName(event.target.value)}
          {...describedBy('onboarding-tenant-name', { error: shown ?? undefined })}
        />
      </Field>
      {conflict ? <ConflictNotice unsaved={name} onReload={onReload} /> : null}
      {update.error && !conflict ? (
        <p className="form-error" role="alert">
          {mutationMessage(update.error, t)}
        </p>
      ) : null}
      <div className="form-actions">
        <button type="submit" className="button button--primary" disabled={!dirty || update.isPending}>
          {t('common.save')}
        </button>
      </div>
    </form>
  );
}

// --------------------------------------------------------------------------- trin 2–4

function MatrixStep({ tenantId, section }: { tenantId: string; section: MatrixSection }) {
  const { t } = useTranslation();
  const { notify } = useFeedback();
  const matrix = useTenantMatrix(tenantId);
  const publish = usePublishTenantMatrix(tenantId);
  const idempotency = useIdempotencyKey();
  // Ny nøgle → editoren genstartes fra den aktuelle version (»Annullér« kasserer ændringerne).
  const [resets, setResets] = useState(0);

  if (hasQueryState(matrix) || !matrix.data) return <QueryState query={matrix} />;
  return (
    <MatrixEditor
      key={`${matrix.data.id}-${resets}`}
      source={matrix.data}
      sections={[section]}
      headingLevel={3}
      pending={publish.isPending}
      error={publish.error}
      onCancel={() => {
        publish.reset();
        setResets((n) => n + 1);
      }}
      onPublish={(draft) =>
        publish.mutate(
          { body: toCreate(draft), idempotencyKey: idempotency.key },
          {
            onSuccess: () => {
              idempotency.renew();
              notify(t('matrix.publish.done'));
            },
          },
        )
      }
    />
  );
}

// --------------------------------------------------------------------------- trin 7

function SummaryStep({ tenantId }: { tenantId: string }) {
  const { t } = useTranslation();
  const tenant = useTenantConfig(tenantId);
  const matrix = useTenantMatrix(tenantId);
  const categories = useCatalog(tenantId, 'categories', { type: 'tenant' });
  const objectives = useCatalog(tenantId, 'objectives', { type: 'tenant' });
  const queries = [tenant, matrix, categories, objectives];
  const failed = queries.find((q) => q.error);
  if (failed) return <QueryState query={failed} />;
  if (!tenant.data || !matrix.data || !categories.data || !objectives.data) return <QueryState query={tenant} lines={4} />;

  const active = (kind: CatalogKind) =>
    (kind === 'categories' ? categories.data : objectives.data).filter((item) => item.isActive).length;
  return (
    <div className="onboarding-summary">
      <dl className="summary-list">
        <div>
          <dt>{t('onboarding.tenantName')}</dt>
          <dd>{tenant.data.name}</dd>
        </div>
        <div>
          <dt>{t('onboarding.summary.matrix')}</dt>
          <dd>{t('matrix.version', { number: matrix.data.versionNumber })}</dd>
        </div>
        <div>
          <dt>{t('onboarding.summary.categories')}</dt>
          <dd>{t('onboarding.summary.activeCount', { count: active('categories') })}</dd>
        </div>
        <div>
          <dt>{t('onboarding.summary.objectives')}</dt>
          <dd>{t('onboarding.summary.activeCount', { count: active('objectives') })}</dd>
        </div>
      </dl>
      <MatrixGrid matrix={matrix.data} caption={t('onboarding.summary.matrixCaption')} />
      <p className="panel__help">{t('onboarding.summary.reopen')}</p>
    </div>
  );
}
