import { $api, api } from '@/api/client';
import { ME, queryClient, send } from '@/api/query';
import { t } from '@/i18n';
import { Button, LinkButton } from '@/ui/button';
import { ask, useAction } from '@/ui/overlays';
import { Load, Sheet } from '@/ui/page';

/** The centre decides whether an AI may read its data at all. */
export function AssistantSettings() {
  const query = $api.useQuery('get', '/centre/settings');
  const { run, isBusy } = useAction();

  async function set(uses_assistant: boolean) {
    const isSure = await ask(
      uses_assistant
        ? {
            title: t('assistant.onSure'),
            text: t('assistant.onText'),
            action: t('assistant.switchOn'),
          }
        : {
            title: t('assistant.offSure'),
            text: t('assistant.offText'),
            action: t('assistant.switchOff'),
            isDangerous: true,
          },
    );
    if (!isSure) return;
    const isDone = await run(
      () => send(api.PATCH('/centre/settings', { body: { uses_assistant } })),
      t(uses_assistant ? 'assistant.switchedOn' : 'assistant.switchedOff'),
    );
    if (isDone) await queryClient.invalidateQueries({ queryKey: ME }); // the menu
  }

  return (
    <Load query={query}>
      {({ uses_assistant: isOn }) => (
        <Sheet
          title={t('assistant.title')}
          actions={
            isOn && (
              <LinkButton size="small" to="/assistant">
                {t('assistant.open')}
              </LinkButton>
            )
          }
        >
          <div className="assistant-settings">
            <p>{t('assistant.about')}</p>
            <dl>
              <div>
                <dt>{t('assistant.goes')}</dt>
                <dd>{t('assistant.goesText')}</dd>
              </div>
              <div>
                <dt>{t('assistant.stays')}</dt>
                <dd>{t('assistant.staysText')}</dd>
              </div>
              <div>
                <dt>{t('assistant.who')}</dt>
                <dd>{t('assistant.whoText')}</dd>
              </div>
            </dl>
            <Button
              variant={isOn ? 'plain' : 'primary'}
              isBusy={isBusy}
              onClick={() => void set(!isOn)}
            >
              {t(isOn ? 'assistant.switchOff' : 'assistant.switchOn')}
            </Button>
          </div>
        </Sheet>
      )}
    </Load>
  );
}
