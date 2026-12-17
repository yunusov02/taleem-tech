import { ArrowLeft, MapPin } from 'lucide-react';
import { useState } from 'react';
import { Link, Navigate } from 'react-router';
import { $api, api, type Schema } from '@/api/client';
import { send } from '@/api/query';
import { useTelegram } from '@/api/telegram';
import { t } from '@/i18n';
import { formatDate } from '@/i18n/format';
import { launch } from '@/telegram';
import { Button, LinkButton } from '@/ui/button';
import { CheckField, FormBody, useForm } from '@/ui/form';
import { ask, toast, useAction } from '@/ui/overlays';
import { Load, Sheet, useFilters } from '@/ui/page';
import { LocateButton, PlaceMap } from '@/ui/place-field';
import { placeOf, type Place } from '@/ui/place';
import { FamilyFrame } from './frame';

type Home = Schema['FamilyHome'];

export function HomeCard({ studentId }: { studentId: string }) {
  return (
    <Sheet title={t('home.title')}>
      <p className="family__invite">{t('home.familyShort')}</p>
      <LinkButton icon={MapPin} to={`/family/home?student=${studentId}`}>
        {t('home.open')}
      </LinkButton>
    </Sheet>
  );
}

/** Where the student lives: sent by a parent, and taken back by them at any time. */
export function FamilyHomePage() {
  const id = useFilters().get('student');
  const signedIn = useTelegram();
  const query = $api.useQuery(
    'get',
    '/family/students/{student_id}/home',
    { params: { path: { student_id: id } } },
    { enabled: signedIn.isSuccess && Boolean(id) },
  );
  if (!launch || !id || (signedIn.data && !signedIn.data.family))
    return <Navigate to="/tg" replace />;
  return (
    <FamilyFrame>
      <Link className="family__back" to={`/family?student=${id}`}>
        <ArrowLeft aria-hidden />
        {t('action.back')}
      </Link>
      <h1>{t('home.title')}</h1>
      <Load query={signedIn}>
        {() => (
          <Load query={query}>
            {(home) => (
              <Sheet>
                <div className="family-home">
                  <p>{t('home.why')}</p>
                  {placeOf(home) ? (
                    <Sent studentId={id} home={home} />
                  ) : home.can_agree ? (
                    <Sending studentId={id} home={home} />
                  ) : (
                    <p>{t('home.onlyParent')}</p>
                  )}
                </div>
              </Sheet>
            )}
          </Load>
        )}
      </Load>
    </FamilyFrame>
  );
}

function signOf({ branch }: Home) {
  const place = placeOf(branch);
  return place ? { ...place, id: branch.id, name: branch.name } : undefined;
}

function Sent({ studentId, home }: { studentId: string; home: Home }) {
  const { run, isBusy } = useAction();
  const [place] = useState(() => placeOf(home));

  async function forget() {
    const isSure = await ask({
      title: t('home.forgetSure'),
      text: t('home.forgetText'),
      action: t('home.forget'),
      isDangerous: true,
    });
    const params = { path: { student_id: studentId } };
    if (isSure)
      await run(
        () => send(api.DELETE('/family/students/{student_id}/home', { params })),
        t('home.forgotten'),
      );
  }

  return (
    <>
      <p>
        <strong>
          {t('home.sentBy', {
            name: home.agreed_by ?? '',
            day: home.agreed_at ? formatDate(home.agreed_at) : '',
          })}
        </strong>
      </p>
      <PlaceMap place={place} branch={signOf(home)} />
      <Button variant="danger" isBusy={isBusy} onClick={forget}>
        {t('home.forget')}
      </Button>
    </>
  );
}

function Sending({ studentId, home }: { studentId: string; home: Home }) {
  const [place, setPlace] = useState<Place | null>(null);
  const [sign] = useState(() => signOf(home));
  const form = useForm({ has_agreed: false }, async () => {
    if (!place) throw new Error(t('place.choose'));
    await send(
      api.PUT('/family/students/{student_id}/home', {
        params: { path: { student_id: studentId } },
        body: { ...place, has_agreed: true },
      }),
    );
    toast(t('home.sent'));
  });
  return (
    <>
      <p>{t('home.how')}</p>
      <LocateButton onFound={setPlace} />
      <PlaceMap place={place} around={sign ?? null} branch={sign} onChange={setPlace} />
      <FormBody form={form} action={t('home.send')}>
        <CheckField
          form={form}
          name="has_agreed"
          label={t('home.agree')}
          hint={t('home.agreeHint')}
          isRequired
        />
      </FormBody>
    </>
  );
}
