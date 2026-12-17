import { useNavigate } from 'react-router';
import { api, type Schema } from '@/api/client';
import { useBranches, useDefaultBranch } from '@/api/lists';
import { send } from '@/api/query';
import { t } from '@/i18n';
import { CustomFields, type CustomValues } from '@/ui/custom-fields';
import { Dialog } from '@/ui/dialog';
import {
  CheckField,
  FormBody,
  orNull,
  PhoneField,
  SelectField,
  TextAreaField,
  TextField,
  toOptions,
  useForm,
} from '@/ui/form';
import { toast } from '@/ui/overlays';
import { Picker, type Found } from '@/ui/picker';
import { useStudentSearch } from './search';

type Student = Schema['StudentDetail'];
const STATUSES: Schema['StudentStatus'][] = ['active', 'frozen', 'graduated', 'left'];

export function StudentDialog({ student, onClose }: { student?: Student; onClose: () => void }) {
  const navigate = useNavigate();
  const branches = useBranches();
  const branch = useDefaultBranch();
  const form = useForm(
    {
      first_name: student?.first_name ?? '',
      last_name: student?.last_name ?? '',
      phone_number: student?.phone_number ?? '',
      branch_id: student?.branch.id ?? branch,
      status: student?.status ?? ('active' as Schema['StudentStatus']),
      birthday: student?.birthday ?? '',
      gender: (student?.gender ?? '') as string,
      address: student?.address ?? '',
      notes: student?.notes ?? '',
      custom: (student?.custom_values ?? {}) as CustomValues,
      friend: (student?.referred_by ?? null) as Found | null,
      // Only for a new student: usually a parent stands at the desk.
      guardian_name: '',
      guardian_phone: '',
    },
    async ({ custom, friend, guardian_name, guardian_phone, ...values }) => {
      const body = {
        ...values,
        phone_number: orNull(values.phone_number),
        birthday: orNull(values.birthday),
        gender: orNull(values.gender) as Schema['Gender'] | null,
        address: orNull(values.address),
        notes: orNull(values.notes),
        referred_by_id: friend?.id ?? null,
        custom_values: custom,
      };
      if (student) {
        const path = { student_id: student.id };
        await send(api.PATCH('/students/{student_id}', { params: { path }, body }));
        toast(t('common.saved'));
        onClose();
        return;
      }
      const guardians = guardian_phone
        ? [{ full_name: guardian_name, phone_number: guardian_phone, is_primary: true }]
        : [];
      const created = await send(api.POST('/students', { body: { ...body, guardians } }));
      toast(t('student.added'));
      onClose();
      navigate(`/students/${created.id}`);
    },
  );
  return (
    <Dialog title={student ? t('action.edit') : t('student.new')} onClose={onClose}>
      <FormBody
        form={form}
        action={student ? t('action.save') : t('action.add')}
        onCancel={onClose}
      >
        <div className="form-row">
          <TextField form={form} name="first_name" label={t('student.firstName')} autoFocus />
          <TextField form={form} name="last_name" label={t('student.lastName')} />
        </div>
        <div className="form-row">
          <PhoneField form={form} name="phone_number" label={t('common.phone')} isOptional />
          <TextField
            form={form}
            name="birthday"
            label={t('student.birthday')}
            type="date"
            isOptional
          />
        </div>
        {!student && (
          <div className="form-row">
            <TextField
              form={form}
              name="guardian_name"
              label={t('student.guardians')}
              placeholder={t('guardian.name')}
              isOptional={!form.values.guardian_phone}
              minLength={2}
            />
            <TextField
              form={form}
              name="guardian_phone"
              label={t('common.phone')}
              type="tel"
              placeholder="90 123 45 67"
              isOptional={!form.values.guardian_name}
            />
          </div>
        )}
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
            name="gender"
            label={t('student.gender')}
            options={(['female', 'male'] as const).map((value) => ({
              value,
              label: t(`gender.${value}`),
            }))}
            isOptional
          />
          {student && (
            <SelectField
              form={form}
              name="status"
              label={t('common.status')}
              options={STATUSES.map((value) => ({ value, label: t(`studentStatus.${value}`) }))}
            />
          )}
        </div>
        <TextField form={form} name="address" label={t('student.address')} isOptional />
        <Picker
          label={t('student.referredBy')}
          chosen={form.values.friend}
          onChoose={(friend) => form.set({ friend })}
          useSearch={useStudentSearch}
          isOptional
        />
        <TextAreaField form={form} name="notes" label={t('student.notes')} isOptional rows={2} />
        <CustomFields
          entity="student"
          values={form.values.custom}
          onChange={(custom) => form.set({ custom })}
        />
      </FormBody>
    </Dialog>
  );
}

const RELATIONS: Schema['GuardianRelation'][] = ['mother', 'father', 'other'];

export function GuardianDialog({
  studentId,
  guardian,
  onClose,
}: {
  studentId: string;
  guardian?: Schema['GuardianRead'];
  onClose: () => void;
}) {
  const form = useForm(
    {
      full_name: guardian?.full_name ?? '',
      phone_number: guardian?.phone_number ?? '',
      relation: guardian?.relation ?? ('mother' as Schema['GuardianRelation']),
      is_primary: guardian?.is_primary ?? false,
    },
    async (body) => {
      const path = { student_id: studentId };
      await send(
        guardian
          ? api.PATCH('/students/{student_id}/guardians/{guardian_id}', {
              params: { path: { ...path, guardian_id: guardian.id } },
              body,
            })
          : api.POST('/students/{student_id}/guardians', { params: { path }, body }),
      );
      toast(guardian ? t('common.saved') : t('common.added'));
      onClose();
    },
  );
  return (
    <Dialog title={guardian ? t('action.edit') : t('guardian.add')} onClose={onClose}>
      <FormBody
        form={form}
        action={guardian ? t('action.save') : t('action.add')}
        onCancel={onClose}
      >
        <TextField form={form} name="full_name" label={t('guardian.name')} autoFocus />
        <PhoneField form={form} name="phone_number" label={t('common.phone')} />
        <SelectField
          form={form}
          name="relation"
          label={t('guardian.relation')}
          options={RELATIONS.map((value) => ({ value, label: t(`relation.${value}`) }))}
        />
        <CheckField
          form={form}
          name="is_primary"
          label={t('guardian.primary')}
          hint={t('guardian.primaryHint')}
        />
      </FormBody>
    </Dialog>
  );
}
