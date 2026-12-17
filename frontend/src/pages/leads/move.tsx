import { useState } from 'react';
import { Link } from 'react-router';
import { $api, api, type Schema } from '@/api/client';
import { useOpenGroups } from '@/api/lists';
import { useCan } from '@/api/me';
import { send } from '@/api/query';
import { t } from '@/i18n';
import { formatPhone } from '@/i18n/format';
import { Button } from '@/ui/button';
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
import { toast, useAction } from '@/ui/overlays';

type Lead = Schema['LeadRead'];
type Stage = Schema['StageRead'];

export function leadName(lead: { name: string | null; phone_number: string }): string {
  return lead.name ?? formatPhone(lead.phone_number);
}

/** Moving to success or to loss needs an answer first. */
export function useMoveLead() {
  const { run } = useAction();
  const [asked, setAsked] = useState<{ lead: Lead; stage: Stage } | null>(null);

  async function move(lead: Lead, stage: Stage) {
    if (lead.stage.id === stage.id) return;
    const isNewStudent = stage.kind === 'won' && !lead.student_id;
    if (stage.kind === 'lost' || isNewStudent) {
      setAsked({ lead, stage });
      return;
    }
    await run(
      () =>
        send(
          api.POST('/leads/{lead_id}/stage', {
            params: { path: { lead_id: lead.id } },
            body: { stage_id: stage.id },
          }),
        ),
      t('lead.moved', { stage: stage.name }),
    );
  }

  const close = () => setAsked(null);
  const dialog =
    asked &&
    (asked.stage.kind === 'lost' ? (
      <LostDialog lead={asked.lead} stage={asked.stage} onClose={close} />
    ) : (
      <ConvertDialog lead={asked.lead} onClose={close} />
    ));
  return { move, dialog };
}

const LOST: Schema['LostReason'][] = [
  'price',
  'schedule',
  'location',
  'no_answer',
  'competitor',
  'not_ready',
  'invalid_contact',
  'other',
];

function LostDialog({ lead, stage, onClose }: { lead: Lead; stage: Stage; onClose: () => void }) {
  const form = useForm({ reason: '', comment: '' }, async ({ reason, comment }) => {
    await send(
      api.POST('/leads/{lead_id}/stage', {
        params: { path: { lead_id: lead.id } },
        body: {
          stage_id: stage.id,
          lost_reason: reason as Schema['LostReason'],
          lost_comment: orNull(comment),
        },
      }),
    );
    toast(t('lead.moved', { stage: stage.name }));
    onClose();
  });
  return (
    <Dialog title={t('lead.lostTitle')} onClose={onClose}>
      <FormBody form={form} action={t('lead.lostAction')} onCancel={onClose}>
        <SelectField
          form={form}
          name="reason"
          label={t('lead.lost')}
          options={LOST.map((value) => ({ value, label: t(`lostReason.${value}`) }))}
        />
        <TextAreaField form={form} name="comment" label={t('common.note')} isOptional rows={2} />
      </FormBody>
    </Dialog>
  );
}

export function ConvertDialog({ lead, onClose }: { lead: Lead; onClose: () => void }) {
  const canEnroll = useCan()('groups.manage');
  const groups = useOpenGroups(lead.branch.id, canEnroll);
  const { run, isBusy } = useAction();
  const same = $api.useQuery('get', '/leads/same-phone', {
    params: { query: { phone_number: lead.phone_number } },
  }).data?.students;
  const [first = '', ...rest] = (lead.name ?? '').split(' ');

  const convert = (body: Schema['ConvertInput']) =>
    send(api.POST('/leads/{lead_id}/student', { params: { path: { lead_id: lead.id } }, body }));
  const form = useForm(
    {
      first_name: first,
      last_name: rest.join(' '),
      phone_number: lead.phone_number,
      group_id: '',
      custom: {} as CustomValues,
    },
    async ({ group_id, custom, ...names }) => {
      await convert({
        student: {
          ...names,
          phone_number: orNull(names.phone_number),
          branch_id: lead.branch.id,
          custom_values: custom,
        },
        group_id: orNull(group_id),
      });
      toast(t('lead.converted'));
      onClose();
    },
  );
  // The form sends the fields of the student inside of `student`.
  const studentForm = { ...form, wrong: (name: string) => form.wrong(`student.${name}`) };

  return (
    <Dialog title={t('lead.convert')} onClose={onClose}>
      {!!same?.length && (
        <div className="hint-box">
          <p>{t('lead.sameStudent')}</p>
          {same.map((student) => (
            <div key={student.id} className="hint-box__row">
              <Link to={`/students/${student.id}`}>
                {student.first_name} {student.last_name}
              </Link>
              <Button
                size="small"
                isBusy={isBusy}
                onClick={async () => {
                  const isDone = await run(
                    () => convert({ student_id: student.id }),
                    t('lead.converted'),
                  );
                  if (isDone) onClose();
                }}
              >
                {t('lead.joinStudent')}
              </Button>
            </div>
          ))}
        </div>
      )}
      <FormBody form={form} action={t('lead.convert')} onCancel={onClose}>
        <div className="form-row">
          <TextField form={studentForm} name="first_name" label={t('student.firstName')} />
          <TextField form={studentForm} name="last_name" label={t('student.lastName')} />
        </div>
        <PhoneField form={studentForm} name="phone_number" label={t('common.phone')} isOptional />
        {canEnroll && (
          <SelectField
            form={form}
            name="group_id"
            label={t('lead.convertGroup')}
            options={toOptions(groups)}
            empty={t('lead.convertLater')}
          />
        )}
        <CustomFields
          entity="student"
          values={form.values.custom}
          onChange={(custom) => form.set({ custom })}
        />
      </FormBody>
    </Dialog>
  );
}
