import { useEffect, useState } from 'react';
import type { QGroup } from '../../../types';
import { isExcludedAdminAccount, resolveChatDisplayInfo } from '../chatUtils';

export interface ColleagueEntry {
  email: string;
  name: string;
  title?: string;
  dept?: string;
}

const normalizeText = (s: string) =>
  s
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/đ/g, 'd')
    .replace(/Đ/g, 'd')
    .toLowerCase()
    .trim();

export function filterColleagues(
  sourceList: ColleagueEntry[],
  qRaw: string,
  excludeEmails?: Set<string>
): ColleagueEntry[] {
  const cleanQ = qRaw.trim().toLowerCase().replace(/^@/, '');
  const normQ = normalizeText(cleanQ);
  const tokens = normQ.split(/\s+/).filter(Boolean);

  const candidates = sourceList.filter((f) => {
    if (excludeEmails?.has(f.email.toLowerCase())) return false;
    if (tokens.length === 0) return true;
    const haystack = normalizeText(`${f.name} ${f.email} ${f.dept || ''} ${f.title || ''}`);
    return tokens.every((tok) => haystack.includes(tok));
  });

  if (tokens.length === 0) return candidates;

  const scoreMatch = (f: { email: string; name: string }) => {
    const nameWords = normalizeText(f.name).split(/\s+/).filter(Boolean);
    const lastWord = nameWords[nameWords.length - 1] || '';
    let score = 0;
    if (tokens.some((t) => lastWord === t)) score += 100;
    else if (tokens.some((t) => nameWords.includes(t))) score += 70;
    else if (tokens.some((t) => nameWords.some((w) => w.startsWith(t)))) score += 40;
    if (f.email.toLowerCase().startsWith(cleanQ)) score += 30;
    return score;
  };

  return [...candidates].sort((a, b) => {
    const diff = scoreMatch(b) - scoreMatch(a);
    return diff !== 0 ? diff : a.name.localeCompare(b.name);
  });
}

export function buildConnectedFriends(qgroups: QGroup[], myEmail: string): ColleagueEntry[] {
  const map = new Map<string, ColleagueEntry>();
  qgroups.forEach((g) => {
    if (!g.isDirect || g.isUnfriended) return;
    const info = resolveChatDisplayInfo(g, myEmail);
    const partnerEmail = (info.partnerEmail || '').trim().toLowerCase();
    if (
      partnerEmail &&
      partnerEmail !== myEmail.toLowerCase() &&
      !isExcludedAdminAccount(partnerEmail, info.displayName)
    ) {
      map.set(partnerEmail, {
        email: partnerEmail,
        name: info.displayName,
        title: 'Giảng viên',
        dept: g.department || 'Khoa CNTT',
      });
    }
  });
  return Array.from(map.values());
}

export function buildMentionCandidates(
  activeGroup: QGroup | null,
  myEmail: string,
  mentionSearch: string | null
) {
  if (!activeGroup || activeGroup.isDirect) return [];
  const list = [{ id: 'all', tag: 'all', role: 'Thông báo cho tất cả thành viên (@all)' }];
  (activeGroup.members || []).forEach((email) => {
    const isOwner = email.toLowerCase() === (activeGroup.ownerEmail || '').toLowerCase();
    list.push({
      id: email,
      tag: isOwner && activeGroup.ownerName ? activeGroup.ownerName : email.split('@')[0],
      role: isOwner ? 'Trưởng nhóm' : email.toLowerCase() === myEmail.toLowerCase() ? 'Bạn' : 'Thành viên',
    });
  });
  if (!mentionSearch) return list;
  const q = mentionSearch.toLowerCase();
  return list.filter((c) => c.tag.toLowerCase().includes(q) || c.id.toLowerCase().includes(q));
}

export function useViewportBottomOffset(): number {
  const [viewportBottomOffset, setViewportBottomOffset] = useState<number>(0);

  useEffect(() => {
    if (typeof window === 'undefined') return;
    const updateViewportOffset = () => {
      if (window.visualViewport) {
        const offset = Math.max(
          0,
          window.innerHeight - (window.visualViewport.height + window.visualViewport.offsetTop)
        );
        setViewportBottomOffset(offset);
      }
    };
    window.visualViewport?.addEventListener('resize', updateViewportOffset);
    window.visualViewport?.addEventListener('scroll', updateViewportOffset);
    return () => {
      window.visualViewport?.removeEventListener('resize', updateViewportOffset);
      window.visualViewport?.removeEventListener('scroll', updateViewportOffset);
    };
  }, []);

  return viewportBottomOffset;
}

export function useHiddenGroupIds(myEmail: string) {
  const [hiddenGroupIds, setHiddenGroupIds] = useState<Set<string>>(() => {
    try {
      const saved = localStorage.getItem(`quizgen_hidden_qgroups_${myEmail}`);
      return saved ? new Set(JSON.parse(saved)) : new Set();
    } catch {
      return new Set();
    }
  });
  useEffect(() => {
    if (!myEmail) return;
    try {
      const saved = localStorage.getItem(`quizgen_hidden_qgroups_${myEmail}`);
      const guestSaved = localStorage.getItem('quizgen_hidden_qgroups_');
      const merged = new Set<string>([
        ...(saved ? JSON.parse(saved) : []),
        ...(guestSaved ? JSON.parse(guestSaved) : []),
      ]);
      setHiddenGroupIds(merged);
      if (guestSaved) {
        localStorage.setItem(`quizgen_hidden_qgroups_${myEmail}`, JSON.stringify([...merged]));
        localStorage.removeItem('quizgen_hidden_qgroups_');
      }
    } catch {}
  }, [myEmail]);
  return { hiddenGroupIds, setHiddenGroupIds };
}
