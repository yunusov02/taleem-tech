import type { ComponentType } from 'react';
import { useCan, type Permission } from '@/api/me';
import { t, type Key } from '@/i18n';
import { Page, Segments, useFilters } from '@/ui/page';
import { AssistantSettings } from './assistant';
import { CentreSettings } from './centre';
import { ContractSettings } from './contract';
import { DiscountSettings } from './discounts';
import { FieldSettings } from './fields';
import { HolidaySettings } from './holidays';
import { ChangeLog } from './log';
import { MessageSettings } from './messages';
import { OpenApiSettings } from './open-api';
import { PaymentSettings } from './payments';
import { RoleSettings } from './roles';
import { StageSettings } from './stages';
import { TelephoneSettings } from './telephone';

type Tab = { value: string; text: Key; needs: Permission; View: ComponentType };

const TABS: Tab[] = [
  { value: 'centre', text: 'settings.centre', needs: 'settings.manage', View: CentreSettings },
  { value: 'messages', text: 'settings.messages', needs: 'settings.manage', View: MessageSettings },
  { value: 'online', text: 'settings.online', needs: 'settings.manage', View: PaymentSettings },
  { value: 'telephone', text: 'settings.telephone', needs: 'settings.manage', View: TelephoneSettings },
  { value: 'assistant', text: 'assistant.title', needs: 'settings.manage', View: AssistantSettings },
  { value: 'api', text: 'settings.openApi', needs: 'settings.manage', View: OpenApiSettings },
  { value: 'discounts', text: 'settings.discounts', needs: 'prices.manage', View: DiscountSettings },
  { value: 'contract', text: 'settings.contract', needs: 'settings.manage', View: ContractSettings },
  { value: 'holidays', text: 'settings.holidays', needs: 'settings.manage', View: HolidaySettings },
  { value: 'stages', text: 'settings.stages', needs: 'settings.manage', View: StageSettings },
  { value: 'fields', text: 'settings.fields', needs: 'settings.manage', View: FieldSettings },
  { value: 'log', text: 'settings.log', needs: 'audit.read', View: ChangeLog },
  { value: 'roles', text: 'settings.roles', needs: 'roles.manage', View: RoleSettings },
];

export function SettingsPage() {
  const filters = useFilters();
  const can = useCan();
  const tabs = TABS.filter(({ needs }) => can(needs));
  const shown = tabs.find(({ value }) => value === filters.get('tab')) ?? tabs[0];
  return (
    <Page title={t('menu.settings')}>
      <div className="filters">
        <Segments
          label={t('menu.settings')}
          value={shown?.value ?? ''}
          options={tabs.map(({ value, text }) => ({ value, label: t(text) }))}
          onChange={(tab) => 
            filters.set({ tab, staff: null, entity: null, from: null, to: null })
          }
        />
      </div>
      {shown && <shown.View />}
    </Page>
  );
}
