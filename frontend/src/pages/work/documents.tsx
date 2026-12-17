import { keepPreviousData } from '@tanstack/react-query';
import { Plus } from 'lucide-react';
import { useState } from 'react';
import { $api, api, type Schema } from '@/api/client';
import { useColleagues } from '@/api/lists';
import { send } from '@/api/query';
import { t } from '@/i18n';
import { addDays, formatDate, today } from '@/i18n/format';
import { Button } from '@/ui/button';
import { Dialog } from '@/ui/dialog';
import { FormBody, orNull, SelectField, TextField, toOptions, useForm } from '@/ui/form';
import { ask, toast, useAction } from '@/ui/overlays';
import { Chip, Empty, Load, Pager, Segments, Sheet, useFilters } from '@/ui/page';
import { Table } from '@/ui/table';

type Paper = Schema['DocumentRead'];

const SOON = 30; // days

export function ExpiresOn({ day }: { day: string | null }) {
  if (!day) return t('paper.forever');
  if (day < today())
    return <Chip tone="bad">{t('paper.ended', { day: formatDate(day) })}</Chip>;
  if (day < addDays(today(), SOON))
    return <Chip tone="warn">{t('paper.until', { day: formatDate(day) })}</Chip>;
  return t('paper.until', { day: formatDate(day) });
}

export function DocumentsTab() {
  const filters = useFilters();
  const isSoon = filters.get('show') === 'soon';
  const [opened, setOpened] = useState<Paper | 'new' | null>(null);
  const params = {
    query: { ends_before: isSoon ? addDays(today(), SOON) : undefined, ...filters.paging },
  };
  const query = $api.useQuery(
    'get',
    '/staff-documents',
    { params },
    { placeholderData: keepPreviousData },
  );
  return (
    <>
      <div className="filters">
        <Segments
          label={t('paper.all')}
          value={isSoon ? 'soon' : 'all'}
          options={[
            { value: 'all', label: t('common.all') },
            { value: 'soon', label: t('paper.soon') },
          ]}
          onChange={(show) => filters.set({ show: show === 'soon' ? show : null })}
        />
        <Button icon={Plus} onClick={() => setOpened('new')}>
          {t('paper.new')}
        </Button>
      </div>
      <Sheet isFlush>
        <Load query={query}>
          {({ items, total }) =>
            items.length ? (
              <>
                <Table
                  rows={items}
                  rowKey={(row) => row.id}
                  onOpen={setOpened}
                  columns={[
                    { title: t('paper.name'), cell: (row) => row.name },
                    { title: t('staff.name'), cell: (row) => row.member.name },
                    { title: t('paper.number'), cell: (row) => row.number, isWideOnly: true },
                    {
                      title: t('paper.expires'),
                      cell: (row) => <ExpiresOn day={row.expires_on} />,
                    },
                  ]}
                />
                <Pager total={total} filters={filters} />
              </>
            ) : (
              <Empty text={t(isSoon ? 'paper.noneSoon' : 'paper.empty')} />
            )
          }
        </Load>
      </Sheet>
      {opened && (
        <DocumentDialog
          paper={opened === 'new' ? undefined : opened}
          onClose={() => setOpened(null)}
        />
      )}
    </>
  );
}

/** Papers of one person, on their card. */
export function StaffDocuments({ staffId }: { staffId: string }) {
  const [opened, setOpened] = useState<Paper | 'new' | null>(null);
  const params = { query: { staff_id: staffId, limit: 50 } };
  const query = $api.useQuery('get', '/staff-documents', { params });
  return (
    <Sheet
      title={t('paper.all')}
      actions={
        <Button size="small" icon={Plus} onClick={() => setOpened('new')}>
          {t('action.add')}
        </Button>
      }
    >
      <Load query={query}>{({ items }) => <Papers items={items} onOpen={setOpened} />}</Load>
      {opened && (
        <DocumentDialog
          staffId={staffId}
          paper={opened === 'new' ? undefined : opened}
          onClose={() => setOpened(null)}
        />
      )}
    </Sheet>
  );
}

export function Papers({ items, onOpen }: { items: Paper[]; onOpen?: (paper: Paper) => void }) {
  if (!items.length) return <p className="muted">{t('paper.empty')}</p>;
  return (
    <ul className="plain-list">
      {items.map((paper) => (
        <li key={paper.id}>
          {onOpen ? (
            <button type="button" className="link" onClick={() => onOpen(paper)}>
              {paper.name}
            </button>
          ) : (
            <strong>{paper.name}</strong>
          )}
          <small>
            <ExpiresOn day={paper.expires_on} />
          </small>
        </li>
      ))}
    </ul>
  );
}

function DocumentDialog({
  staffId,
  paper,
  onClose,
}: {
  staffId?: string;
  paper?: Paper;
  onClose: () => void;
}) {
  const colleagues = useColleagues();
  const { run } = useAction();
  const form = useForm(
    {
      staff_id: staffId ?? '',
      name: paper?.name ?? '',
      number: paper?.number ?? '',
      expires_on: paper?.expires_on ?? '',
      note: paper?.note ?? '',
    },
    async ({ staff_id, name, ...values }) => {
      const body = {
        name,
        number: orNull(values.number),
        expires_on: orNull(values.expires_on),
        note: orNull(values.note),
      };
      await send(
        paper
          ? api.PATCH('/staff-documents/{document_id}', {
              params: { path: { document_id: paper.id } },
              body,
            })
          : api.POST('/staff-documents', { body: { ...body, staff_id } }),
      );
      toast(t(paper ? 'common.saved' : 'paper.added'));
      onClose();
    },
  );

  async function remove(id: string) {
    const isSure = await ask({
      title: t('common.deleteSure', { name: paper?.name ?? '' }),
      action: t('action.delete'),
      isDangerous: true,
    });
    if (!isSure) return;
    const params = { path: { document_id: id } };
    const isDone = await run(
      () => send(api.DELETE('/staff-documents/{document_id}', { params })),
      t('common.deleted'),
    );
    if (isDone) onClose();
  }

  return (
    <Dialog
      title={paper ? `${paper.name}, ${paper.member.name}` : t('paper.new')}
      onClose={onClose}
    >
      <FormBody form={form} action={t('action.save')} onCancel={onClose}>
        {!paper && !staffId && (
          <SelectField
            form={form}
            name="staff_id"
            label={t('staff.name')}
            options={toOptions(colleagues)}
          />
        )}
        <div className="form-row">
          <TextField
            form={form}
            name="name"
            label={t('paper.name')}
            hint={t('paper.nameHint')}
            minLength={2}
            maxLength={100}
          />
          <TextField
            form={form}
            name="number"
            label={t('paper.number')}
            maxLength={50}
            isOptional
          />
        </div>
        <TextField
          form={form}
          name="expires_on"
          label={t('paper.expires')}
          hint={t('paper.expiresHint')}
          type="date"
          isOptional
        />
        <TextField
          form={form}
          name="note"
          label={t('common.note')}
          maxLength={300}
          isOptional
        />
        {paper && (
          <button type="button" className="link" onClick={() => remove(paper.id)}>
            {t('action.delete')}
          </button>
        )}
      </FormBody>
    </Dialog>
  );
}
