import { stored } from '@/ui/storage';
import { createStore } from '@/ui/store';
import { $api } from './client';

// Short lists that many screens choose from.
const ALL = { params: { query: { limit: 100 } } };
const OPTIONS = { staleTime: 5 * 60_000 };

export function useBranches() {
  return $api.useQuery('get', '/branches', ALL, OPTIONS).data?.items ?? [];
}

export function useRooms(branchId?: string | null) {
  const rooms = $api.useQuery('get', '/rooms', ALL, OPTIONS).data?.items ?? [];
  return branchId ? rooms.filter((room) => room.branch.id === branchId) : rooms;
}

export function useCourses() {
  return $api.useQuery('get', '/courses', ALL, OPTIONS).data?.items ?? [];
}

export function useColleagues() {
  return $api.useQuery('get', '/colleagues', {}, OPTIONS).data ?? [];
}

export function useStages() {
  return $api.useQuery('get', '/lead-stages', {}, OPTIONS).data ?? [];
}

export function useCampaigns() {
  return $api.useQuery('get', '/campaigns', ALL, OPTIONS).data?.items ?? [];
}

// --- the branch that the person works with --------------------------------

const STORED = 'tizm.branch';
const chosen = createStore(stored.get(STORED));

export function chooseBranch(id: string | null): void {
  stored.set(STORED, id);
  chosen.set(id);
}

/** Chosen once in the menu and used by every list. `undefined`: all branches. */
export function useBranch(): string | undefined {
  const id = chosen.use();
  // A branch of another centre, or a deleted one, must not hide everything.
  const branches = useBranches();
  return branches.find((branch) => branch.id === id)?.id;
}

/** What a new record should start with. */
export function useDefaultBranch(): string {
  const branches = useBranches();
  return useBranch() ?? (branches.length === 1 ? (branches[0]?.id ?? '') : '');
}

/** Groups that take students now. */
export function useOpenGroups(branchId?: string | null, isEnabled = true) {
  const query = (status: 'active' | 'forming') => ({
    params: { query: { status, limit: 100, branch_id: branchId || undefined } },
  });
  const options = { ...OPTIONS, enabled: isEnabled };
  const forming = $api.useQuery('get', '/groups', query('forming'), options);
  const active = $api.useQuery('get', '/groups', query('active'), options);
  return [...(forming.data?.items ?? []), ...(active.data?.items ?? [])];
}
