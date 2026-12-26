import { useCallback, useEffect, useRef, useState } from 'react';
import { QGroup, ScreenId, UserProfile } from '../types';
import apiClient, { API_BASE, decodeJwtClaimsClient } from '../services/apiClient';
import { realtimeClient, RealtimeEvent } from '../services/realtimeClient';
import { IncomingHuddleData } from '../components/qgroup/IncomingHuddleModal';
import { isGroupMuted } from '../utils/notificationPrefs';
import { ringtoneManager } from '../utils/huddleRingtone';
import { sanitizeHuddleId, type TargetHuddleSession } from '../utils/huddleRoomId';

interface UseGlobalHuddleControllerParams {
  isAuthenticated: boolean;
  currentUser: UserProfile | null;
  currentScreen: ScreenId;
  setCurrentScreen: (s: ScreenId) => void;
  setStudentTab: (t: 'overview' | 'groups' | 'history' | 'support') => void;
  setIsMobileMenuOpen: (v: boolean) => void;
  onShowToast: (type: 'success' | 'info' | 'warning' | 'error', title: string, message: string, onClick?: () => void) => void;
}

export function useGlobalHuddleController({
  isAuthenticated, currentUser, currentScreen, setCurrentScreen, setStudentTab, setIsMobileMenuOpen, onShowToast,
}: UseGlobalHuddleControllerParams) {
  const [unreadQGroupCount, setUnreadQGroupCount] = useState<number>(0);
  const [incomingHuddleCall, setIncomingHuddleCall] = useState<IncomingHuddleData | null>(null);
  const [isIncomingHuddleMuted, setIsIncomingHuddleMuted] = useState<boolean>(false);
  const [activeHuddleCall, setActiveHuddleCall] = useState<{ session: TargetHuddleSession; group?: QGroup | null } | null>(null);
  const [isHuddleMinimized, setIsHuddleMinimized] = useState<boolean>(false);

  const notifiedAppMsgIdsRef = useRef<Set<string>>(new Set());
  const dismissedCallsRef = useRef<Record<string, number>>({});
  const isFirstQGroupCheckRef = useRef<boolean>(true);

  const handleStartGlobalHuddle = useCallback((session: TargetHuddleSession, group?: QGroup | null) => {
    setActiveHuddleCall((prev) => (prev && prev.session.roomId === session.roomId ? prev : { session, group: group || null }));
    setIsHuddleMinimized(false);
  }, []);

  useEffect(() => {
    if (!currentUser?.id && activeHuddleCall) { setActiveHuddleCall(null); setIsHuddleMinimized(false); }
  }, [currentUser?.id, activeHuddleCall]);

  // SEB violation alerts for lecturers
  useEffect(() => {
    const role = String(currentUser?.role || '').toLowerCase();
    if (!isAuthenticated || !currentUser?.email || (role !== 'lecturer' && role !== 'head_of_department')) return;
    const seenCounts: Record<string, number> = {};
    let initialized = false, active = true;
    const poll = async () => {
      try {
        const res = await apiClient.fetch(`${API_BASE}/student/assignments/lecturer-alerts?lecturer_email=${encodeURIComponent(currentUser.email)}`);
        if (!res.ok || !active) return;
        const payload = await res.json().catch(() => null);
        const alerts: any[] = Array.isArray(payload?.alerts) ? payload.alerts : [];
        for (const al of alerts) {
          const id = String(al.attemptId || ''), cnt = Number(al.outCount || 0);
          if (!id || cnt <= 0) continue;
          if (!initialized) { seenCounts[id] = cnt; continue; }
          if (cnt > (seenCounts[id] || 0)) {
            seenCounts[id] = cnt;
            onShowToast('warning', 'Cảnh báo thoát màn hình thi (SEB)', `${al.studentName} vừa thoát web ở "${al.assignmentTitle}" (${cnt} lần).`);
          }
        }
        initialized = true;
      } catch {}
    };
    void poll();
    const timer = window.setInterval(() => { void poll(); }, 4000);
    return () => { active = false; window.clearInterval(timer); };
  }, [isAuthenticated, currentUser?.email, currentUser?.role, onShowToast]);

  // WebSocket + Q-Group & Huddle notification hub
  useEffect(() => {
    if (!isAuthenticated || !currentUser?.email) {
      realtimeClient.disconnect(); setUnreadQGroupCount(0); setIncomingHuddleCall(null);
      notifiedAppMsgIdsRef.current.clear(); isFirstQGroupCheckRef.current = true;
      return;
    }
    const myEmail = currentUser.email.toLowerCase().trim();

    const evaluateHuddleRooms = (rooms: Record<string, any> | null | undefined) => {
      if (!rooms || typeof rooms !== 'object') { setIncomingHuddleCall(null); return; }
      const now = Date.now();
      const incoming: any = Object.values(rooms).find((r: any) => {
        if (!r || r.isRinging === false || r.state === 'ended' || (r.callerEmail || '').toLowerCase() === myEmail) return false;
        const declined = Array.isArray(r.declinedBy) ? r.declinedBy.map((e: string) => String(e).toLowerCase()) : [];
        if (declined.includes(myEmail) || (r.peers || []).some((p: any) => (p.email || '').toLowerCase() === myEmail)) return false;
        const dismissedUntil = dismissedCallsRef.current[r.callId || r.roomId] || dismissedCallsRef.current[r.roomId];
        if (dismissedUntil && now < dismissedUntil) return false;
        const members = (r.members || []).map((m: string) => String(m).toLowerCase().trim());
        if (r.isDirect) {
          const roomStr = (r.roomId || '').toLowerCase();
          return (r.directPartnerEmail || '').toLowerCase().trim() === myEmail || members.includes(myEmail) || roomStr.includes(myEmail) || roomStr.includes(sanitizeHuddleId(myEmail));
        }
        return members.length > 0 && members.includes(myEmail);
      });
      if (incoming) {
        setIsIncomingHuddleMuted(isGroupMuted(incoming.groupId || incoming.roomId, myEmail));
        setIncomingHuddleCall((prev) => (prev && prev.roomId === incoming.roomId && prev.callId === incoming.callId ? prev : {
          roomId: incoming.roomId, callId: incoming.callId, callerName: incoming.callerName || 'Đồng nghiệp',
          callerEmail: incoming.callerEmail, groupName: incoming.groupName, isDirect: Boolean(incoming.isDirect),
          groupId: incoming.groupId || incoming.roomId, members: Array.isArray(incoming.members) ? incoming.members : [],
        }));
      } else setIncomingHuddleCall(null);
    };

    const pollQGroups = async () => {
      try {
        const res = await apiClient.fetch(`${API_BASE}/documents/qgroups?email=${encodeURIComponent(myEmail)}`, { headers: { 'X-Quanta-Silent': '1' } }).catch(() => null);
        if (!res || !res.ok) return;
        const groups = await res.json().catch(() => null);
        if (!Array.isArray(groups)) return;
        let totalUnread = 0;
        let hiddenTokens = new Set<string>();
        try { const r = localStorage.getItem(`quizgen_hidden_qgroups_${myEmail}`); if (r) hiddenTokens = new Set(JSON.parse(r) as string[]); } catch {}
        const isSeed = isFirstQGroupCheckRef.current;
        for (const g of groups) {
          const gid = String(g.id || '').trim().toLowerCase();
          if ((Boolean((g as any).isStudyChannel) || gid.startsWith('sgrp-')) && currentUser?.role !== 'student' && String(g.ownerEmail || '').toLowerCase().trim() !== myEmail) continue;
          const isHidden = Boolean((g.id && hiddenTokens.has(g.id)) || (g.code && hiddenTokens.has(g.code)) || (g.isDirect && g.directPartnerEmail && hiddenTokens.has(`dm_partner:${String(g.directPartnerEmail).trim().toLowerCase()}`)));
          const msgs: any[] = Array.isArray(g.messages) ? g.messages : [];
          if (!isHidden && msgs.some((m) => m && !m.isSystem && (m.senderEmail || '').toLowerCase().trim() !== myEmail && !(Array.isArray(m.readBy) ? m.readBy : []).map((r: string) => r.toLowerCase().trim()).includes(myEmail))) totalUnread++;
          if (isSeed) { msgs.forEach((m) => { if (m?.id) notifiedAppMsgIdsRef.current.add(String(m.id)); }); continue; }
          const unseen = msgs.filter((m) => m?.id && !m.isSystem && !notifiedAppMsgIdsRef.current.has(String(m.id)) && (notifiedAppMsgIdsRef.current.add(String(m.id)), (m.senderEmail || '').toLowerCase().trim() !== myEmail && !(Array.isArray(m.readBy) ? m.readBy : []).map((r: string) => r.toLowerCase().trim()).includes(myEmail)));
          if (!isHidden && unseen.length > 0 && currentScreen !== 'qgroup') {
            const last = unseen[unseen.length - 1];
            if (!isGroupMuted(g.id, myEmail)) void ringtoneManager.playSingleNotificationChime();
            onShowToast('info', `${g.isDirect || g.type === 'direct' ? '[Bạn bè]' : `[Nhóm #${g.name || 'Kênh'}]`} Tin nhắn mới từ ${last.senderName || 'Đồng nghiệp'}`, last.text || '[Tệp đính kèm]', () => {
              sessionStorage.setItem('qgroup_selected_group_id', g.id); sessionStorage.setItem('quizgen_direct_open_chat', 'true');
              if (currentUser?.role === 'student') { setStudentTab('groups'); setCurrentScreen('dashboard'); } else setCurrentScreen('qgroup');
              setIsMobileMenuOpen(false);
              window.dispatchEvent(new CustomEvent('quizgen:open-group', { detail: { groupId: g.id } }));
            });
          }
        }
        setUnreadQGroupCount(totalUnread); isFirstQGroupCheckRef.current = false;
      } catch {}
    };

    let polling = false, qTimer: number | null = null;
    const runFullSync = async () => {
      if (polling || document.visibilityState !== 'visible') return;
      polling = true;
      try {
        const hRes = await apiClient.fetch(`${API_BASE}/huddle/active`).catch(() => null);
        if (hRes?.ok) evaluateHuddleRooms((await hRes.json().catch(() => null))?.rooms);
        await pollQGroups();
      } finally { polling = false; }
    };
    const onEvt = (evt: RealtimeEvent) => {
      if (!evt?.type) return;
      if (evt.type === 'session.revoked') {
        const claims = decodeJwtClaimsClient(apiClient.getAccessToken());
        const payload = evt.payload;
        if (!(claims?.sid && payload?.keepSid && String(claims.sid) === String(payload.keepSid)) && !(Number(payload?.revokedBefore || 0) > 0 && Number(claims?.iat || 0) > Number(payload?.revokedBefore || 0))) {
          realtimeClient.disconnect(); apiClient.notifyAuthRevoked(String(payload?.reason || 'Phiên đăng nhập đã bị thu hồi.'));
        }
        return;
      }
      if (evt.type === 'connected' && evt.payload?.rooms) { evaluateHuddleRooms(evt.payload.rooms); return; }
      if (evt.type === 'huddle.callMissed') { const mid = String(evt.payload?.roomId || ''); setIncomingHuddleCall((p) => (p && p.roomId === mid ? null : p)); return; }
      if (evt.type === 'huddle.updated') {
        if (evt.payload?.rooms) evaluateHuddleRooms(evt.payload.rooms);
        else void apiClient.fetch(`${API_BASE}/huddle/active`).then((r) => (r.ok ? r.json() : null)).then((d) => evaluateHuddleRooms(d?.rooms)).catch(() => {});
        return;
      }
      if (evt.type === 'qgroup.message' || evt.type === 'qgroup.updated' || evt.type === 'qgroup.read') {
        if (qTimer !== null) window.clearTimeout(qTimer);
        qTimer = window.setTimeout(() => { qTimer = null; void pollQGroups(); }, 250);
      }
    };
    realtimeClient.connect(myEmail, apiClient.getAccessToken());
    const unsub = realtimeClient.subscribe(onEvt);
    void runFullSync();
    const onWake = () => { if (document.visibilityState === 'visible') void runFullSync(); };
    document.addEventListener('visibilitychange', onWake);
    const intervalId = setInterval(() => { if (!realtimeClient.isConnected()) void runFullSync(); }, 25000);
    return () => { unsub(); document.removeEventListener('visibilitychange', onWake); if (qTimer !== null) window.clearTimeout(qTimer); clearInterval(intervalId); };
  }, [isAuthenticated, currentUser?.email, currentUser?.role, currentScreen, onShowToast, setCurrentScreen, setStudentTab, setIsMobileMenuOpen]);

  return {
    unreadQGroupCount, incomingHuddleCall, setIncomingHuddleCall, isIncomingHuddleMuted,
    activeHuddleCall, setActiveHuddleCall, isHuddleMinimized, setIsHuddleMinimized,
    dismissedCallsRef, handleStartGlobalHuddle,
  };
}
