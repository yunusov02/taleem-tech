import { useNavigate } from 'react-router';
import { api, type Schema } from '@/api/client';
import {
  useBranches,
  useColleagues,
  useCourses,
  useDefaultBranch,
  useRooms,
} from '@/api/lists';
import { send } from '@/api/query';
import { t } from '@/i18n';
import { today, WEEKDAYS } from '@/i18n/format';
import { Dialog } from '@/ui/dialog';
import {
  FormBody,
  groupDigits,
  MoneyField,
  orNull,
  plainNumber,
  SelectField,
  TextField,
  toOptions,
  useForm,
} from '@/ui/form';
import { toast } from '@/ui/overlays';

type Group = Schema['GroupDetail'];
type Weekday = Schema['Weekday'];
export const PRICE_TYPES: Schema['PriceType'][] = ['monthly', 'lesson', 'course', 'free'];

function orNumber(value: string): number | null {
  return value ? Number(value) : null;
}

/** Those who teach come first, but a director of a small centre may teach as well. */
export function useTeacherOptions() {
  const colleagues = useColleagues();
  return toOptions([
    ...colleagues.filter(({ is_teacher }) => is_teacher),
    ...colleagues.filter(({ is_teacher }) => !is_teacher),
  ]);
}

export function GroupDialog({ group, onClose }: { group?: Group; onClose: () => void }) {
  const navigate = useNavigate();
  const branches = useBranches();
  const branch = useDefaultBranch();
  const courses = useCourses();
  const teachers = useTeacherOptions();
  const form = useForm(
    {
      name: group?.name ?? '',
      course_id: group?.course.id ?? '',
      status: (group?.status === 'forming' ? 'forming' : 'active') as 'forming' | 'active',
      max_students: String(group?.max_students ?? ''),
      started_on: group?.started_on ?? (group ? '' : today()),
      ends_on: group?.ends_on ?? '',
      price: plainNumber(group?.price),
      price_type: (group?.price_type ?? '') as string,
      lessons_total: String(group?.lessons_total ?? ''),
      // Only for a new group; later they are changed one by one, from a given day.
      branch_id: branch,
      teacher_id: '',
      weekdays: [] as Weekday[],
      start_time: '14:00',
      end_time: '15:30',
      room_id: '',
    },
    async (values) => {
      const common = {
        name: values.name,
        course_id: values.course_id,
        status: values.status,
        max_students: orNumber(values.max_students),
        started_on: orNull(values.started_on),
        ends_on: orNull(values.ends_on),
        price: values.price || undefined,
        price_type: (values.price_type || undefined) as Schema['PriceType'] | undefined,
        lessons_total: orNumber(values.lessons_total),
      };
      if (group) {
        const params = { path: { group_id: group.id } };
        await send(api.PATCH('/groups/{group_id}', { params, body: common }));
        toast(t('common.saved'));
        onClose();
        return;
      }
      const created = await send(
        api.POST('/groups', {
          body: {
            ...common,
            branch_id: values.branch_id,
            teacher_id: orNull(values.teacher_id),
            times: values.weekdays.map((weekday) => ({
              weekday,
              start_time: values.start_time,
              end_time: values.end_time,
              room_id: orNull(values.room_id),
            })),
          },
        }),
      );
      toast(t('group.added'));
      onClose();
      navigate(`/groups/${created.id}`);
    },
  );
  const { values } = form;
  const rooms = useRooms(group?.branch.id ?? values.branch_id);
  const course = courses.find(({ id }) => id === values.course_id);
  return (
    <Dialog title={group ? t('action.edit') : t('group.new')} onClose={onClose} isWide>
      <FormBody
        form={form}
        action={group ? t('action.save') : t('group.new')}
        onCancel={onClose}
      >
        <div className="form-row">
          <SelectField
            form={form}
            name="course_id"
            label={t('group.course')}
            options={toOptions(
              courses.filter(({ id, is_active }) => is_active || id === group?.course.id),
            )}
          />
          <TextField
            form={form}
            name="name"
            label={t('group.name')}
            minLength={2}
            maxLength={50}
          />
        </div>
        {!group && (
          <>
            <div className="form-row">
              {branches.length > 1 && (
                <SelectField
                  form={form}
                  name="branch_id"
                  label={t('common.branch')}
                  options={toOptions(branches)}
                  onChange={() => form.set({ room_id: '' })}
                />
              )}
              <SelectField
                form={form}
                name="teacher_id"
                label={t('group.teacher')}
                options={teachers}
                empty={t('group.noTeacher')}
              />
            </div>
            <fieldset className="field choice">
              <legend>{t('group.weekdays')}</legend>
              <div className="choice__options">
                {WEEKDAYS.map((weekday) => (
                  <label key={weekday}>
                    <input
                      type="checkbox"
                      aria-label={t(`weekday.${weekday}`)}
                      checked={values.weekdays.includes(weekday)}
                      onChange={({ target }) =>
                        form.set({
                          weekdays: target.checked
                            ? [...values.weekdays, weekday]
                            : values.weekdays.filter((day) => day !== weekday),
                        })
                      }
                    />
                    <span>{t(`weekdayShort.${weekday}`)}</span>
                  </label>
                ))}
              </div>
            </fieldset>
            {values.weekdays.length > 0 && (
              <div className="form-row">
                <TextField form={form} name="start_time" label={t('group.start')} type="time" />
                <TextField form={form} name="end_time" label={t('group.end')} type="time" />
                <SelectField
                  form={form}
                  name="room_id"
                  label={t('group.room')}
                  options={toOptions(rooms)}
                  empty={t('group.noRoom')}
                />
              </div>
            )}
          </>
        )}
        <div className="form-row">
          <MoneyField
            form={form}
            name="price"
            label={t('group.price')}
            hint={
              !group && course
                ? `${t('group.priceHint')}: ${groupDigits(plainNumber(course.price))}`
                : undefined
            }
            isOptional={!group}
          />
          <SelectField
            form={form}
            name="price_type"
            label={t('group.priceType')}
            options={PRICE_TYPES.map((value) => ({ value, label: t(`priceType.${value}`) }))}
            empty={group ? undefined : course && t(`priceType.${course.price_type}`)}
            isOptional={!group}
          />
          <TextField
            form={form}
            name="max_students"
            label={t('group.maxStudents')}
            hint={t('group.maxHint')}
            type="number"
            min={1}
            isOptional
          />
        </div>
        <div className="form-row">
          <TextField
            form={form}
            name="started_on"
            label={t('group.startedOn')}
            type="date"
            isOptional
          />
          <TextField form={form} name="ends_on" label={t('group.endsOn')} type="date" isOptional />
          <SelectField
            form={form}
            name="status"
            label={t('group.status')}
            options={(['active', 'forming'] as const).map((value) => ({
              value,
              label: t(`groupStatus.${value}`),
            }))}
          />
          {(values.price_type || course?.price_type) === 'course' && (
            <TextField
              form={form}
              name="lessons_total"
              label={t('group.lessonsTotal')}
              type="number"
              min={1}
              isOptional
            />
          )}
        </div>
      </FormBody>
    </Dialog>
  );
}
