import { useState, useRef, useCallback, useEffect } from 'react';
import type { QGroup } from '../../types';
import apiClient, { API_BASE } from '../../services/apiClient';
import { getCanonicalHuddleRoomId, type TargetHuddleSession } from '../../utils/huddleRoomId';
import { resolveChatDisplayInfo } from './chatUtils';
import { primeHuddleAudioOutput } from './huddleAudioEngine';
import { ringtoneManager } from '../../utils/huddleRingtone';
import type { ActiveHuddleInfo } from './ActiveHuddleBanner';

interface UseQGroupHuddleParams {
  myEmail: string;
  qgroups: QGroup[];
  selectedGroupId: string;
  setSelectedGroupId: (id: string) => void;
  setShowMobileChat: (show: boolean) => void;
  chatContainerRef: React.RefObject<HTMLDivElement>;
  chatEndRef: React.RefObject<HTMLDivElement>;
  setFilterTab: (tab: any) => void;
  activeGlobalHuddleRoomId?: string | null;
  onStartGlobalHuddle?: (session: TargetHuddleSession, group?: QGroup | null) => void;
  onShowToast?: (type: 'success' | 'error' | 'warning' | 'info', title: string, message: string) => void;
}

function collectPeerAvatarsFromGroup(grp: QGroup): Record<string, string> {
  const map: Record<string, string> = {};
  const gAny = grp as any;
  if (grp.ownerEmail && gAny.ownerAvatarUrl) {
    map[grp.ownerEmail.trim().toLowerCase()] = String(gAny.ownerAvatarUrl).trim();
  }
  if (grp.directPartnerEmail && gAny.directPartnerAvatarUrl) {
    map[grp.directPartnerEmail.trim().toLowerCase()] = String(gAny.directPartnerAvatarUrl).trim();
  }
  (grp.messages || []).forEach((m) => {
    if (m.senderEmail && m.senderAvatarUrl) {
      map[m.senderEmail.trim().toLowerCase()] = String(m.senderAvatarUrl).trim();
    }
  });
  return map;
}

export function useQGroupHuddle({
  myEmail,
  qgroups,
  selectedGroupId,
  setSelectedGroupId,
  setShowMobileChat,
  chatContainerRef,
  chatEndRef,
  setFilterTab,
  activeGlobalHuddleRoomId,
  onStartGlobalHuddle,
  onShowToast,
}: UseQGroupHuddleParams) {
  const [isHuddleOpen, setIsHuddleOpen] = useState(false);
  const [targetSession, setTargetSession] = useState<TargetHuddleSession | null>(null);
  const [activeHuddleRooms, setActiveHuddleRooms] = useState<{ [roomId: string]: ActiveHuddleInfo }>({});

  const qgroupsRef = useRef(qgroups);
  qgroupsRef.current = qgroups;
  const selectedGroupIdRef = useRef(selectedGroupId);
  selectedGroupIdRef.current = selectedGroupId;
  const activeHuddleRoomsRef = useRef(activeHuddleRooms);
  activeHuddleRoomsRef.current = activeHuddleRooms;

  const findMatchingGroup = useCallback(
    (hint: { groupId?: string; roomId?: string; callerEmail?: string; isDirect?: boolean }) => {
      const list = qgroupsRef.current;
      if (!list.length) return undefined;

      if (hint.groupId) {
        const byId = list.find((g) => g.id === hint.groupId);
        if (byId) return byId;
      }

      if (hint.roomId) {
        const targetRoom = hint.roomId.toLowerCase();
        const byRoom = list.find((g) => getCanonicalHuddleRoomId(g) === targetRoom);
        if (byRoom) return byRoom;
      }

      if (hint.isDirect && hint.callerEmail) {
        const caller = hint.callerEmail.trim().toLowerCase();
        const myLow = myEmail.trim().toLowerCase();
        const byCaller = list.find((g) => {
          if (!g.isDirect) return false;
          const owner = (g.ownerEmail || '').trim().toLowerCase();
          const partner = (g.directPartnerEmail || '').trim().toLowerCase();
          const members = (g.members || []).map((m) => String(m).trim().toLowerCase());
          const hasCaller = owner === caller || partner === caller || members.includes(caller);
          const hasMe = owner === myLow || partner === myLow || members.includes(myLow);
          return hasCaller && hasMe;
        });
        if (byCaller) return byCaller;
      }

      return list.find((g) => g.id === selectedGroupIdRef.current);
    },
    [myEmail]
  );

  /** Mở Huddle kèm mở khóa âm thanh đồng bộ ngay trong cú click của người dùng */
  const handleOpenHuddleWithAudioPrime = useCallback(
    (explicitGroupOrSession?: QGroup | TargetHuddleSession | null) => {
      primeHuddleAudioOutput();
      ringtoneManager.primeFromUserGesture();

      if (explicitGroupOrSession && 'roomId' in explicitGroupOrSession) {
        if (onStartGlobalHuddle) {
          const matchedGrp = findMatchingGroup({
            groupId: explicitGroupOrSession.groupId,
            roomId: explicitGroupOrSession.roomId,
            callerEmail: explicitGroupOrSession.callerEmail,
            isDirect: explicitGroupOrSession.isDirect,
          });
          onStartGlobalHuddle(explicitGroupOrSession, matchedGrp || null);
          return;
        }
        setTargetSession(explicitGroupOrSession);
        setIsHuddleOpen(true);
        return;
      }

      const grp =
        (explicitGroupOrSession as QGroup | undefined) ||
        qgroupsRef.current.find((g) => g.id === selectedGroupIdRef.current);
      if (grp && (grp.isDirect || grp.type === 'direct') && (grp as any).isUnfriended) {
        onShowToast?.(
          'warning',
          'Cần kết bạn để gọi Huddle',
          'Chỉ có thể gọi Huddle khi hai bên đang là bạn bè. Vui lòng gửi lời mời kết bạn lại và chờ đối phương đồng ý.'
        );
        return;
      }
      if (grp) {
        const roomId = getCanonicalHuddleRoomId(grp);
        const existingRoom = activeHuddleRoomsRef.current[roomId];
        const resolvedInfo = resolveChatDisplayInfo(grp, myEmail);
        const partnerEmail = grp.isDirect
          ? (resolvedInfo.partnerEmail || grp.directPartnerEmail || '')
          : (grp.directPartnerEmail || '');
        const memberEmails = Array.from(
          new Set(
            [
              ...(grp.members || []).map((m: any) => (typeof m === 'string' ? m : m.email || '')),
              grp.ownerEmail || '',
              grp.directPartnerEmail || '',
            ]
              .map((e) => String(e).trim().toLowerCase())
              .filter(Boolean)
          )
        );
        const builtSession: TargetHuddleSession = {
          roomId,
          groupId: grp.id,
          groupName: resolvedInfo.displayName || grp.name,
          isDirect: Boolean(grp.isDirect || grp.type === 'direct'),
          directPartnerEmail: partnerEmail,
          directPartnerName: resolvedInfo.displayName,
          directPartnerAvatarUrl: resolvedInfo.avatarUrl || '',
          peerAvatars: collectPeerAvatarsFromGroup(grp),
          members: memberEmails,
          isJoiningExisting: Boolean(existingRoom && existingRoom.count > 0),
        };
        if (onStartGlobalHuddle) {
          onStartGlobalHuddle(builtSession, grp);
          return;
        }
        setTargetSession(builtSession);
      } else {
        setTargetSession(null);
      }
      setIsHuddleOpen(true);
    },
    [findMatchingGroup, myEmail, onStartGlobalHuddle]
  );

  const applyActiveHuddleRooms = useCallback((rooms: { [roomId: string]: any } | null | undefined) => {
    if (!rooms || typeof rooms !== 'object') {
      setActiveHuddleRooms({});
      return;
    }
    setActiveHuddleRooms(rooms);
  }, []);

  const fetchActiveHuddles = useCallback(async () => {
    try {
      const res = await apiClient.fetch(`${API_BASE}/huddle/active`);
      if (res.ok) {
        const data = await res.json();
        applyActiveHuddleRooms(data?.rooms);
      }
    } catch {
      // Ignored
    }
  }, [applyActiveHuddleRooms]);

  // Lắng nghe sự kiện điều hướng & tham gia cuộc gọi Huddle chính xác theo roomId
  useEffect(() => {
    const openFromIncomingPayload = (payload: any) => {
      const matched = findMatchingGroup({
        groupId: payload?.groupId,
        roomId: payload?.roomId,
        callerEmail: payload?.callerEmail,
        isDirect: payload?.isDirect,
      });
      if (matched) {
        setSelectedGroupId(matched.id);
        setShowMobileChat(true);
      }
      const canonicalRoom =
        payload?.roomId || (matched ? getCanonicalHuddleRoomId(matched) : '');
      if (canonicalRoom) {
        const resolvedMatched = matched ? resolveChatDisplayInfo(matched, myEmail) : null;
        handleOpenHuddleWithAudioPrime({
          roomId: canonicalRoom.toLowerCase(),
          callId: payload?.callId,
          groupId: matched?.id || payload?.groupId || canonicalRoom,
          groupName:
            resolvedMatched?.displayName ||
            payload?.callerName ||
            payload?.groupName ||
            'Cuộc gọi Huddle',
          isDirect: Boolean(payload?.isDirect ?? matched?.isDirect),
          directPartnerEmail: resolvedMatched?.partnerEmail || payload?.callerEmail || '',
          directPartnerName:
            resolvedMatched?.displayName || payload?.callerName || payload?.groupName || '',
          callerEmail: payload?.callerEmail,
          callerName: payload?.callerName,
          members: payload?.members,
          isJoiningExisting: true,
        });
      } else {
        handleOpenHuddleWithAudioPrime(matched || null);
      }
    };

    const handleOpenGroup = (e: any) => {
      const gid = e?.detail?.groupId || sessionStorage.getItem('qgroup_selected_group_id');
      if (gid) {
        setSelectedGroupId(gid);
        setShowMobileChat(true);
        const jumpDirectly = () => {
          if (chatContainerRef.current) {
            chatContainerRef.current.scrollTop = chatContainerRef.current.scrollHeight;
          }
          if (chatEndRef.current) {
            try {
              chatEndRef.current.scrollIntoView({ behavior: 'instant' as any, block: 'end' });
            } catch {
              chatEndRef.current.scrollIntoView(false);
            }
          }
        };
        jumpDirectly();
        requestAnimationFrame(jumpDirectly);
      }
    };

    const handleJoinHuddle = (e: any) => {
      sessionStorage.removeItem('quizgen_auto_open_huddle');
      sessionStorage.removeItem('quizgen_pending_huddle_session');
      openFromIncomingPayload(e?.detail || {});
    };

    const handleHuddleEnded = () => {
      void fetchActiveHuddles();
    };

    window.addEventListener('quizgen:open-group', handleOpenGroup);
    window.addEventListener('quizgen:join-huddle', handleJoinHuddle);
    window.addEventListener('quizgen:huddle-ended', handleHuddleEnded);

    try {
      const targetEmail = sessionStorage.getItem('quizgen_target_chat_email');
      if (targetEmail) {
        sessionStorage.removeItem('quizgen_target_chat_email');
        const cleanTarget = targetEmail.trim().toLowerCase();
        const dm = qgroups.find((g) => {
          if (!g.isDirect) return false;
          const cleanOwner = (g.ownerEmail || '').trim().toLowerCase();
          const cleanPartner = (g.directPartnerEmail || '').trim().toLowerCase();
          const members = (g.members || []).map((m) => String(m).trim().toLowerCase());
          return cleanOwner === cleanTarget || cleanPartner === cleanTarget || members.includes(cleanTarget);
        });
        if (dm) {
          setSelectedGroupId(dm.id);
          setShowMobileChat(true);
          setFilterTab('all');
        }
      }
    } catch {}

    try {
      const rawPending = sessionStorage.getItem('quizgen_pending_huddle_session');
      const autoOpen = sessionStorage.getItem('quizgen_auto_open_huddle') === 'true';
      if (rawPending) {
        sessionStorage.removeItem('quizgen_pending_huddle_session');
        sessionStorage.removeItem('quizgen_auto_open_huddle');
        const parsed = JSON.parse(rawPending);
        openFromIncomingPayload(parsed);
      } else if (autoOpen) {
        sessionStorage.removeItem('quizgen_auto_open_huddle');
        const pendingGroupId = sessionStorage.getItem('qgroup_selected_group_id') || undefined;
        openFromIncomingPayload({ groupId: pendingGroupId });
      }
    } catch {}

    return () => {
      window.removeEventListener('quizgen:open-group', handleOpenGroup);
      window.removeEventListener('quizgen:join-huddle', handleJoinHuddle);
      window.removeEventListener('quizgen:huddle-ended', handleHuddleEnded);
    };
  }, [
    findMatchingGroup,
    fetchActiveHuddles,
    handleOpenHuddleWithAudioPrime,
    qgroups,
    chatContainerRef,
    chatEndRef,
    setSelectedGroupId,
    setShowMobileChat,
    setFilterTab,
  ]);

  const closeHuddle = useCallback(() => {
    setIsHuddleOpen(false);
    setTargetSession(null);
  }, []);

  return {
    isHuddleOpen,
    setIsHuddleOpen,
    targetSession,
    activeGlobalHuddleRoomId,
    closeHuddle,
    activeHuddleRooms,
    handleOpenHuddleWithAudioPrime,
    applyActiveHuddleRooms,
    fetchActiveHuddles,
  };
}
