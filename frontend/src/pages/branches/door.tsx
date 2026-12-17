import { Copy, ExternalLink } from 'lucide-react';
import { $api, api } from '@/api/client';
import { send } from '@/api/query';
import { t } from '@/i18n';
import { Button } from '@/ui/button';
import { Dialog } from '@/ui/dialog';
import { ask, toast, useAction } from '@/ui/overlays';
import { Load } from '@/ui/page';

/** The link for the tablet at the entrance of a branch. */
export function DoorDialog({
  branch,
  onClose,
}: {
  branch: { id: string; name: string };
  onClose: () => void;
}) {
  const { run, isBusy } = useAction();
  const params = { path: { branch_id: branch.id } };
  const query = $api.useQuery('get', '/branches/{branch_id}/door', { params });

  async function copy(link: string) {
    try {
      await navigator.clipboard.writeText(link);
      toast(t('campaign.copied'));
    } catch {
      toast(t('campaign.copyFailed'), true); // the browser has not allowed it
    }
  }

  async function renew() {
    const isSure = await ask({
      title: t('door.renewSure'),
      text: t('door.renewText'),
      action: t('door.renew'),
    });
    if (isSure)
      await run(() => send(api.POST('/branches/{branch_id}/door', { params })), t('door.renewed'));
  }

  return (
    <Dialog title={`${t('door.title')}: ${branch.name}`} onClose={onClose}>
      <Load query={query}>
        {({ link }) => (
          <div className="contract">
            <p className="muted">{t('door.about')}</p>
            {link ? (
              <>
                <div className="address">
                  <code>{link}</code>
                </div>
                <div className="form-links">
                  <a
                    className="button button--primary"
                    href={link}
                    target="_blank"
                    rel="noreferrer"
                  >
                    <ExternalLink aria-hidden />
                    {t('door.show')}
                  </a>
                  <Button icon={Copy} onClick={() => void copy(link)}>
                    {t('invite.copy')}
                  </Button>
                </div>
                <div className="form-links">
                  <button type="button" className="link" onClick={renew}>
                    {t('door.renew')}
                  </button>
                  <button
                    type="button"
                    className="link"
                    onClick={() =>
                      run(
                        () => send(api.DELETE('/branches/{branch_id}/door', { params })),
                        t('door.turnedOff'),
                      )
                    }
                  >
                    {t('door.turnOff')}
                  </button>
                </div>
              </>
            ) : (
              <div>
                <Button
                  variant="primary"
                  isBusy={isBusy}
                  onClick={() =>
                    run(
                      () => send(api.POST('/branches/{branch_id}/door', { params })),
                      t('door.turnedOn'),
                    )
                  }
                >
                  {t('door.turnOn')}
                </Button>
              </div>
            )}
          </div>
        )}
      </Load>
    </Dialog>
  );
}
