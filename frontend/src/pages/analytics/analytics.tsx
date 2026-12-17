import { useCan, type Needs } from '@/api/me';
import { t } from '@/i18n';
import { Page, Segments, useFilters } from '@/ui/page';
import { CompareTab } from './compare';
import { FilesTab } from './files';
import { ForecastTab } from './forecast';
import { MarketingTab } from './marketing';
import { RisksTab } from './risks';
import { StudentsTab } from './students';

const TABS = [
  { name: 'risks', needs: 'students.read', Content: RisksTab },
  { name: 'students', needs: 'finance.read', Content: StudentsTab },
  { name: 'marketing', needs: 'finance.read', Content: MarketingTab },
  { name: 'forecast', needs: 'finance.read', Content: ForecastTab },
  { name: 'compare', needs: 'finance.read', Content: CompareTab },
  {
    name: 'files',
    needs: ['finance.read', 'students.manage', 'payments.read'],
    Content: FilesTab,
  },
] as const satisfies { name: string; needs: Needs; Content: () => unknown }[];

/** What the numbers of the whole centre mean, and what to do about them. */
export function AnalyticsPage() {
  const filters = useFilters();
  const can = useCan();
  const tabs = TABS.filter(({ needs }) => can(needs as Needs));
  const shown = tabs.find(({ name }) => name === filters.get('tab')) ?? tabs[0];
  if (!shown) return null;
  return (
    <Page title={t('menu.analytics')}>
      <div className="filters">
        <Segments
          label={t('menu.analytics')}
          value={shown.name}
          options={tabs.map(({ name }) => ({ value: name, label: t(`analytics.${name}`) }))}
          onChange={(tab) =>
            filters.set({ tab: tab === tabs[0]?.name ? null : tab, from: null, to: null })
          }
        />
      </div>
      <shown.Content />
    </Page>
  );
}
