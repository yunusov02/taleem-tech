import {
  Banknote,
  BotMessageSquare,
  BriefcaseBusiness,
  BookOpen,
  Building2,
  CalendarDays,
  ChartColumn,
  ChartSpline,
  Wallet,
  ClipboardCheck,
  FileUp,
  Filter,
  Gauge,
  Gift,
  Globe,
  House,
  ListTodo,
  MapPinned,
  Megaphone,
  MessageSquareText,
  MessagesSquare,
  PhoneCall,
  Settings,
  TriangleAlert,
  UserRound,
  UserRoundSearch,
  UsersRound,
  IdCard,
  type LucideIcon,
} from 'lucide-react';
import type { Me, Needs } from '@/api/me';
import type { Key } from '@/i18n';
import { IMPORT_NEEDS } from '@/pages/import/kinds';

export type MenuItem = {
  to: string;
  text: Key;
  icon: LucideIcon;
  /** Without it everybody sees the item. */
  needs?: Needs;
  /** Not for those who have something better. */
  without?: Needs;
  isFor?: (me: Me) => boolean;
};

export type MenuGroup = {
  id: string;
  /** Without it the items stand on their own: they are always in sight. */
  text?: Key;
  items: MenuItem[];
};

export const MENU: MenuGroup[] = [
  {
    id: 'first',
    items: [
      { to: '/today', text: 'menu.dashboard', icon: House },
      { to: '/chat', text: 'menu.chat', icon: MessagesSquare },
    ],
  },
  {
    id: 'crm',
    text: 'menu.crm',
    items: [
      { to: '/leads', text: 'menu.leads', icon: Filter, needs: 'leads.read' },
      { to: '/tasks', text: 'menu.tasks', icon: ListTodo, needs: 'leads.read' },
      {
        to: '/calls',
        text: 'menu.calls',
        icon: PhoneCall,
        needs: 'calls.read',
        isFor: ({ centre }) => centre.has_phone_line,
      },
      {
        to: '/messages',
        text: 'menu.messages',
        icon: MessageSquareText,
        needs: ['students.manage', 'leads.read'],
      },
      { to: '/campaigns', text: 'menu.campaigns', icon: Megaphone, needs: 'leads.read' },
      { to: '/site', text: 'menu.site', icon: Globe, needs: 'site.manage' },
    ],
  },
  {
    id: 'study',
    text: 'menu.study',
    items: [
      { to: '/students', text: 'menu.students', icon: UserRound, needs: 'students.read' },
      { to: '/groups', text: 'menu.groups', icon: UsersRound, needs: 'groups.read' },
      { to: '/timetable', text: 'menu.timetable', icon: CalendarDays, needs: 'groups.read' },
      { to: '/lessons', text: 'menu.lessons', icon: ClipboardCheck, needs: 'groups.read' },
      { to: '/courses', text: 'menu.courses', icon: BookOpen },
      {
        to: '/shop',
        text: 'menu.shop',
        icon: Gift,
        needs: ['students.manage', 'settings.manage'],
        isFor: ({ centre }) => centre.uses_coins,
      },
      {
        to: '/map',
        text: 'map.title',
        icon: MapPinned,
        needs: ['students.manage', 'locations.read'],
      },
    ],
  },
  {
    id: 'money',
    text: 'menu.money',
    items: [
      { to: '/payments', text: 'menu.payments', icon: Wallet, needs: 'payments.read' },
      { to: '/debtors', text: 'menu.debtors', icon: TriangleAlert, needs: 'payments.read' },
      { to: '/finance', text: 'menu.finance', icon: ChartColumn, needs: 'finance.read' },
    ],
  },
  {
    id: 'hr',
    text: 'menu.hr',
    items: [
      { to: '/staff', text: 'menu.staff', icon: IdCard, needs: 'staff.read' },
      {
        to: '/hiring',
        text: 'menu.hiring',
        icon: UserRoundSearch,
        needs: 'staff.manage',
      },
      { to: '/pay', text: 'menu.pay', icon: Banknote, needs: 'payroll.read' },
      {
        to: '/my-work',
        text: 'menu.myWork',
        icon: BriefcaseBusiness,
        without: 'settings.manage',
      },
      { to: '/my-pay', text: 'menu.myPay', icon: Banknote, without: 'payroll.read' },
    ],
  },
  {
    id: 'insight',
    text: 'menu.insight',
    items: [
      { to: '/overview', text: 'menu.overview', icon: Gauge, needs: 'finance.read' },
      {
        to: '/analytics',
        text: 'menu.analytics',
        icon: ChartSpline,
        needs: ['finance.read', 'students.manage'],
      },
      {
        to: '/assistant',
        text: 'assistant.title',
        icon: BotMessageSquare,
        needs: 'assistant.use',
        isFor: ({ centre }) => centre.uses_assistant,
      },
    ],
  },
  {
    id: 'centre',
    text: 'menu.centre',
    items: [
      { to: '/branches', text: 'menu.branches', icon: Building2 },
      { to: '/import', text: 'menu.import', icon: FileUp, needs: IMPORT_NEEDS },
      { to: '/settings', text: 'menu.settings', icon: Settings, needs: 'settings.manage' },
    ],
  },
];

/** A list that is read at one glance: a teacher has no more than this. */
const FEW = 10;

/** What somebody may see. Headings are only for those who would search without them. */
export function groupsFor(isAllowed: (item: MenuItem) => boolean): MenuGroup[] {
  const groups = MENU.map((group) => ({ ...group, items: group.items.filter(isAllowed) }));
  const all = groups.flatMap(({ items }) => items);
  if (all.length <= FEW) return [{ id: 'first', items: all }];
  // A heading over one item would only be one more click: it stands above all groups.
  const isGroup = ({ text, items }: MenuGroup) => !!text && items.length > 1;
  const first = groups.filter((group) => !isGroup(group)).flatMap(({ items }) => items);
  return [{ id: 'first', items: first }, ...groups.filter(isGroup)];
}

/** Is this item, or a page behind it, on the screen? */
export const isAt = (path: string) => (item: MenuItem) =>
  path === item.to || path.startsWith(`${item.to}/`);

/** On a phone: what is done standing, between lessons. The rest is behind "Menu". */
export const PHONE_FIRST = [
  '/today',
  '/overview',
  '/lessons',
  '/payments',
  '/students',
  '/leads',
  '/staff',
];
