import { useState } from 'react';
import { Link } from 'react-router';
import { api, type Schema } from '@/api/client';
import { useBranches, useColleagues, useCourses, useDefaultBranch } from '@/api/lists';
import { useMe } from '@/api/me';
import { hasCode } from '@/api/problem';
import { send } from '@/api/query';
import { t } from '@/i18n';
import { CustomFields, type CustomValues } from '@/ui/custom-fields';
import { Dialog } from '@/ui/dialog';
import {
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
import { useStudentSearch } from '@/pages/students/search';

export const SOURCES: Schema['LeadSource'][] = [
  'instagram',
  'telegram',
  'phone_call',
  'walk_in',
  'referral',
  'website',
  'facebook',
  'event',
];

export function LeadDialog({
  lead,
  onClose,
}: {
  lead?: Schema['LeadRead'];
  onClose: () => void;
}) {
  // An open lead with the same number: continue it, or add another one on purpose.
  const [known, setKnown] = useState<{ phone: string; id: string } | null>(null);
  const branches = useBranches();
  const branch = useDefaultBranch();
  const courses = useCourses();
  const colleagues = useColleagues();
  const { membership_id } = useMe();
  const form = useForm(
    {
      name: lead?.name ?? '',
      phone_number: lead?.phone_number ?? '',
      source: (lead?.source ?? '') as string,
      branch_id: lead?.branch.id ?? branch,
      course_id: lead?.course?.id ?? '',
      assigned_to_id: lead ? (lead.assigned_to?.id ?? '') : membership_id,
      notes: lead?.notes ?? '',
      friend: (lead?.referred_by ?? null) as Found | null,
      custom: (lead?.custom_values ?? {}) as CustomValues,
    },
    async ({ custom, friend, ...values }) => {
      const body = {
        ...values,
        name: orNull(values.name),
        source: values.source as Schema['LeadSource'],
        course_id: orNull(values.course_id),
        assigned_to_id: orNull(values.assigned_to_id),
        notes: orNull(values.notes),
        referred_by_id: values.source === 'referral' ? (friend?.id ?? null) : null,
        custom_values: custom,
      };
      if (lead) {
        const path = { lead_id: lead.id };
        await send(api.PATCH('/leads/{lead_id}', { params: { path }, body }));
        toast(t('common.saved'));
      } else {
        try {
          await send(
            api.POST('/leads', {
              body: { ...body, allow_duplicate: known?.phone === values.phone_number },
            }),
          );
        } catch (error) {
          if (!hasCode(error, 'lead_exists')) throw error;
          const { details } = error as Schema['ErrorBody'];
          setKnown({ phone: values.phone_number, id: String(details?.lead_id) });
          return;
        }
        toast(t('lead.added'));
      }
      onClose();
    },
  );
  const isKnown = known?.phone === form.values.phone_number;
  return (
    <Dialog title={lead ? t('action.edit') : t('lead.new')} onClose={onClose}>
      {isKnown && (
        <div className="hint-box" role="alert">
          <p>{t('lead.existsText')}</p>
          <div>
            <Link to={`/leads/${known.id}`} className="button button--plain button--small">
              {t('lead.openExisting')}
            </Link>
          </div>
        </div>
      )}
      <FormBody
        form={form}
        action={lead ? t('action.save') : isKnown ? t('lead.addAnyway') : t('action.add')}
        onCancel={onClose}
      >
        <div className="form-row">
          <PhoneField form={form} name="phone_number" label={t('common.phone')} />
          <TextField form={form} name="name" label={t('lead.name')} isOptional maxLength={100} />
        </div>
        <div className="form-row">
          <SelectField
            form={form}
            name="source"
            label={t('lead.source')}
            options={SOURCES.map((value) => ({ value, label: t(`leadSource.${value}`) }))}
          />
          <SelectField
            form={form}
            name="course_id"
            label={t('lead.course')}
            options={toOptions(courses.filter(({ is_active }) => is_active))}
            isOptional
          />
        </div>
        {form.values.source === 'referral' && (
          <Picker
            label={t('student.referredBy')}
            chosen={form.values.friend}
            onChoose={(friend) => form.set({ friend })}
            useSearch={useStudentSearch}
            isOptional
          />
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
            name="assigned_to_id"
            label={t('lead.assigned')}
            options={toOptions(colleagues)}
            empty={t('lead.nobody')}
          />
        </div>
        <TextAreaField form={form} name="notes" label={t('lead.notes')} isOptional rows={2} />
        <CustomFields
          entity="lead"
          values={form.values.custom}
          onChange={(custom) => form.set({ custom })}
        />
      </FormBody>
    </Dialog>
  );
}
