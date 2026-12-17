import { $api, api, type Schema } from '@/api/client';
import { send } from '@/api/query';
import { t } from '@/i18n';
import { FormBody, useForm } from '@/ui/form';
import { ListEditor, type Row } from '@/ui/list-editor';
import { toast } from '@/ui/overlays';
import { Load, Sheet } from '@/ui/page';

type Stage = Row & { kind: Schema['LeadStageKind'] };
const KINDS: Stage['kind'][] = ['open', 'won', 'lost'];

export function StageSettings() {
  const query = $api.useQuery('get', '/lead-stages');
  return (
    <Sheet title={t('settings.stages')}>
      <Load query={query}>
        {(stages) => (
          // After saving new stages have ids: the form starts again with them.
          <StagesForm key={stages.map(({ id }) => id).join()} stages={stages} />
        )}
      </Load>
    </Sheet>
  );
}

function StagesForm({ stages }: { stages: Schema['StageRead'][] }) {
  const form = useForm({ stages: stages as Stage[] }, async (values) => {
    await send(
      api.PUT('/lead-stages', {
        body: { stages: values.stages.map(({ id, name, kind }) => ({ id, name, kind })) },
      }),
    );
    toast(t('common.saved'));
  });
  return (
    <FormBody form={form} action={t('action.save')}>
      <p className="muted">{t('stage.text')}</p>
      <ListEditor
        rows={form.values.stages}
        onChange={(next) => form.set({ stages: next })}
        makeRow={(name): Stage => ({ id: null, name, kind: 'open' })}
        itemLabel={t('lead.stage')}
        addLabel={t('stage.add')}
        maxLength={50}
        renderExtra={(row, change) => (
          // Leads have been counted by the kind of a stage: it does not change later.
          <select
            aria-label={t('stage.kind')}
            value={row.kind}
            disabled={row.id !== null}
            onChange={({ target }) => change({ kind: target.value as Stage['kind'] })}
          >
            {KINDS.map((kind) => (
              <option key={kind} value={kind}>
                {t(`stageKind.${kind}`)}
              </option>
            ))}
          </select>
        )}
      />
    </FormBody>
  );
}
