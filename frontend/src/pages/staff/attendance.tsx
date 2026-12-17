import { Plus } from 'lucide-react';
import { useState } from 'react';
import { $api, api, type Schema } from '@/api/client';
import { send } from '@/api/query';
import { t } from '@/i18n';
import { formatDay, formatTime, today } from '@/i18n/format';
import { Button } from '@/ui/button';
import { Dialog } from '@/ui/dialog';
import { FormBody, orNull, SelectField, TextField, useForm } from '@/ui/form';
import { toast, useAction } from '@/ui/overlays';
import { Chip, Empty, Load, Sheet } from '@/ui/page';
import { Table } from '@/ui/table';

type Day = Schema['StaffAttendanceRead'];

const DAYS = 14;
const TONE = { present: 'good', late: 'warn', absent: 'bad', excused: 'info' } as const;
const STATUSES = ['present', 'late', 'absent', 'excused'] as const;

/** When somebody has come to work. The screen at the entrance writes it by itself. */
export function StaffAttendance({ staffId, canManage }: { staffId: string; canManage: boolean }) {
  const [opened, setOpened] = useState<Day | 'new' | null>(null);
  const query = $api.useQuery('get', '/staff-attendance', {
    params: { query: { staff_id: staffId, limit: DAYS } },
  });
  return (
    <Sheet
      isFlush
      title={t('staff.attendance')}
      actions={
        canManage && (
          <Button size="small" icon={Plus} onClick={() => setOpened('new')}>
            {t('action.add')}
          </Button>
        )
      }
    >
      <Load query={query}>
        {({ items }) =>
          items.length ? (
            <Table
              rows={items}
              rowKey={(row) => row.id}
              onOpen={canManage ? setOpened : undefined}
              columns={[
                { title: t('common.day'), cell: (row) => formatDay(row.day) },
                {
                  title: t('common.status'),
                  cell: (row) => (
                    <Chip tone={TONE[row.status]}>{t(`attendance.${row.status}`)}</Chip>
                  ),
                },
                {
                  title: t('staff.cameAndLeft'),
                  cell: (row) =>
                    row.check_in &&
                    `${formatTime(row.check_in)}${row.check_out ? `–${formatTime(row.check_out)}` : ''}`,
                  isNumber: true,
                },
              ]}
            />
          ) : (
            <Empty text={t('staff.noAttendance')} />
          )
        }
      </Load>
      {opened && (
        <DayDialog
          staffId={staffId}
          row={opened === 'new' ? undefined : opened}
          onClose={() => setOpened(null)}
        />
      )}
    </Sheet>
  );
}

function DayDialog({
  staffId,
  row,
  onClose,
}: {
  staffId: string;
  row?: Day;
  onClose: () => void;
}) {
  const { run } = useAction();
  const form = useForm(
    {
      day: row?.day ?? today(),
      status: row?.status ?? ('present' as Day['status']),
      check_in: row?.check_in ? formatTime(row.check_in) : '',
      check_out: row?.check_out ? formatTime(row.check_out) : '',
      note: row?.note ?? '',
    },
    async ({ day, status, check_in, check_out, note }) => {
      await send(
        api.PUT('/staff/{staff_id}/attendance/{day}', {
          params: { path: { staff_id: staffId, day } },
          body: {
            status,
            check_in: orNull(check_in),
            check_out: orNull(check_out),
            note: orNull(note),
          },
        }),
      );
      toast(t('common.saved'));
      onClose();
    },
  );
  return (
    <Dialog title={row ? formatDay(row.day) : t('staff.attendance')} onClose={onClose}>
      <FormBody form={form} action={t('action.save')} onCancel={onClose}>
        <div className="form-row">
          {!row && <TextField form={form} name="day" label={t('common.day')} type="date" />}
          <SelectField
            form={form}
            name="status"
            label={t('common.status')}
            options={STATUSES.map((value) => ({ value, label: t(`attendance.${value}`) }))}
          />
        </div>
        <div className="form-row">
          <TextField form={form} name="check_in" label={t('staff.came')} type="time" isOptional />
          <TextField form={form} name="check_out" label={t('staff.left')} type="time" isOptional />
        </div>
        <TextField form={form} name="note" label={t('common.note')} isOptional />
        {row && (
          <button
            type="button"
            className="link"
            onClick={async () => {
              const path = { staff_id: staffId, day: row.day };
              const isDone = await run(
                () => send(api.DELETE('/staff/{staff_id}/attendance/{day}', { params: { path } })),
                t('common.deleted'),
              );
              if (isDone) onClose();
            }}
          >
            {t('action.delete')}
          </button>
        )}
      </FormBody>
    </Dialog>
  );
}
