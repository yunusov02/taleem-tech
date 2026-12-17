import {
  Banknote,
  BookOpen,
  Building2,
  CalendarDays,
  ChartColumn,
  Wallet,
  ClipboardCheck,
  FileUp,
  Filter,
  House,
  ListTodo,
  Megaphone,
  MessageSquareText,
  Settings,
  TriangleAlert,
  UserRound,
  UsersRound,
  IdCard,
  type LucideIcon,
} from 'lucide-react';
import type { Needs } from '@/api/me';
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
};

export const MENU: MenuItem[] = [
  { to: '/today', text: 'menu.dashboard', icon: House },
  { to: '/leads', text: 'menu.leads', icon: Filter, needs: 'leads.read' },
  { to: '/tasks', text: 'menu.tasks', icon: ListTodo, needs: 'leads.read' },
  { to: '/campaigns', text: 'menu.campaigns', icon: Megaphone, needs: 'leads.read' },
  { to: '/students', text: 'menu.students', icon: UserRound, needs: 'students.read' },
  { to: '/groups', text: 'menu.groups', icon: UsersRound, needs: 'groups.read' },
  { to: '/timetable', text: 'menu.timetable', icon: CalendarDays, needs: 'groups.read' },
  { to: '/lessons', text: 'menu.lessons', icon: ClipboardCheck, needs: 'groups.read' },
  { to: '/payments', text: 'menu.payments', icon: Wallet, needs: 'payments.read' },
  { to: '/debtors', text: 'menu.debtors', icon: TriangleAlert, needs: 'payments.read' },
  { to: '/finance', text: 'menu.finance', icon: ChartColumn, needs: 'finance.read' },
  {
    to: '/messages',
    text: 'menu.messages',
    icon: MessageSquareText,
    needs: ['students.manage', 'leads.read'],
  },
  { to: '/courses', text: 'menu.courses', icon: BookOpen },
  { to: '/staff', text: 'menu.staff', icon: IdCard, needs: 'staff.read' },
  { to: '/pay', text: 'menu.pay', icon: Banknote, needs: 'payroll.read' },
  { to: '/my-pay', text: 'menu.myPay', icon: Banknote, without: 'payroll.read' },
  { to: '/branches', text: 'menu.branches', icon: Building2 },
  { to: '/import', text: 'menu.import', icon: FileUp, needs: IMPORT_NEEDS },
  { to: '/settings', text: 'menu.settings', icon: Settings, needs: 'settings.manage' },
];

/** On a phone: what is done standing, between lessons. The rest is behind "Menu". */
export const PHONE_FIRST = ['/today', '/lessons', '/payments', '/students', '/leads', '/staff'];
