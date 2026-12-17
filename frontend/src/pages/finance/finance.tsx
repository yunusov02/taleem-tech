import { useCan } from '@/api/me';
import { t } from '@/i18n';
import { Page, Segments, useFilters } from '@/ui/page';
import { CashBook } from './book';
import { GroupProfits } from './groups';
import { Profit } from './profit';
import { Templates } from './templates';

const TABS = ['profit', 'groups', 'book', 'templates'] as const;

/** The centre's own money: what it earns, what it spends and what is left. */
export function FinancePage() {
  const filters = useFilters();
  const can = useCan();
  const tabs = TABS.filter((tab) => tab !== 'groups' || can('payroll.read'));
  const shown = tabs.find((tab) => tab === filters.get('tab')) ?? 'profit';
  return (
    <Page title={t('menu.finance')}>
      <div className="filters">
        <Segments
          label={t('menu.finance')}
          value={shown}
          options={tabs.map((tab) => ({ value: tab, label: t(`finance.${tab}`) }))}
          onChange={(tab) =>
            filters.set({
              tab: tab === 'profit' ? null : tab,
              category: null,
              method: null,
              from: null,
              to: null,
            })
          }
        />
      </div>
      {shown === 'profit' && <Profit />}
      {shown === 'groups' && <GroupProfits />}
      {shown === 'book' && <CashBook />}
      {shown === 'templates' && <Templates />}
    </Page>
  );
}
