import { useQuery } from '@tanstack/react-query';
import { Bell, BellOff, Download } from 'lucide-react';
import { api } from '@/api/client';
import { useMe } from '@/api/me';
import { t } from '@/i18n';
import { launch } from '@/telegram';
import { Button } from '@/ui/button';
import { toast, useAction } from '@/ui/overlays';
import {
  canNotify,
  install,
  installEvent,
  isApple,
  isInstalled,
  notify,
  stopNotifying,
  subscriptionHere,
} from './device';

/** In the account menu: Tizm on this phone or computer. */
export function DeviceSettings() {
  const canInstall = installEvent.use() !== null;
  const needsHands = isApple && !isInstalled && !launch; // Safari has no button for it
  return (
    <>
      {needsHands && <p className="muted">{t('device.apple')}</p>}
      {(canInstall || canNotify) && (
        <div className="form-actions">
          {canInstall && (
            <Button icon={Download} onClick={() => void install()}>
              {t('device.install')}
            </Button>
          )}
          {canNotify && <Notifications />}
        </div>
      )}
    </>
  );
}

function Notifications() {
  const { user } = useMe();
  const { run, isBusy } = useAction();
  const query = useQuery({
    queryKey: ['push'],
    queryFn: async () => ({
      key: (await api.GET('/push-devices')).data?.key ?? null,
      isOn: (await subscriptionHere()) !== null,
    }),
  });
  if (!query.data?.key) return null;
  const { key, isOn } = query.data;

  if (isOn)
    return (
      <Button
        icon={BellOff}
        isBusy={isBusy}
        onClick={() => run(stopNotifying, t('device.notifyOffDone'))}
      >
        {t('device.notifyOff')}
      </Button>
    );
  return (
    <Button
      icon={Bell}
      isBusy={isBusy}
      onClick={() =>
        run(async () => {
          const answer = await notify(key, user.id);
          toast(t(`device.notify.${answer}`), answer !== 'done');
        })
      }
    >
      {t('device.notify')}
    </Button>
  );
}
