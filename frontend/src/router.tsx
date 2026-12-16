import { createBrowserRouter, Link, Navigate } from 'react-router';
import { t } from '@/i18n';
import { Button } from '@/ui/button';
import { Empty, Page } from '@/ui/page';
import { Layout } from '@/pages/layout/layout';
import { LoginPage } from '@/pages/login/login';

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

export const router = createBrowserRouter([
  { path: '/', element: <Navigate to="/today" replace /> },
  { path: '/login', element: <LoginPage /> },
  {
    element: <Layout />,
    errorElement: <Broken />,
    children: [{ path: '*', element: <NotFound /> }],
  },
]);
