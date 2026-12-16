import { keepPreviousData } from '@tanstack/react-query';
import { $api, type Schema } from '@/api/client';
import { useBranches, useDefaultBranch } from '@/api/lists';
import { t } from '@/i18n';
import { formatTime, WEEKDAYS } from '@/i18n/format';
import { Dialog } from '@/ui/dialog';
import { SelectField, TextField, toOptions, useForm } from '@/ui/form';
import { groupBy } from '@/ui/group-by';
import { Load } from '@/ui/page';
import { useTeacherOptions } from '@/pages/groups/group-form';

/** When is there a room for a new group? */
export function FreeDialog({ onClose }: { onClose: () => void }) {
  const branches = useBranches();
  const branch = useDefaultBranch();
  const teachers = useTeacherOptions();
  const [first] = branches;
  const form = useForm(
    {
      branch_id: branch || (first?.id ?? ''),
      weekday: 'monday' as Schema['Weekday'],
      minutes: '90',
      teacher_id: '',
    },
    async () => {},
  );
  const { branch_id, weekday, minutes, teacher_id } = form.values;
  const query = $api.useQuery(
    'get',
    '/timetable/free',
    {
      params: {
        query: {
          branch_id,
          weekday,
          minutes: Number(minutes),
          teacher_id: teacher_id || undefined,
        },
      },
    },
    { enabled: branch_id !== '' && Number(minutes) >= 15, placeholderData: keepPreviousData },
  );
  return (
    <Dialog title={t('timetable.free')} onClose={onClose}>
      <p className="muted">{t('timetable.freeText')}</p>
      <div className="form">
        <div className="form-row">
          {branches.length > 1 && (
            <SelectField
              form={form}
              name="branch_id"
              label={t('common.branch')}
              options={toOptions(branches)}
            />
          )}
          <SelectField
            form={form}
            name="weekday"
            label={t('group.weekday')}
            options={WEEKDAYS.map((value) => ({ value, label: t(`weekday.${value}`) }))}
          />
        </div>
        <div className="form-row">
          <TextField
            form={form}
            name="minutes"
            label={t('timetable.minutes')}
            type="number"
            min={15}
            max={600}
            step={5}
          />
          <SelectField
            form={form}
            name="teacher_id"
            label={t('group.teacher')}
            options={teachers}
            empty={t('common.all')}
          />
        </div>
      </div>
      <Load query={query}>
        {(places) =>
          places.length ? (
            <ul className="free">
              {[...groupBy(places, ({ room }) => room.id)].map(([id, gaps]) => (
                <li key={id}>
                  <strong>{gaps[0]?.room.name}</strong>
                  <span>
                    {gaps.map(({ start_time, end_time }) => (
                      <span key={start_time} className="number">
                        {formatTime(start_time)}–{formatTime(end_time)}
                      </span>
                    ))}
                  </span>
                </li>
              ))}
            </ul>
          ) : (
            <p className="muted">{t('timetable.freeEmpty')}</p>
          )
        }
      </Load>
    </Dialog>
  );
}
