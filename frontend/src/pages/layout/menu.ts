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

export const MENU: MenuItem[] = [
  { to: '/today', text: 'menu.dashboard', icon: House },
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
  { to: '/chat', text: 'menu.chat', icon: MessagesSquare },
  { to: '/leads', text: 'menu.leads', icon: Filter, needs: 'leads.read' },
  { to: '/tasks', text: 'menu.tasks', icon: ListTodo, needs: 'leads.read' },
  {
    to: '/calls',
    text: 'menu.calls',
    icon: PhoneCall,
    needs: 'calls.read',
    isFor: ({ centre }) => centre.has_phone_line,
  },
  { to: '/campaigns', text: 'menu.campaigns', icon: Megaphone, needs: 'leads.read' },
  { to: '/site', text: 'menu.site', icon: Globe, needs: 'site.manage' },
  { to: '/students', text: 'menu.students', icon: UserRound, needs: 'students.read' },
  { to: '/map', text: 'map.title', icon: MapPinned, needs: ['students.manage', 'locations.read'] },
  { to: '/groups', text: 'menu.groups', icon: UsersRound, needs: 'groups.read' },
  { to: '/timetable', text: 'menu.timetable', icon: CalendarDays, needs: 'groups.read' },
  { to: '/lessons', text: 'menu.lessons', icon: ClipboardCheck, needs: 'groups.read' },
  { to: '/payments', text: 'menu.payments', icon: Wallet, needs: 'payments.read' },
  { to: '/debtors', text: 'menu.debtors', icon: TriangleAlert, needs: 'payments.read' },
  { to: '/finance', text: 'menu.finance', icon: ChartColumn, needs: 'finance.read' },
  {
    to: '/shop',
    text: 'menu.shop',
    icon: Gift,
    needs: ['students.manage', 'settings.manage'],
    isFor: ({ centre }) => centre.uses_coins,
  },
  {
    to: '/messages',
    text: 'menu.messages',
    icon: MessageSquareText,
    needs: ['students.manage', 'leads.read'],
  },
  { to: '/courses', text: 'menu.courses', icon: BookOpen },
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
  { to: '/branches', text: 'menu.branches', icon: Building2 },
  { to: '/import', text: 'menu.import', icon: FileUp, needs: IMPORT_NEEDS },
  { to: '/settings', text: 'menu.settings', icon: Settings, needs: 'settings.manage' },
];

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
