import { Plus, Trash2 } from 'lucide-react';
import { useState } from 'react';
import { $api, api, type Schema } from '@/api/client';
import { send } from '@/api/query';
import { t } from '@/i18n';
import { formatDate, today } from '@/i18n/format';
import { Button, IconButton } from '@/ui/button';
import { Dialog } from '@/ui/dialog';
import { FormBody, TextField, useForm } from '@/ui/form';
import { ask, toast, useAction } from '@/ui/overlays';
import { Empty, Load, Sheet } from '@/ui/page';
import { Table } from '@/ui/table';

type Holiday = Schema['HolidayRead'];

export function HolidaySettings() {
  const { run } = useAction();
  const [isAdding, setAdding] = useState(false);
  const query = $api.useQuery('get', '/holidays');

  async function remove({ id, name }: Holiday) {
    const isSure = await ask({
      title: t('common.deleteSure', { name }),
      text: t('holiday.deleteText'),
      action: t('action.delete'),
      isDangerous: true,
    });
    if (!isSure) return;
    const params = { path: { holiday_id: id } };
    await run(() => send(api.DELETE('/holidays/{holiday_id}', { params })), t('common.deleted'));
  }

  return (
    <Sheet
      isFlush
      title={t('settings.holidays')}
      actions={
        <Button size="small" icon={Plus} onClick={() => setAdding(true)}>
          {t('holiday.new')}
        </Button>
      }
    >
      <Load query={query}>
        {(all) => {
          const holidays = all.filter(({ ends_on }) => ends_on >= `${today().slice(0, 4)}-01-01`);
          return holidays.length ? (
            <Table
              rows={holidays}
              rowKey={(row) => row.id}
              columns={[
                { title: t('common.name'), cell: (row) => row.name },
                {
                  title: t('holiday.days'),
                  cell: ({ starts_on, ends_on }) =>
                    starts_on === ends_on
                      ? formatDate(starts_on)
                      : `${formatDate(starts_on)} – ${formatDate(ends_on)}`,
                },
                {
                  title: t('action.delete'),
                  cell: (row) => (
                    <IconButton
                      icon={Trash2}
                      label={t('action.delete')}
                      onClick={() => remove(row)}
                    />
                  ),
                },
              ]}
            />
          ) : (
            <Empty text={t('holiday.empty')} />
          );
        }}
      </Load>
      {isAdding && <HolidayDialog onClose={() => setAdding(false)} />}
    </Sheet>
  );
}

function HolidayDialog({ onClose }: { onClose: () => void }) {
  const form = useForm({ name: '', starts_on: '', ends_on: '' }, async (values) => {
    await send(
      api.POST('/holidays', { body: { ...values, ends_on: values.ends_on || values.starts_on } }),
    );
    toast(t('common.added'));
    onClose();
  });
  return (
    <Dialog title={t('holiday.new')} onClose={onClose}>
      <p className="muted">{t('holiday.text')}</p>
      <FormBody form={form} action={t('action.add')} onCancel={onClose}>
        <TextField
          form={form}
          name="name"
          label={t('common.name')}
          minLength={2}
          maxLength={100}
          autoFocus
        />
        <div className="form-row">
          <TextField form={form} name="starts_on" label={t('holiday.first')} type="date" />
          <TextField
            form={form}
            name="ends_on"
            label={t('holiday.last')}
            type="date"
            min={form.values.starts_on}
            isOptional
          />
        </div>
      </FormBody>
    </Dialog>
  );
}
