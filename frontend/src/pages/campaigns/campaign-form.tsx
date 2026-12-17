import { api, type Schema } from '@/api/client';
import { useBranches, useCourses, useDefaultBranch } from '@/api/lists';
import { send } from '@/api/query';
import { t } from '@/i18n';
import { today } from '@/i18n/format';
import { SOURCES } from '@/pages/leads/lead-form';
import { Dialog } from '@/ui/dialog';
import {
  FormBody,
  MoneyField,
  orNull,
  plainNumber,
  SelectField,
  TextField,
  toOptions,
  useForm,
} from '@/ui/form';
import { toast } from '@/ui/overlays';

export function CampaignDialog({
  campaign,
  onClose,
  onSaved,
}: {
  campaign?: Schema['CampaignRead'];
  onClose: () => void;
  onSaved: (campaign: Schema['CampaignRead']) => void;
}) {
  const branches = useBranches();
  const branch = useDefaultBranch();
  const courses = useCourses();
  const form = useForm(
    {
      name: campaign?.name ?? '',
      source: (campaign?.source ?? '') as string,
      branch_id: campaign?.branch.id ?? branch,
      course_id: campaign?.course?.id ?? '',
      budget: Number(campaign?.budget) ? plainNumber(campaign?.budget) : '',
      starts_on: campaign ? (campaign.starts_on ?? '') : today(),
      ends_on: campaign?.ends_on ?? '',
    },
    async (values) => {
      const body = {
        ...values,
        source: values.source as Schema['LeadSource'],
        course_id: orNull(values.course_id),
        budget: values.budget || 0,
        starts_on: orNull(values.starts_on),
        ends_on: orNull(values.ends_on),
      };
      if (campaign) {
        const params = { path: { campaign_id: campaign.id } };
        const saved = await send(api.PATCH('/campaigns/{campaign_id}', { params, body }));
        toast(t('common.saved'));
        onSaved(saved);
      } else {
        const created = await send(api.POST('/campaigns', { body }));
        toast(t('campaign.added'));
        onSaved(created);
      }
    },
  );
  return (
    <Dialog title={campaign ? t('action.edit') : t('campaign.new')} onClose={onClose}>
      <FormBody
        form={form}
        action={campaign ? t('action.save') : t('action.add')}
        onCancel={onClose}
      >
        <TextField
          form={form}
          name="name"
          label={t('common.name')}
          hint={t('campaign.nameHint')}
          minLength={2}
          maxLength={100}
          autoFocus
        />
        <div className="form-row">
          <SelectField
            form={form}
            name="source"
            label={t('campaign.where')}
            options={SOURCES.map((value) => ({ value, label: t(`leadSource.${value}`) }))}
          />
          <MoneyField form={form} name="budget" label={t('campaign.budget')} isOptional />
        </div>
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
            name="course_id"
            label={t('lead.course')}
            options={toOptions(courses.filter(({ is_active }) => is_active))}
            isOptional
          />
        </div>
        <div className="form-row">
          <TextField
            form={form}
            name="starts_on"
            label={t('campaign.startsOn')}
            type="date"
            isOptional
          />
          <TextField
            form={form}
            name="ends_on"
            label={t('campaign.endsOn')}
            type="date"
            min={form.values.starts_on || undefined}
            isOptional
          />
        </div>
      </FormBody>
    </Dialog>
  );
}
