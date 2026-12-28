import { UserProfile } from '../../../types';

export interface AdminUsersAnalytics {
  tierCounts: {
    FREE: number;
    PRO_MONTH: number;
    PRO_YEAR: number;
    ENTERPRISE: number;
  };
  roleCounts: {
    admin: number;
    head_of_department: number;
    lecturer: number;
    student: number;
  };
  activeCnt: number;
  lockedCnt: number;
}

export function computeAdminUsersAnalytics(usersList: UserProfile[]): AdminUsersAnalytics {
  const tierCounts = { FREE: 0, PRO_MONTH: 0, PRO_YEAR: 0, ENTERPRISE: 0 };
  const roleCounts = { admin: 0, head_of_department: 0, lecturer: 0, student: 0 };
  let activeCnt = 0;
  let lockedCnt = 0;

  for (const u of usersList) {
    if (u.status === 'deleted') continue;

    const rawTier = String(
      (u as UserProfile & { planTier?: string; plan_tier?: string }).planTier ||
        (u as UserProfile & { planTier?: string; plan_tier?: string }).plan_tier ||
        'FREE'
    ).toUpperCase();
    const normTier: keyof typeof tierCounts =
      rawTier === 'PRO' || rawTier === 'STANDARD'
        ? 'PRO_MONTH'
        : rawTier === 'PRO_MONTH' || rawTier === 'PRO_YEAR' || rawTier === 'ENTERPRISE' || rawTier === 'FREE'
        ? rawTier
        : 'FREE';
    tierCounts[normTier] += 1;

    const role = String(u.role || 'lecturer').toLowerCase();
    if (role === 'admin' || role === 'head_of_department' || role === 'lecturer' || role === 'student') {
      roleCounts[role] += 1;
    } else {
      roleCounts.lecturer += 1;
    }

    if (u.status === 'locked' || (u as UserProfile & { isActive?: boolean }).isActive === false) {
      lockedCnt += 1;
    } else {
      activeCnt += 1;
    }
  }

  return { tierCounts, roleCounts, activeCnt, lockedCnt };
}
