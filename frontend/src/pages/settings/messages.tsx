import { useState } from 'react';
import { $api, api, type Schema } from '@/api/client';
import { send } from '@/api/query';
import { t } from '@/i18n';
import { Button } from '@/ui/button';
import { Dialog } from '@/ui/dialog';
import { FormBody, orNull, TextAreaField, useForm } from '@/ui/form';
import { toast, useAction } from '@/ui/overlays';
import { Load, Sheet } from '@/ui/page';
import { FOR_STAFF, KINDS } from '@/pages/messages/messages';

type Rule = Schema['RuleRead'];
type Rules = Schema['RulesRead'];

export function MessageSettings() {
  const query = $api.useQuery('get', '/message-rules');
  return (
    <Sheet title={t('settings.messages')}>
      <Load query={query}>{(data) => <RuleList data={data} />}</Load>
    </Sheet>
  );
}

function save(rule: Rule, changes: Partial<Rule>) {
  const { kind, is_enabled, use_sms, text } = { ...rule, ...changes };
  return send(api.PUT('/message-rules', { body: { rules: [{ kind, is_enabled, use_sms, text }] } }));
}

function RuleList({ data }: { data: Rules }) {
  const { run, isBusy } = useAction();
  const [opened, setOpened] = useState<Rule | null>(null);
  const { telegram_bot: bot, has_sms: hasSms } = data;
  const rules = KINDS.flatMap((kind) => data.rules.filter((rule) => rule.kind === kind));

  return (
    <>
      {bot || hasSms ? (
        <p className="muted">
          {bot && t('messages.bot', { bot })} {!hasSms && t('messages.noSms')}
        </p>
      ) : (
        <div className="notice">
          <strong>{t('messages.notConnected')}</strong>
          <p>{t('messages.notConnectedText')}</p>
        </div>
      )}
      <ul className="rules">
        {rules.map((rule) => (
          <li key={rule.kind}>
            <div>
              <h3>{t(`messageKind.${rule.kind}`)}</h3>
              <p className="muted">{t(`messageWhen.${rule.kind}`)}</p>
            </div>
            <div className="rules__choices">
              <Switch
                label={t('messages.isOn')}
                of={t(`messageKind.${rule.kind}`)}
                isOn={rule.is_enabled}
                isBusy={isBusy}
                onChange={(is_enabled) => run(() => save(rule, { is_enabled }), t('common.saved'))}
              />
              {rule.is_enabled && hasSms && !FOR_STAFF.includes(rule.kind) && (
                <Switch
                  label={t('messages.useSms')}
                  of={t(`messageKind.${rule.kind}`)}
                  isOn={rule.use_sms}
                  isBusy={isBusy}
                  onChange={(use_sms) => run(() => save(rule, { use_sms }), t('common.saved'))}
                />
              )}
              {rule.is_enabled && rule.kind !== 'daily_report' && (
                <Button size="small" onClick={() => setOpened(rule)}>
                  {t('messages.editText')}
                </Button>
              )}
            </div>
          </li>
        ))}
      </ul>
      {opened && <TextDialog rule={opened} onClose={() => setOpened(null)} />}
    </>
  );
}

function Switch({
  label,
  of,
  isOn,
  isBusy,
  onChange,
}: {
  label: string;
  of: string;
  isOn: boolean;
  isBusy: boolean;
  onChange: (isOn: boolean) => void;
}) {
  return (
    <label className="rules__switch">
      <input
        type="checkbox"
        aria-label={`${of}: ${label}`}
        checked={isOn}
        disabled={isBusy}
        onChange={(event) => onChange(event.target.checked)}
      />
      {label}
    </label>
  );
}

const SAMPLES: Record<string, () => string> = {
  student: () => t('messages.sampleStudent'),
  name: () => t('messages.sampleName'),
  group: () => t('messages.sampleGroup'),
  amount: () => '600 000',
  day: () => '16-dekabr',
  time: () => '15:00',
};

function TextDialog({ rule, onClose }: { rule: Rule; onClose: () => void }) {
  const centre = $api.useQuery('get', '/centre').data?.name ?? '';
  const form = useForm({ text: rule.text ?? rule.default_text }, async ({ text }) => {
    await save(rule, { text: orNull(text) });
    toast(t('common.saved'));
    onClose();
  });
  const example = form.values.text.replace(/\{(\w*)\}/g, (place, word: string) =>
    word === 'centre' ? centre : (SAMPLES[word]?.() ?? place),
  );
  return (
    <Dialog title={t(`messageKind.${rule.kind}`)} onClose={onClose}>
      <FormBody form={form} action={t('action.save')} onCancel={onClose}>
        <TextAreaField
          form={form}
          name="text"
          label={t('messages.text')}
          rows={4}
          hint={t('messages.words', { words: rule.words.map((word) => `{${word}}`).join(' ') })}
        />
        <div>
          <p className="muted">{t('messages.example')}</p>
          <p className="message-text">{example}</p>
        </div>
        {form.values.text !== rule.default_text && (
          <button
            type="button"
            className="link"
            onClick={() => form.set({ text: rule.default_text })}
          >
            {t('messages.usual')}
          </button>
        )}
      </FormBody>
    </Dialog>
  );
}
