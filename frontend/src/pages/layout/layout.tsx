import { ChevronDown, Menu as MenuIcon } from 'lucide-react';
import { Fragment, Suspense, useEffect, useRef, useState } from 'react';
import { Navigate, NavLink, Outlet, ScrollRestoration, useLocation } from 'react-router';
import { paint } from '@/api/brand';
import { $api } from '@/api/client';
import { chooseBranch, useBranch, useBranches } from '@/api/lists';
import { MeContext, useCan, useMe, useSession } from '@/api/me';
import { t } from '@/i18n';
import { LiveCalls } from '@/pages/calls/live';
import { startDevice } from '@/offline/device';
import { ConnectionNotice } from '@/offline/notice';
import { launch } from '@/telegram';
import { Button } from '@/ui/button';
import { Dialog } from '@/ui/dialog';
import { Empty, Failure, Loading } from '@/ui/page';
import { stored } from '@/ui/storage';
import { Account } from './account';
import { Brand } from './brand';
import { groupsFor, isAt, PHONE_FIRST, type MenuGroup, type MenuItem } from './menu';

/** Everything behind the login. */
export function Layout() {
  const session = useSession();
  const here = useLocation();
  if (session.isPending) return <Loading />;
  if (session.error && !session.data)
    return <Failure error={session.error} onRetry={() => session.refetch()} />;
  if (!session.data && launch)
    return (
      <Empty text={t('telegram.ended')}>
        <Button onClick={() => location.assign('/tg')}>{t('telegram.again')}</Button>
      </Empty>
    );
  if (!session.data) {
    const from = here.pathname + here.search;
    return <Navigate to="/login" replace state={{ from }} />;
  }
  return (
    <MeContext value={session.data}>
      <Frame />
    </MeContext>
  );
}

function Frame() {
  const can = useCan();
  const me = useMe();
  const { centre, user } = me;
  useEffect(() => void startDevice(user.id), [user.id]);
  useEffect(() => {
    paint(centre.colour);
    return () => paint();
  }, [centre.colour]);
  const menu = useRef<HTMLElement>(null);
  const { pathname } = useLocation();
  useEffect(() => {
    // The menu scrolls by itself: the page on the screen must be seen in it.
    menu.current?.querySelector('[aria-current="page"]')?.scrollIntoView({ block: 'nearest' });
  }, [pathname]);
  const groups = groupsFor(
    ({ needs, without, isFor }) =>
      (!needs || can(needs)) && !(without && can(without)) && (!isFor || isFor(me)),
  );
  const items = groups.flatMap((group) => group.items);
  const onPhone = PHONE_FIRST.flatMap((to) => items.filter((item) => item.to === to)).slice(
    0,
    4,
  );

  return (
    <div className="frame">
      <aside className="sidebar">
        <NavLink to="/today" className="sidebar__logo">
          <Brand centre={centre} />
        </NavLink>
        <BranchChoice />
        <nav aria-label={t('menu.label')} ref={menu}>
          <Groups groups={groups} />
        </nav>
        <Account />
      </aside>
      <main className="content">
        <ConnectionNotice />
        <Suspense fallback={<Loading />}>
          <Outlet />
        </Suspense>
      </main>
      <LiveCalls />
      <PhoneMenu first={onPhone} groups={groups} />
      <ScrollRestoration />
    </div>
  );
}

/** What somebody has opened or closed stays so. Else only the group of this page is open. */
function Groups({ groups }: { groups: MenuGroup[] }) {
  const [chosen, setChosen] = useState(readChosen);
  const here = isAt(useLocation().pathname);
  return groups.map(({ id, text, items }) => {
    const links = items.map((item) => <MenuLink key={item.to} item={item} />);
    if (!text)
      return (
        <div key={id} className="menu-group">
          {links}
        </div>
      );
    const isHere = items.some(here);
    const isOpen = chosen[id] ?? isHere;
    const toggle = () => {
      const next = { ...chosen, [id]: !isOpen };
      setChosen(next);
      stored.set(CHOSEN, JSON.stringify(next));
    };
    return (
      <div key={id} className="menu-group">
        <button
          type="button"
          className={isHere && !isOpen ? 'menu-group__head active' : 'menu-group__head'}
          aria-expanded={isOpen}
          onClick={toggle}
        >
          {t(text)}
          <ChevronDown aria-hidden />
        </button>
        {isOpen && links}
      </div>
    );
  });
}

const CHOSEN = 'tizm.menu';

function readChosen(): Record<string, boolean> {
  try {
    const found: unknown = JSON.parse(stored.get(CHOSEN) ?? '');
    return typeof found === 'object' && found !== null ? { ...found } : {};
  } catch {
    return {};
  }
}

function MenuLink({ item, onClick }: { item: MenuItem; onClick?: () => void }) {
  const Icon = item.icon;
  return (
    <NavLink to={item.to} onClick={onClick}>
      <Icon aria-hidden />
      <span>{t(item.text)}</span>
      {item.to === '/chat' && <UnreadChats />}
    </NavLink>
  );
}

/** In how many chats somebody waits for an answer. */
function UnreadChats() {
  const { data } = $api.useQuery(
    'get',
    '/chats/unread',
    {},
    { refetchInterval: 20_000, staleTime: 5000, retry: false },
  );
  if (!data?.chats) return null;
  return (
    <span className="badge">
      <span className="visually-hidden">{t('chat.unread')} </span>
      {data.chats}
    </span>
  );
}

function PhoneMenu({ first, groups }: { first: MenuItem[]; groups: MenuGroup[] }) {
  const [isOpen, setOpen] = useState(false);
  const { centre } = useMe();
  const isBehind = !first.some(isAt(useLocation().pathname));
  return (
    <>
      <nav className="tabbar" aria-label={t('menu.label')}>
        {first.map((item) => (
          <MenuLink key={item.to} item={item} />
        ))}
        <button type="button" className={isBehind ? 'active' : ''} onClick={() => setOpen(true)}>
          <MenuIcon aria-hidden />
          <span>{t('menu.more')}</span>
          <UnreadChats />
        </button>
      </nav>
      {isOpen && (
        <Dialog title={<Brand centre={centre} />} onClose={() => setOpen(false)}>
          <BranchChoice />
          <nav className="phone-menu" aria-label={t('menu.label')}>
            {groups.map(({ id, text, items }) => (
              <Fragment key={id}>
                {text && <h3>{t(text)}</h3>}
                {items.map((item) => (
                  <MenuLink key={item.to} item={item} onClick={() => setOpen(false)} />
                ))}
              </Fragment>
            ))}
          </nav>
          <Account />
        </Dialog>
      )}
    </>
  );
}

function BranchChoice() {
  const branches = useBranches();
  const branch = useBranch();
  if (branches.length < 2) return null;
  return (
    <select
      className="branch-choice"
      aria-label={t('common.branch')}
      value={branch ?? ''}
      onChange={(event) => chooseBranch(event.target.value || null)}
    >
      <option value="">{t('common.allBranches')}</option>
      {branches.map(({ id, name }) => (
        <option key={id} value={id}>
          {name}
        </option>
      ))}
    </select>
  );
}
