import '@fontsource-variable/archivo/standard.css';
import '@fontsource-variable/archivo/standard-italic.css';
import '@fontsource-variable/golos-text';
import './styles/base.css';
import './styles/ui.css';
import './styles/layout.css';
import './styles/pages.css';
import './styles/landing.css';
import './styles/family.css';
import './styles/door.css';
import './styles/coins.css';
import './styles/overview.css';
import './styles/study.css';
import './styles/analytics.css';
import './styles/map.css';
import './styles/site.css';
import './styles/calls.css';
import './styles/assistant.css';
import './styles/open-api.css';
import './styles/chat.css';
import './styles/brand.css';
import './styles/instalments.css';
import './styles/offline.css';
import { QueryClientProvider } from '@tanstack/react-query';
import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { RouterProvider } from 'react-router';
import { loadBrand } from '@/api/brand';
import { queryClient } from '@/api/query';
import { loadLanguage } from '@/i18n';
import { watchInstall } from '@/offline/device';
import { forget } from '@/offline/memory';
import { Overlays } from '@/ui/overlays';

const root = document.getElementById('root');
if (!root) throw new Error('No #root in index.html');

forget('old');
watchInstall();
await Promise.all([loadLanguage(), loadBrand()]);
// The texts are in memory now, and the pages may use them while they load.
const { router } = await import('./router');

createRoot(root).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <RouterProvider router={router} />
      <Overlays />
    </QueryClientProvider>
  </StrictMode>,
);
