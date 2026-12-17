import type { ReactNode } from 'react';
import { createBrowserRouter, Link, Navigate, type RouteObject } from 'react-router';
import { brand } from '@/api/brand';
import { useCan, type Needs } from '@/api/me';
import { t } from '@/i18n';
import { Button } from '@/ui/button';
import { Empty, Loading, Page } from '@/ui/page';
import { IMPORT_NEEDS } from '@/pages/import/kinds';
import { Layout } from '@/pages/layout/layout';
import { LoginPage } from '@/pages/login/login';

function Only({ needs, children }: { needs: Needs; children: ReactNode }) {
  return useCan()(needs) ? children : <Empty text={t('page.forbidden')} />;
}

/** A page of its own file: it is loaded when it is opened for the first time. */
function page(
  path: string,
  load: () => Promise<() => ReactNode>,
  needs?: Needs,
): RouteObject {
  return {
    path,
    hydrateFallbackElement: <Loading />,
    errorElement: <Broken />,
    lazy: async () => {
      const Component = await load();
      return { element: needs ? <Only needs={needs}>{<Component />}</Only> : <Component /> };
    },
  };
}

function NotFound() {
  return (
    <Page title={t('page.notFound')}>
      <Empty text={t('page.notFoundText')}>
        <Link to="/today">{t('menu.dashboard')}</Link>
      </Empty>
    </Page>
  );
}

function Broken() {
  return (
    <Empty text={t('page.broken')}>
      <Button onClick={() => location.reload()}>{t('page.reload')}</Button>
    </Empty>
  );
}

/** Where the Mini App begins: a director looks at the month, the others at today. */
function Home() {
  return <Navigate to={useCan()('finance.read') ? '/overview' : '/today'} replace />;
}

const pages: RouteObject[] = [
  { path: '/home', element: <Home /> },
  page(
    '/overview',
    async () => (await import('@/pages/overview/overview')).OverviewPage,
    'finance.read',
  ),
  page('/today', async () => (await import('@/pages/today/today')).TodayPage),
  page('/leads', async () => (await import('@/pages/leads/leads')).LeadsPage, 'leads.read'),
  page('/leads/:id', async () => (await import('@/pages/leads/lead')).LeadPage, 'leads.read'),
  page('/analytics', async () => (await import('@/pages/analytics/analytics')).AnalyticsPage, [
    'finance.read',
    'students.read',
  ]),
  page(
    '/campaigns',
    async () => (await import('@/pages/campaigns/campaigns')).CampaignsPage,
    'leads.read',
  ),
  page('/tasks', async () => (await import('@/pages/leads/tasks')).TasksPage, 'leads.read'),
  page('/lessons', async () => (await import('@/pages/lessons/lessons')).LessonsPage, 'groups.read'),
  page('/lessons/:id', async () => (await import('@/pages/lessons/lesson')).LessonPage, 'groups.read'),
  page('/students', async () => (await import('@/pages/students/students')).StudentsPage, 'students.read'),
  page('/students/:id', async () => (await import('@/pages/students/student')).StudentPage, 'students.read'),
  page('/map', async () => (await import('@/pages/homes/map')).MapPage, [
    'students.manage',
    'locations.read',
  ]),
  page('/calls', async () => (await import('@/pages/calls/calls')).CallsPage, 'calls.read'),
  page('/chat', async () => (await import('@/pages/chat/chat')).ChatPage),
  page(
    '/assistant',
    async () => (await import('@/pages/assistant/assistant')).AssistantPage,
    'assistant.use',
  ),
  page('/site', async () => (await import('@/pages/site/site')).SitePage, 'site.manage'),
  page('/groups', async () => (await import('@/pages/groups/groups')).GroupsPage, 'groups.read'),
  page('/groups/:id', async () => (await import('@/pages/groups/group')).GroupPage, 'groups.read'),
  page(
    '/timetable',
    async () => (await import('@/pages/timetable/timetable')).TimetablePage,
    'groups.read',
  ),
  page(
    '/payments',
    async () => (await import('@/pages/payments/payments')).PaymentsPage,
    'payments.read',
  ),
  page(
    '/debtors',
    async () => (await import('@/pages/payments/debtors')).DebtorsPage,
    'payments.read',
  ),
  page(
    '/shop',
    async () => (await import('@/pages/coins/shop')).ShopPage,
    ['students.manage', 'settings.manage'],
  ),
  page(
    '/messages',
    async () => (await import('@/pages/messages/messages')).MessagesPage,
    ['students.manage', 'leads.read'],
  ),
  page('/exams/:id', async () => (await import('@/pages/study/exams')).ExamPage, 'groups.read'),
  page('/courses', async () => (await import('@/pages/courses/courses')).CoursesPage),
  page('/courses/:id', async () => (await import('@/pages/courses/course')).CoursePage),
  page('/staff', async () => (await import('@/pages/staff/staff-list')).StaffListPage, 'staff.read'),
  page('/staff/:id', async () => (await import('@/pages/staff/staff')).StaffPage, 'staff.read'),
  page('/hiring', async () => (await import('@/pages/hiring/hiring')).HiringPage, 'staff.manage'),
  page('/my-work', async () => (await import('@/pages/work/my-work')).MyWorkPage),
  page('/finance', async () => (await import('@/pages/finance/finance')).FinancePage, 'finance.read'),
  page('/pay', async () => (await import('@/pages/pay/month')).PayPage, 'payroll.read'),
  page('/pay/:id', async () => (await import('@/pages/pay/person')).PersonPayPage, 'payroll.read'),
  page('/my-pay', async () => (await import('@/pages/pay/person')).MyPayPage),
  page('/branches', async () => (await import('@/pages/branches/branches')).BranchesPage),
  page(
    '/import',
    async () => (await import('@/pages/import/import')).ImportPage,
    IMPORT_NEEDS,
  ),
  page(
    '/settings',
    async () => (await import('@/pages/settings/settings')).SettingsPage,
    'settings.manage',
  ),
];

export const router = createBrowserRouter([
  {
    path: '/',
    // It is about Tizm. At the address of a centre nobody has to read about us.
    lazy: async () =>
      brand()
        ? { element: <Navigate to="/login" replace /> }
        : { Component: (await import('@/pages/landing/landing')).LandingPage },
    hydrateFallbackElement: <Loading />,
  },
  { path: '/login', element: <LoginPage /> },
  page('/a/:code', async () => (await import('@/pages/apply/apply')).ApplyPage),
  page('/v/:code', async () => (await import('@/pages/hiring/form')).VacancyFormPage),
  page('/certificate/:id', async () => (await import('@/pages/study/certificates')).CertificatePage),
  page('/door/:key', async () => (await import('@/pages/door/door')).DoorPage),
  page('/connect', async () => (await import('@/pages/assistant/connect')).ConnectPage),
  page('/tg', async () => (await import('@/pages/family/telegram')).TelegramPage),
  page('/family/shop', async () => (await import('@/pages/family/shop')).FamilyShopPage),
  page('/family/study', async () => (await import('@/pages/family/study')).FamilyStudyPage),
  page('/family/home', async () => (await import('@/pages/family/home')).FamilyHomePage),
  page('/family', async () => (await import('@/pages/family/family')).FamilyPage),
  {
    element: <Layout />,
    errorElement: <Broken />,
    hydrateFallbackElement: <Loading />,
    children: [{ errorElement: <Broken />, children: pages }, { path: '*', element: <NotFound /> }],
  },
]);
