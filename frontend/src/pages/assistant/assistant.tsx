import { $api } from '@/api/client';
import { useCan } from '@/api/me';
import { t } from '@/i18n';
import { LinkButton } from '@/ui/button';
import { Empty, Load, Page, Segments, useFilters } from '@/ui/page';
import { Chat } from './chat';
import { Journal } from './journal';
import { Programs } from './programs';

export function AssistantPage() {
  const filters = useFilters();
  const can = useCan();
  const query = $api.useQuery('get', '/assistant');
  return (
    <Page title={t('assistant.title')}>
      <Load query={query}>
        {(state) => {
          if (!state.is_on)
            return (
              <Empty text={t('error.assistant_off')}>
                {can('settings.manage') && (
                  <LinkButton variant="primary" to="/settings?tab=assistant">
                    {t('menu.settings')}
                  </LinkButton>
                )}
              </Empty>
            );
          const tabs = [
            ...(state.has_chat ? [{ value: 'chat', label: t('assistant.chat') }] : []),
            { value: 'programs', label: t('assistant.programs') },
            ...(can('audit.read') ? [{ value: 'log', label: t('assistant.log') }] : []),
          ];
          const shown = tabs.find(({ value }) => value === filters.get('tab')) ?? tabs[0]!;
          return (
            <>
              <div className="filters">
                <Segments
                  label={t('assistant.title')}
                  value={shown.value}
                  options={tabs}
                  onChange={(tab) => filters.set({ tab, chat: null, staff: null })}
                />
              </div>
              {shown.value === 'chat' && <Chat state={state} />}
              {shown.value === 'programs' && <Programs address={state.address} />}
              {shown.value === 'log' && <Journal />}
            </>
          );
        }}
      </Load>
    </Page>
  );
}
