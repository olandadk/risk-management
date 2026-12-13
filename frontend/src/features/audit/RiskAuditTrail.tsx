import { useTranslation } from 'react-i18next';
import { EmptyState } from '../../components/EmptyState';
import { QueryState } from '../../components/QueryState';
import { useSession } from '../../contexts/session';
import { AuditTable } from './AuditLogPage';
import { useAuditEvents } from './api';

/**
 * UX-013 visning 3 »Auditspor« (F8-10): risikoens egne auditposter. Kun for
 * virksomhedsadministrator, fordi `listAuditEvents` er tenant-audit (04). Read-only.
 */
export function RiskAuditTrail({ riskId }: { riskId: string }) {
  const { t } = useTranslation();
  const { activeTenant } = useSession();
  const isAdmin = activeTenant?.tenantRole === 'TENANT_ADMIN';
  const events = useAuditEvents(
    activeTenant?.id ?? '',
    { objectType: 'risk', objectId: riskId, limit: 200 },
    { enabled: isAdmin },
  );
  if (!isAdmin) return null;
  return (
    <section className="panel" aria-labelledby="audit-trail-title">
      <div className="panel__header">
        <h2 id="audit-trail-title" className="panel__title">
          {t('audit.trailTitle')}
        </h2>
      </div>
      <p className="panel__help">{t('audit.trailHelp')}</p>
      {events.isPending || events.error ? (
        <QueryState query={events} lines={2} />
      ) : events.data.items.length === 0 ? (
        <EmptyState title={t('audit.empty')} body={t('audit.trailEmpty')} />
      ) : (
        <AuditTable events={events.data.items} showUnit={false} />
      )}
    </section>
  );
}
