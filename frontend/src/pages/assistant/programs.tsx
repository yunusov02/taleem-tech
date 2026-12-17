import { Unplug } from 'lucide-react';
import { $api, api, type Schema } from '@/api/client';
import { useMe } from '@/api/me';
import { send } from '@/api/query';
import { t } from '@/i18n';
import { formatDate, formatMoment } from '@/i18n/format';
import { Button } from '@/ui/button';
import { LinkLine } from '@/ui/link-line';
import { ask, useAction } from '@/ui/overlays';
import { Load, Sheet } from '@/ui/page';
import { Table } from '@/ui/table';

type Connection = Schema['ConnectionRead'];

/** Claude, ChatGPT or Cursor that read Tizm in somebody's name. */
export function Programs({ address }: { address: string }) {
  const query = $api.useQuery('get', '/assistant/connections');
  const { membership_id: own } = useMe();
  const { run, isBusy } = useAction();

  async function disconnect({ id, name }: Connection) {
    const isSure = await ask({
      title: t('assistant.disconnectSure', { name }),
      text: t('assistant.disconnectText'),
      action: t('assistant.disconnect'),
      isDangerous: true,
    });
    if (!isSure) return;
    const params = { path: { connection_id: id } };
    await run(
      () => send(api.DELETE('/assistant/connections/{connection_id}', { params })),
      t('assistant.disconnected'),
    );
  }

  return (
    <>
      <Sheet title={t('assistant.connectTitle')}>
        <div className="connect-steps">
          <p>{t('assistant.connectText')}</p>
          <LinkLine label={t('assistant.address')} link={address} />
          <ol>
            <li>{t('assistant.step1')}</li>
            <li>{t('assistant.step2')}</li>
            <li>{t('assistant.step3')}</li>
          </ol>
        </div>
      </Sheet>
      <Sheet isFlush title={t('assistant.connected')}>
        <Load query={query}>
          {(rows) =>
            rows.length ? (
              <Table
                rows={rows}
                rowKey={(row) => row.id}
                columns={[
                  {
                    title: t('assistant.program'),
                    cell: (row) => (
                      <>
                        {row.name}
                        <small className="cell-note">{row.site}</small>
                      </>
                    ),
                  },
                  ...(rows.some(({ member }) => member.id !== own)
                    ? [
                        {
                          title: t('assistant.whose'),
                          cell: (row: Connection) => row.member.name,
                        },
                      ]
                    : []),
                  {
                    title: t('assistant.since'),
                    cell: (row) => formatDate(row.created_at),
                  },
                  {
                    title: t('assistant.lastUsed'),
                    cell: (row) =>
                      row.used_at ? formatMoment(row.used_at) : t('assistant.never'),
                  },
                  {
                    title: t('action.manage'),
                    cell: (row) => (
                      <Button
                        size="small"
                        icon={Unplug}
                        isBusy={isBusy}
                        onClick={() => void disconnect(row)}
                      >
                        {t('assistant.disconnect')}
                      </Button>
                    ),
                  },
                ]}
              />
            ) : (
              <p className="muted sheet__note">{t('assistant.noPrograms')}</p>
            )
          }
        </Load>
      </Sheet>
    </>
  );
}
