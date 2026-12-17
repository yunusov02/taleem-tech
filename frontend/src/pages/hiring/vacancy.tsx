import { Pencil, Trash2 } from 'lucide-react';
import { useState } from 'react';
import { api, type Schema } from '@/api/client';
import { useBranches } from '@/api/lists';
import { useMe } from '@/api/me';
import { send } from '@/api/query';
import { t } from '@/i18n';
import { Button, LinkButton } from '@/ui/button';
import { Dialog } from '@/ui/dialog';
import {
  FormBody,
  orNull,
  SelectField,
  TextAreaField,
  TextField,
  toOptions,
  useForm,
} from '@/ui/form';
import { LinkLine } from '@/ui/link-line';
import { ask, toast, useAction } from '@/ui/overlays';
import { Facts } from '@/ui/page';

type Vacancy = Schema['VacancyRead'];

export function VacancyForm({
  vacancy,
  onClose,
  onSaved,
}: {
  vacancy?: Vacancy;
  onClose: () => void;
  onSaved: (id: string) => void;
}) {
  const branches = useBranches();
  const isEverywhere = useMe().branch_ids === null;
  const form = useForm(
    {
      title: vacancy?.title ?? '',
      branch_id: vacancy?.branch?.id ?? (isEverywhere ? '' : (branches[0]?.id ?? '')),
      pay: vacancy?.pay ?? '',
      description: vacancy?.description ?? '',
    },
    async ({ title, ...values }) => {
      const body = {
        title,
        branch_id: orNull(values.branch_id),
        pay: orNull(values.pay),
        description: orNull(values.description),
      };
      const saved = await send(
        vacancy
          ? api.PATCH('/vacancies/{vacancy_id}', {
              params: { path: { vacancy_id: vacancy.id } },
              body,
            })
          : api.POST('/vacancies', { body }),
      );
      toast(t(vacancy ? 'common.saved' : 'vacancy.added'));
      onSaved(saved.id);
    },
  );
  return (
    <Dialog title={vacancy ? t('action.edit') : t('vacancy.new')} onClose={onClose}>
      <FormBody
        form={form}
        action={vacancy ? t('action.save') : t('action.add')}
        onCancel={onClose}
      >
        <TextField
          form={form}
          name="title"
          label={t('vacancy.title')}
          hint={t('vacancy.titleHint')}
          minLength={2}
          maxLength={150}
          autoFocus
        />
        <div className="form-row">
          {branches.length > 1 && (
            <SelectField
              form={form}
              name="branch_id"
              label={t('common.branch')}
              options={toOptions(branches)}
              empty={isEverywhere ? t('common.allBranches') : undefined}
            />
          )}
          <TextField
            form={form}
            name="pay"
            label={t('vacancy.pay')}
            hint={t('vacancy.payHint')}
            maxLength={100}
            isOptional
          />
        </div>
        <TextAreaField
          form={form}
          name="description"
          label={t('vacancy.description')}
          hint={t('vacancy.descriptionHint')}
          rows={6}
          isOptional
        />
      </FormBody>
    </Dialog>
  );
}

/** Its link, how many have answered, and closing it. */
export function VacancyDialog({ vacancy, onClose }: { vacancy: Vacancy; onClose: () => void }) {
  const [isEditing, setEditing] = useState(false);
  const { run, isBusy } = useAction();
  const params = { path: { vacancy_id: vacancy.id } };
  const { is_open: isOpen } = vacancy;

  async function remove() {
    const isSure = await ask({
      title: t('common.deleteSure', { name: vacancy.title }),
      text: t('vacancy.deleteText'),
      action: t('action.delete'),
      isDangerous: true,
    });
    if (!isSure) return;
    const isDone = await run(
      () => send(api.DELETE('/vacancies/{vacancy_id}', { params })),
      t('common.deleted'),
    );
    if (isDone) onClose();
  }

  if (isEditing)
    return (
      <VacancyForm
        vacancy={vacancy}
        onClose={() => setEditing(false)}
        onSaved={() => setEditing(false)}
      />
    );
  return (
    <Dialog title={vacancy.title} onClose={onClose}>
      {isOpen ? (
        <>
          <p>{t('vacancy.linkText')}</p>
          <LinkLine label={t('vacancy.link')} link={vacancy.link} />
        </>
      ) : (
        <p>{t('vacancy.closedHere')}</p>
      )}
      <div className="facts-in-two">
        <Facts
          rows={[
            [t('common.branch'), vacancy.branch?.name ?? t('common.allBranches')],
            [t('vacancy.pay'), vacancy.pay],
            [t('candidate.all'), t('vacancy.count', { count: vacancy.candidates })],
          ]}
        />
      </div>
      {vacancy.description && <p className="long-text">{vacancy.description}</p>}
      <div className="form-actions">
        <Button variant="quiet" icon={Trash2} onClick={remove}>
          {t('action.delete')}
        </Button>
        <Button icon={Pencil} onClick={() => setEditing(true)}>
          {t('action.edit')}
        </Button>
        <Button
          isBusy={isBusy}
          onClick={() =>
            run(
              () =>
                send(
                  api.PATCH('/vacancies/{vacancy_id}', { params, body: { is_open: !isOpen } }),
                ),
              t(isOpen ? 'vacancy.closeDone' : 'vacancy.openDone'),
            )
          }
        >
          {t(isOpen ? 'vacancy.close' : 'vacancy.reopen')}
        </Button>
        {vacancy.candidates > 0 && (
          <LinkButton to={`/hiring?vacancy=${vacancy.id}`} variant="primary">
            {t('vacancy.showCandidates')}
          </LinkButton>
        )}
      </div>
    </Dialog>
  );
}
