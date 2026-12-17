import { Copy, Pencil } from 'lucide-react';
import { useState } from 'react';
import { $api, api, type Schema } from '@/api/client';
import { send } from '@/api/query';
import { t, type Key } from '@/i18n';
import { Button } from '@/ui/button';
import { Dialog } from '@/ui/dialog';
import { CheckField, FormBody, orNull, TextField, useForm } from '@/ui/form';
import { toast } from '@/ui/overlays';
import { Chip, Load, Sheet } from '@/ui/page';

type Provider = Schema['ProviderRead'];
type Kind = Provider['kind'];
type Name = 'merchant_id' | 'service_id' | 'login';

/** What each of them gives in its contract. */
const NEEDED: Record<Kind, Name[]> = {
  payme: ['merchant_id'],
  click: ['merchant_id', 'service_id'],
  uzum: ['service_id', 'login'],
};
const KINDS = Object.keys(NEEDED) as Kind[];
const LABEL: Record<Name, Key> = {
  merchant_id: 'online.merchantId',
  service_id: 'online.serviceId',
  login: 'online.login',
};

export function PaymentSettings() {
  const [opened, setOpened] = useState<Kind | null>(null);
  const query = $api.useQuery('get', '/payment-providers');
  return (
    <Sheet title={t('settings.online')}>
      <p className="muted">{t('online.about')}</p>
      <Load query={query}>
        {(providers) => {
          const found = (kind: Kind) => providers.find((row) => row.kind === kind);
          return (
            <>
              <ul className="rules">
                {KINDS.map((kind) => (
                  <Row key={kind} kind={kind} provider={found(kind)} onOpen={() => setOpened(kind)} />
                ))}
              </ul>
              {opened && (
                <ProviderDialog
                  kind={opened}
                  provider={found(opened)}
                  onClose={() => setOpened(null)}
                />
              )}
            </>
          );
        }}
      </Load>
    </Sheet>
  );
}

function Row({
  kind,
  provider,
  onOpen,
}: {
  kind: Kind;
  provider?: Provider;
  onOpen: () => void;
}) {
  return (
    <li>
      <div>
        <h3>{t(`method.${kind}`)}</h3>
        {provider ? (
          <Address url={provider.callback_url} />
        ) : (
          <p className="muted">{t('online.notConnected')}</p>
        )}
      </div>
      <div className="rules__choices">
        {provider && (
          <Chip tone={provider.is_active ? 'good' : 'off'}>
            {t(provider.is_active ? 'online.on' : 'online.off')}
          </Chip>
        )}
        <Button size="small" icon={provider && Pencil} onClick={onOpen}>
          {t(provider ? 'action.edit' : 'online.connect')}
        </Button>
      </div>
    </li>
  );
}

function Address({ url }: { url: string }) {
  async function copy() {
    try {
      await navigator.clipboard.writeText(url);
      toast(t('online.copied'));
    } catch {
      toast(t('campaign.copyFailed'), true); // the browser has not allowed it
    }
  }
  return (
    <div className="address">
      <p className="muted">{t('online.address')}</p>
      <code>{url}</code>
      <Button size="small" icon={Copy} onClick={() => void copy()}>
        {t('online.copy')}
      </Button>
    </div>
  );
}

function ProviderDialog({
  kind,
  provider,
  onClose,
}: {
  kind: Kind;
  provider?: Provider;
  onClose: () => void;
}) {
  const names = NEEDED[kind];
  const form = useForm(
    {
      merchant_id: provider?.merchant_id ?? '',
      service_id: provider?.service_id ?? '',
      login: provider?.login ?? '',
      secret: '',
      ikpu: provider?.ikpu ?? '',
      package_code: provider?.package_code ?? '',
      vat_percent: String(provider?.vat_percent ?? 0),
      is_active: provider?.is_active ?? true,
    },
    async ({ secret, is_active, ...values }) => {
      const body = {
        ...Object.fromEntries(names.map((name) => [name, values[name]])),
        is_active,
        ...(kind === 'payme' && {
          ikpu: orNull(values.ikpu),
          package_code: orNull(values.package_code),
          vat_percent: Number(values.vat_percent),
        }),
      };
      if (provider) {
        const path = { provider_id: provider.id };
        await send(
          api.PATCH('/payment-providers/{provider_id}', {
            params: { path },
            body: { ...body, ...(secret && { secret }) },
          }),
        );
      } else {
        await send(api.POST('/payment-providers', { body: { ...body, kind, secret } }));
      }
      toast(t('common.saved'));
      onClose();
    },
  );
  return (
    <Dialog title={t(`method.${kind}`)} onClose={onClose}>
      <FormBody form={form} action={t(provider ? 'action.save' : 'online.connect')} onCancel={onClose}>
        {names.map((name, index) => (
          <TextField
            key={name}
            form={form}
            name={name}
            label={t(LABEL[name])}
            maxLength={64}
            autoComplete="off"
            autoFocus={index === 0}
          />
        ))}
        <TextField
          form={form}
          name="secret"
          type="password"
          label={t('online.secret')}
          hint={t(provider ? 'online.secretKept' : 'online.secretHint')}
          isOptional={Boolean(provider)}
          minLength={4}
          maxLength={200}
          autoComplete="new-password"
        />
        {kind === 'payme' && (
          <>
            <p className="muted">{t('online.receiptHint', { field: 'student' })}</p>
            <TextField
              form={form}
              name="ikpu"
              label={t('online.ikpu')}
              pattern="\d{17}"
              inputMode="numeric"
              isOptional
            />
            <div className="form-row">
              <TextField
                form={form}
                name="package_code"
                label={t('online.packageCode')}
                inputMode="numeric"
                isOptional={!form.values.ikpu}
              />
              <TextField
                form={form}
                name="vat_percent"
                label={t('online.vat')}
                type="number"
                min={0}
                max={100}
              />
            </div>
          </>
        )}
        <CheckField
          form={form}
          name="is_active"
          label={t('online.isActive')}
          hint={t('online.isActiveHint')}
        />
      </FormBody>
    </Dialog>
  );
}
