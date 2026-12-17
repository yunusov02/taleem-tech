import { CalendarPlus } from 'lucide-react';
import { useState } from 'react';
import { $api, type Schema } from '@/api/client';
import { t } from '@/i18n';
import { MonthPicker, useMonth } from '@/pages/pay/month-picker';
import { Button } from '@/ui/button';
import { Load, Page, Sheet } from '@/ui/page';
import { Papers } from './documents';
import { KpiFacts } from './kpi';
import { LeaveDialog, LeaveForm, LeaveList } from './leaves';
import { ObservationList } from './observations';

/** For everybody who works here: how the month goes, days off, papers. */
export function MyWorkPage() {
  const [isAsking, setAsking] = useState(false);
  const [opened, setOpened] = useState<Schema['LeaveRead'] | null>(null);
  const params = { query: { month: useMonth() } };
  const query = $api.useQuery('get', '/my-work', { params });
  return (
    <Page
      title={t('menu.myWork')}
      actions={
        <Button variant="primary" icon={CalendarPlus} onClick={() => setAsking(true)}>
          {t('leave.ask')}
        </Button>
      }
    >
      <div className="columns">
        <div>
          <Sheet title={t('kpi.title')} actions={<MonthPicker />}>
            <Load query={query}>{({ kpi }) => <KpiFacts kpi={kpi} />}</Load>
          </Sheet>
          {!!query.data?.observations.length && (
            <Sheet title={t('observation.all')}>
              <ObservationList items={query.data.observations} isReading />
            </Sheet>
          )}
        </div>
        {query.data && (
          <div>
            <Sheet title={t('leave.all')}>
              <LeaveList items={query.data.leaves} onOpen={setOpened} />
            </Sheet>
            {query.data.documents.length > 0 && (
              <Sheet title={t('paper.mine')}>
                <Papers items={query.data.documents} />
              </Sheet>
            )}
          </div>
        )}
      </div>
      {isAsking && <LeaveForm isMine onClose={() => setAsking(false)} />}
      {opened && <LeaveDialog isMine leave={opened} onClose={() => setOpened(null)} />}
    </Page>
  );
}
