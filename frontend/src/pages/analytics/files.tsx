import { Download, FileText } from 'lucide-react';
import type { Schema } from '@/api/client';
import { useBranch } from '@/api/lists';
import { useCan, type Needs } from '@/api/me';
import { fileLanguage, t } from '@/i18n';
import { startOfMonth, today } from '@/i18n/format';
import { MonthPicker, useMonth } from '@/pages/pay/month-picker';
import { PaperButton, paperUrl } from '@/ui/paper';
import { Sheet } from '@/ui/page';
import { PeriodFilter, usePeriod } from './period';

type Kind = Schema['ListKind'];

/** The same permissions as on the server: backend/apps/analytics/lists.py. */
const LISTS: { kind: Kind; needs: Needs; isOfPeriod?: boolean }[] = [
  { kind: 'students', needs: 'students.manage' },
  { kind: 'debtors', needs: 'payments.read' },
  { kind: 'payments', needs: 'payments.read', isOfPeriod: true },
  { kind: 'cash', needs: 'finance.read', isOfPeriod: true },
  { kind: 'attendance', needs: 'groups.read', isOfPeriod: true },
  { kind: 'leads', needs: 'leads.read', isOfPeriod: true },
  { kind: 'groups', needs: 'finance.read', isOfPeriod: true },
];

export function FilesTab() {
  const can = useCan();
  return (
    <>
      {can('finance.read') && <MonthOnPaper />}
      <Lists />
    </>
  );
}

function MonthOnPaper() {
  const month = useMonth();
  const branch_id = useBranch();
  const query = { month, ...(branch_id && { branch_id }) };
  return (
    <Sheet title={t('files.month')}>
      <p className="muted">{t('files.monthText')}</p>
      <div className="files__month">
        <MonthPicker />
        <PaperButton
          href={paperUrl('/reports/month', query)}
          label={t('files.open')}
          icon={FileText}
        />
      </div>
    </Sheet>
  );
}

function Lists() {
  const can = useCan();
  const branch_id = useBranch();
  const { day_from = startOfMonth(today()), day_to = today() } = usePeriod();

  function address(kind: Kind): string {
    const query = { kind, day_from, day_to, language: fileLanguage };
    return `/api/v1/reports/list?${new URLSearchParams({
      ...query,
      ...(branch_id && { branch_id }),
    })}`;
  }

  return (
    <Sheet
      title={t('files.lists')}
      actions={<PeriodFilter first={startOfMonth(today())} last={today()} />}
    >
      <ul className="files">
        {LISTS.filter(({ needs }) => can(needs)).map(({ kind, isOfPeriod }) => (
          <li key={kind}>
            <div>
              <strong>{t(`files.${kind}`)}</strong>
              <small>{t(`files.${kind}Text`)}</small>
              {!isOfPeriod && <small>{t('files.today')}</small>}
            </div>
            <a className="button button--plain" href={address(kind)} download>
              <Download aria-hidden />
              Excel
            </a>
          </li>
        ))}
      </ul>
    </Sheet>
  );
}
