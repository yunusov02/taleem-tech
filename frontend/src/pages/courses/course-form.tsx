import { useNavigate } from 'react-router';
import { api, type Schema } from '@/api/client';
import { useCourses } from '@/api/lists';
import { send } from '@/api/query';
import { t } from '@/i18n';
import { Dialog } from '@/ui/dialog';
import {
  CheckField,
  FormBody,
  MoneyField,
  orNull,
  plainNumber,
  SelectField,
  TextAreaField,
  TextField,
  toOptions,
  useForm,
} from '@/ui/form';
import { toast } from '@/ui/overlays';
import { PRICE_TYPES } from '@/pages/groups/group-form';

export function CourseDialog({
  course,
  onClose,
}: {
  course?: Schema['CourseRead'];
  onClose: () => void;
}) {
  const navigate = useNavigate();
  const courses = useCourses().filter(({ id }) => id !== course?.id);
  const form = useForm(
    {
      name: course?.name ?? '',
      level: course?.level ?? '',
      parent_id: course?.parent_id ?? '',
      price: plainNumber(course?.price),
      price_type: course?.price_type ?? ('monthly' as Schema['PriceType']),
      duration_months: String(course?.duration_months ?? ''),
      lessons_count: String(course?.lessons_count ?? ''),
      description: course?.description ?? '',
      is_active: course?.is_active ?? true,
    },
    async (values) => {
      const body = {
        ...values,
        level: orNull(values.level),
        parent_id: orNull(values.parent_id),
        price: values.price_type === 'free' ? 0 : values.price,
        duration_months: values.duration_months ? Number(values.duration_months) : null,
        lessons_count: values.lessons_count ? Number(values.lessons_count) : null,
        description: orNull(values.description),
      };
      if (course) {
        const params = { path: { course_id: course.id } };
        await send(api.PATCH('/courses/{course_id}', { params, body }));
        toast(t('common.saved'));
        onClose();
        return;
      }
      const created = await send(api.POST('/courses', { body }));
      toast(t('course.added'));
      onClose();
      navigate(`/courses/${created.id}`);
    },
  );
  return (
    <Dialog title={course ? t('action.edit') : t('course.new')} onClose={onClose}>
      <FormBody
        form={form}
        action={course ? t('action.save') : t('action.add')}
        onCancel={onClose}
      >
        <div className="form-row">
          <TextField form={form} name="name" label={t('common.name')} maxLength={50} autoFocus />
          <TextField
            form={form}
            name="level"
            label={t('course.level')}
            placeholder="B1"
            maxLength={50}
            isOptional
          />
        </div>
        <div className="form-row">
          <SelectField
            form={form}
            name="price_type"
            label={t('group.priceType')}
            options={PRICE_TYPES.map((value) => ({ value, label: t(`priceType.${value}`) }))}
          />
          {form.values.price_type !== 'free' && (
            <MoneyField form={form} name="price" label={t('course.price')} />
          )}
        </div>
        <div className="form-row">
          <TextField
            form={form}
            name="duration_months"
            label={t('course.duration')}
            type="number"
            min={1}
            isOptional
          />
          <TextField
            form={form}
            name="lessons_count"
            label={t('course.lessons')}
            type="number"
            min={1}
            isOptional
          />
        </div>
        {courses.length > 0 && (
          <SelectField
            form={form}
            name="parent_id"
            label={t('course.parent')}
            options={toOptions(courses)}
            isOptional
          />
        )}
        <TextAreaField
          form={form}
          name="description"
          label={t('course.description')}
          isOptional
          rows={2}
        />
        {course && (
          <CheckField
            form={form}
            name="is_active"
            label={t('course.active')}
            hint={t('course.activeHint')}
          />
        )}
      </FormBody>
    </Dialog>
  );
}
