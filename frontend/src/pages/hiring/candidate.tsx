import { Trash2, UserRoundCheck } from 'lucide-react';
import { useState } from 'react';
import { Link } from 'react-router';
import { api, type Schema } from '@/api/client';
import { useCan } from '@/api/me';
import { send } from '@/api/query';
import { t } from '@/i18n';
import { formatPhone, formatTime, instant, localDay } from '@/i18n/format';
import { StaffDialog } from '@/pages/staff/staff-form';
import { Button } from '@/ui/button';
import { Dialog } from '@/ui/dialog';
import {
  ChoiceField,
  FormBody,
  orNull,
  PhoneField,
  SelectField,
  TextAreaField,
  TextField,
  useForm,
} from '@/ui/form';
import { ask, toast, useAction } from '@/ui/overlays';

type Candidate = Schema['CandidateRead'];
type Stage = Schema['CandidateStage'];

export const STAGES: Stage[] = ['new', 'interview', 'trial', 'hired', 'rejected'];

/** "Karimova Nodira Aliyevna" or "Nodira": what is the first name, only they know. */
function splitName(name: string) {
  const [first = '', ...rest] = name.trim().split(/\s+/);
  return { first_name: first, last_name: rest.join(' ') };
}

export function CandidateDialog({
  candidate,
  vacancies,
  onClose,
}: {
  candidate?: Candidate;
  vacancies: Schema['VacancyRead'][];
  onClose: () => void;
}) {
  const canHire = useCan()('accounts.manage');
  const { run } = useAction();
  const [isHiring, setHiring] = useState(false);
  const params = { path: { candidate_id: candidate?.id ?? '' } };
  const open = vacancies.filter(({ id, is_open }) => is_open || id === candidate?.vacancy?.id);
  const form = useForm(
    {
      name: candidate?.name ?? '',
      phone_number: candidate?.phone_number ?? '',
      vacancy_id: candidate?.vacancy?.id ?? (open.length === 1 ? (open[0]?.id ?? '') : ''),
      stage: candidate?.stage ?? ('new' as Stage),
      day: candidate?.meeting_at ? localDay(candidate.meeting_at) : '',
      time: candidate?.meeting_at ? formatTime(candidate.meeting_at) : '',
      about: candidate?.about ?? '',
      notes: candidate?.notes ?? '',
    },
    async ({ day, time, vacancy_id, about, notes, ...values }) => {
      const body = {
        ...values,
        vacancy_id: orNull(vacancy_id),
        about: orNull(about),
        notes: orNull(notes),
        meeting_at: day ? instant(day, time || '09:00') : null,
      };
      await send(
        candidate
          ? api.PATCH('/candidates/{candidate_id}', { params, body })
          : api.POST('/candidates', { body }),
      );
      toast(t(candidate ? 'common.saved' : 'candidate.added'));
      onClose();
    },
  );

  async function remove() {
    const isSure = await ask({
      title: t('common.deleteSure', { name: candidate?.name ?? '' }),
      text: t('candidate.deleteText'),
      action: t('action.delete'),
      isDangerous: true,
    });
    if (!isSure) return;
    const isDone = await run(
      () => send(api.DELETE('/candidates/{candidate_id}', { params })),
      t('common.deleted'),
    );
    if (isDone) onClose();
  }

  if (candidate && isHiring)
    return (
      <StaffDialog
        person={{ ...splitName(candidate.name), phone_number: candidate.phone_number }}
        onAdded={(staff_id) =>
          send(api.PATCH('/candidates/{candidate_id}', { params, body: { staff_id } }))
        }
        onClose={() => setHiring(false)}
      />
    );
  return (
    <Dialog title={candidate?.name ?? t('candidate.new')} onClose={onClose}>
      {candidate && (
        <div className="dialog-actions">
          <a className="button button--small" href={`tel:${candidate.phone_number}`}>
            {t('candidate.call', { phone: formatPhone(candidate.phone_number) })}
          </a>
          {candidate.staff_id ? (
            <Link to={`/staff/${candidate.staff_id}`}>{t('candidate.worksHere')}</Link>
          ) : (
            canHire && (
              <Button size="small" icon={UserRoundCheck} onClick={() => setHiring(true)}>
                {t('candidate.hire')}
              </Button>
            )
          )}
          <Button size="small" variant="quiet" icon={Trash2} onClick={remove}>
            {t('action.delete')}
          </Button>
        </div>
      )}
      <FormBody
        form={form}
        action={candidate ? t('action.save') : t('action.add')}
        onCancel={onClose}
      >
        {candidate && (
          <ChoiceField
            form={form}
            name="stage"
            label={t('candidate.stage')}
            options={STAGES.map((value) => ({ value, label: t(`candidateStage.${value}`) }))}
          />
        )}
        <div className="form-row">
          <TextField form={form} name="name" label={t('candidate.name')} maxLength={150} />
          <PhoneField form={form} name="phone_number" label={t('common.phone')} />
        </div>
        <SelectField
          form={form}
          name="vacancy_id"
          label={t('vacancy.one')}
          options={open.map(({ id, title }) => ({ value: id, label: title }))}
          empty={t('vacancy.none')}
        />
        <div className="form-row">
          <TextField
            form={form}
            name="day"
            label={t('candidate.meeting')}
            type="date"
            isOptional
          />
          <TextField form={form} name="time" label={t('common.time')} type="time" isOptional />
        </div>
        <TextAreaField
          form={form}
          name="about"
          label={t('candidate.about')}
          rows={3}
          isOptional
        />
        <TextAreaField
          form={form}
          name="notes"
          label={t('candidate.notes')}
          rows={2}
          isOptional
        />
      </FormBody>
    </Dialog>
  );
}
