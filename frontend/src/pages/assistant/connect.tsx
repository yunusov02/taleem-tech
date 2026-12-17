import { CircleCheck, ShieldCheck, TriangleAlert } from 'lucide-react';
import { useEffect, useState } from 'react';
import { Navigate, useLocation, useSearchParams } from 'react-router';
import { pageTitle } from '@/api/brand';
import { $api, api, type Schema } from '@/api/client';
import { useSession, type Me } from '@/api/me';
import { send } from '@/api/query';
import { t } from '@/i18n';
import { Button } from '@/ui/button';
import { Logo } from '@/ui/logo';
import { useAction } from '@/ui/overlays';
import { Failure, Load, Loading } from '@/ui/page';

type Asked = Schema['ConnectInput'];

/** A program on the same computer listens there for the answer. */
const isHere = (site: string) => ['localhost', '127.0.0.1', '::1', '[::1]'].includes(site);

/** A program has sent the person here: may it read Tizm in their name (OAuth)? */
export function ConnectPage() {
  const session = useSession();
  const here = useLocation();
  const [params] = useSearchParams();
  useEffect(() => {
    document.title = pageTitle(t('connect.title'));
  }, []);

  if (session.isPending) return <Loading />;
  if (session.error && !session.data)
    return <Failure error={session.error} onRetry={() => session.refetch()} />;
  if (!session.data)
    return <Navigate to="/login" replace state={{ from: here.pathname + here.search }} />;

  const given = (name: string) => params.get(name) ?? undefined;
  // The server looks at every one of them.
  const asked = {
    client_id: given('client_id'),
    redirect_uri: given('redirect_uri'),
    code_challenge: given('code_challenge'),
    code_challenge_method: given('code_challenge_method'),
    response_type: given('response_type'),
    state: given('state'),
    resource: given('resource'),
  } as Asked;
  return (
    <div className="login connect">
      <header className="login__head">
        <Logo />
      </header>
      <main className="login__sheet connect__sheet">
        <Question me={session.data} asked={asked} />
      </main>
    </div>
  );
}

function Question({ me, asked }: { me: Me; asked: Asked }) {
  const query = $api.useQuery(
    'post',
    '/assistant/connections/check',
    { body: asked },
    { retry: false, refetchOnWindowFocus: false, staleTime: Infinity },
  );
  const [sentTo, setSentTo] = useState<{ address: string; isAllowed: boolean } | null>(null);
  const { run, isBusy } = useAction();

  const answer = (is_allowed: boolean) =>
    run(async () => {
      const { address } = await send(
        api.POST('/assistant/connections', { body: { ...asked, is_allowed } }),
      );
      setSentTo({ address, isAllowed: is_allowed });
      location.assign(address);
    });

  if (sentTo)
    return (
      <div className="connect__done" role="status">
        {sentTo.isAllowed && <CircleCheck aria-hidden />}
        <h1>{t(sentTo.isAllowed ? 'connect.done' : 'connect.refused')}</h1>
        <p>
          {t('connect.goBack')} <a href={sentTo.address}>{t('connect.open')}</a>
        </p>
      </div>
    );
  return (
    <Load query={query}>
      {(program) => (
        <>
          <h1>{t('connect.ask', { name: program.name })}</h1>
          <p
            className={
              program.is_proven ? 'connect__proof' : 'connect__proof connect__proof--no'
            }
          >
            {program.is_proven ? <ShieldCheck aria-hidden /> : <TriangleAlert aria-hidden />}
            <span>
              {program.is_proven
                ? t('connect.proven', { site: program.site })
                : isHere(program.sends_to)
                  ? t('connect.notProvenHere')
                  : t('connect.notProven', { site: program.sends_to })}
            </span>
          </p>
          <dl className="connect__facts">
            <div>
              <dt>{t('connect.as')}</dt>
              <dd>
                {me.user.first_name} {me.user.last_name},{' '}
                {me.roles.map(({ name }) => name).join(', ')}
              </dd>
            </div>
            <div>
              <dt>{t('connect.centre')}</dt>
              <dd>{me.centre.name}</dd>
            </div>
            <div>
              <dt>{t('connect.may')}</dt>
              <dd>{t('connect.mayText')}</dd>
            </div>
            <div>
              <dt>{t('connect.mayNot')}</dt>
              <dd>{t('connect.mayNotText')}</dd>
            </div>
          </dl>
          <p className="muted">{t('connect.stop')}</p>
          <div className="form-actions">
            <Button variant="primary" isBusy={isBusy} onClick={() => void answer(true)}>
              {t('connect.allow')}
            </Button>
            <Button disabled={isBusy} onClick={() => void answer(false)}>
              {t('connect.refuse')}
            </Button>
          </div>
        </>
      )}
    </Load>
  );
}
