import { Eye } from 'lucide-react';
import { $api, api, type Schema } from '@/api/client';
import { send } from '@/api/query';
import { t } from '@/i18n';
import { Button } from '@/ui/button';
import { FormBody, TextAreaField, useForm } from '@/ui/form';
import { toast, useAction } from '@/ui/overlays';
import { Load, Sheet } from '@/ui/page';

type Template = Schema['ContractTemplateRead'];

export function ContractSettings() {
  const query = $api.useQuery('get', '/contract-template');
  return (
    <Sheet title={t('settings.contract')}>
      <Load query={query}>{(template) => <ContractForm template={template} />}</Load>
    </Sheet>
  );
}

function ContractForm({ template }: { template: Template }) {
  const { run, isBusy } = useAction();
  const form = useForm({ text: template.text }, async (body) => {
    await send(api.PUT('/contract-template', { body }));
    toast(t('common.saved'));
  });
  const { text } = form.values;

  async function show() {
    // Opened by the click itself: later the browser would take it for a pop-up.
    const tab = window.open('', '_blank');
    const isDone = await run(async () => {
      const { data, error } = await api.POST('/contract-template/preview', {
        body: { text },
        parseAs: 'blob',
      });
      if (error) throw error;
      const url = URL.createObjectURL(data as Blob);
      if (tab) tab.location.href = url;
      setTimeout(() => URL.revokeObjectURL(url), 60_000);
    });
    if (!isDone) tab?.close();
  }

  return (
    <div className="contract">
      <p className="muted">{t('contract.about')}</p>
      <FormBody form={form} action={t('action.save')}>
        <TextAreaField form={form} name="text" label={t('contract.text')} rows={22} />
        <div className="contract-words">
          <p className="muted">{t('contract.words')}</p>
          <dl>
            {template.words.map((word) => (
              <div key={word}>
                <dt>{`{${word}}`}</dt>
                <dd>{t(`contractWord.${word as 'student'}`)}</dd>
              </div>
            ))}
          </dl>
          <p className="muted">{t('contract.marks')}</p>
        </div>
        <div className="form-links">
          <Button icon={Eye} isBusy={isBusy} onClick={show}>
            {t('contract.preview')}
          </Button>
          {text !== template.usual_text && (
            <button
              type="button"
              className="link"
              onClick={() => form.set({ text: template.usual_text })}
            >
              {t('contract.usual')}
            </button>
          )}
        </div>
      </FormBody>
    </div>
  );
}
