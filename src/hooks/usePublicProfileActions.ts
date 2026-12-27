import { useEffect, useState } from 'react';
import { OrderData, ScreenId, UserProfile } from '../types';
import apiClient, { API_BASE } from '../services/apiClient';
import { runCommand } from '../services/quantaCommandRegistry';
import { serializeSafeStorageObject } from '../utils/safeStorageValue';
import { clearUserAvatarSync, saveUserAvatarSync } from '../utils/avatarHelper';

interface UsePublicProfileActionsParams {
  currentUser: UserProfile | null;
  setCurrentUser: React.Dispatch<React.SetStateAction<UserProfile | null>>;
  setCurrentScreen: (s: ScreenId) => void;
  setStudentTab: (t: 'overview' | 'groups' | 'history' | 'support') => void;
  setIsPricingModalOpen: (v: boolean) => void;
  setActivePaymentOrder: (o: OrderData | null) => void;
  setIsProfileModalOpen: (v: boolean) => void;
  fetchSubscription: (uid?: string) => Promise<void>;
  onShowToast: (type: 'success' | 'info' | 'warning' | 'error', title: string, message: string) => void;
}

export function usePublicProfileActions({
  currentUser, setCurrentUser, setCurrentScreen, setStudentTab,
  setIsPricingModalOpen, setActivePaymentOrder, setIsProfileModalOpen, fetchSubscription, onShowToast,
}: UsePublicProfileActionsParams) {
  const [inspectedProfileUser, setInspectedProfileUser] = useState<{ email: string; name?: string; explicitIsFriend?: boolean; explicitHasSentRequest?: boolean } | null>(null);
  const [inspectedIsFriend, setInspectedIsFriend] = useState(false);
  const [inspectedHasSentRequest, setInspectedHasSentRequest] = useState(false);
  const [pendingUnfriendTarget, setPendingUnfriendTarget] = useState<{ email: string; name: string } | null>(null);
  const [isConfirmingUnfriend, setIsConfirmingUnfriend] = useState(false);
  const [profileInitialTab, setProfileInitialTab] = useState<'profile' | 'academic' | 'security' | undefined>(undefined);
  const [pricingInitialSpec, setPricingInitialSpec] = useState<{ planCode?: string; voucherCode?: string }>({});

  // Global quanta:* modal/profile/payment events
  useEffect(() => {
    const closeAll = () => {
      setIsPricingModalOpen(false);
      setActivePaymentOrder(null);
      setIsProfileModalOpen(false);
      setInspectedProfileUser(null);
      setProfileInitialTab(undefined);
      setPricingInitialSpec({});
    };
    const openProf = (e: Event) => {
      const tab = (e as CustomEvent)?.detail?.tab;
      if (tab === 'profile' || tab === 'academic' || tab === 'security') setProfileInitialTab(tab);
      setIsPricingModalOpen(false);
      setIsProfileModalOpen(true);
    };
    const extractPricingSpec = (detail: any): { planCode?: string; voucherCode?: string } => {
      if (!detail || typeof detail !== 'object') return {};
      const planCode = typeof detail.planCode === 'string' && detail.planCode.trim() ? detail.planCode.trim().toUpperCase() : undefined;
      const rawV = typeof detail.voucherCode === 'string' && detail.voucherCode.trim()
        ? detail.voucherCode.trim()
        : typeof detail.voucher?.code === 'string' && detail.voucher.code.trim()
        ? detail.voucher.code.trim()
        : '';
      return { ...(planCode ? { planCode } : {}), ...(rawV ? { voucherCode: rawV.toUpperCase() } : {}) };
    };
    const openPrice = (e: Event) => {
      const spec = extractPricingSpec((e as CustomEvent)?.detail);
      if (spec.planCode || spec.voucherCode) setPricingInitialSpec(spec);
      setIsProfileModalOpen(false);
      setIsPricingModalOpen(true);
    };
    const onProfSync = (e: Event) => {
      const detail = (e as CustomEvent)?.detail;
      if (!detail?.updatedProfile || typeof detail.updatedProfile !== 'object') return;
      const rawPatch = detail.updatedProfile.user && typeof detail.updatedProfile.user === 'object' ? { ...detail.updatedProfile, ...detail.updatedProfile.user } : detail.updatedProfile;
      setCurrentUser((prev) => {
        if (!prev) return prev;
        const merged: UserProfile = { ...prev, ...rawPatch };
        if (merged.email && 'avatarUrl' in rawPatch) {
          const av = String(rawPatch.avatarUrl || '').trim();
          if (av) saveUserAvatarSync(merged.email, av); else clearUserAvatarSync(merged.email);
        }
        try {
          const serialized = serializeSafeStorageObject(merged as unknown as Record<string, unknown>);
          sessionStorage.setItem('quizgen_user', serialized);
          if (localStorage.getItem('quizgen_user') || localStorage.getItem('quizgen_remember_me') === 'true') localStorage.setItem('quizgen_user', serialized);
        } catch {}
        return merged;
      });
    };
    const onOpenQr = (e: Event) => { const d = (e as CustomEvent)?.detail; if (d?.order) { setIsPricingModalOpen(false); setActivePaymentOrder(d.order); } };
    const onPaySync = (e: Event) => {
      const detail = (e as CustomEvent)?.detail;
      const spec = extractPricingSpec(detail);
      if (spec.planCode || spec.voucherCode) setPricingInitialSpec(spec);
      if (detail?.refreshSubscription && currentUser?.id) void fetchSubscription(currentUser.id);
    };

    window.addEventListener('quanta:close-global-modals', closeAll);
    window.addEventListener('quanta:open-profile', openProf);
    window.addEventListener('quanta:open-pricing', openPrice);
    window.addEventListener('quanta:profile-sync', onProfSync);
    window.addEventListener('quanta:open-payment-qr', onOpenQr);
    window.addEventListener('quanta:payment-sync', onPaySync);
    return () => {
      window.removeEventListener('quanta:close-global-modals', closeAll);
      window.removeEventListener('quanta:open-profile', openProf);
      window.removeEventListener('quanta:open-pricing', openPrice);
      window.removeEventListener('quanta:profile-sync', onProfSync);
      window.removeEventListener('quanta:open-payment-qr', onOpenQr);
      window.removeEventListener('quanta:payment-sync', onPaySync);
    };
  }, [currentUser?.id, fetchSubscription, setCurrentUser, setIsPricingModalOpen, setActivePaymentOrder, setIsProfileModalOpen]);

  // Open public profile listener
  useEffect(() => {
    const onOpen = (e: CustomEvent<any>) => {
      const { email, name, isFriend, hasSentRequest } = e.detail || {};
      if (email || name) {
        setInspectedProfileUser({ email: email || '', name: name || '', ...(typeof isFriend === 'boolean' ? { explicitIsFriend: isFriend } : {}), ...(typeof hasSentRequest === 'boolean' ? { explicitHasSentRequest: hasSentRequest } : {}) });
        setInspectedIsFriend(typeof isFriend === 'boolean' ? isFriend : false);
        setInspectedHasSentRequest(typeof hasSentRequest === 'boolean' ? hasSentRequest : false);
      }
    };
    window.addEventListener('quizgen:open-profile', onOpen as EventListener);
    return () => window.removeEventListener('quizgen:open-profile', onOpen as EventListener);
  }, []);

  // Resolve friendship state
  useEffect(() => {
    if (!inspectedProfileUser || !currentUser?.email) { setInspectedIsFriend(false); setInspectedHasSentRequest(false); return; }
    const myClean = currentUser.email.toLowerCase().trim();
    const targetClean = (inspectedProfileUser.email || '').toLowerCase().trim();
    if (!targetClean || targetClean === myClean) { if (targetClean === myClean) { setInspectedIsFriend(false); setInspectedHasSentRequest(false); } return; }
    if (currentUser.role === 'student') {
      void apiClient.fetch(`${API_BASE}/student/social/overview`).then(async (res) => {
        if (!res.ok) return;
        const data = await res.json();
        const matchedFr = (Array.isArray(data?.contacts) ? data.contacts : []).some((c: any) => String(c.partnerEmail || '').toLowerCase() === targetClean);
        const matchedSent = (Array.isArray(data?.sentFriendRequests) ? data.sentFriendRequests : []).some((r: any) => String(r.receiverEmail || '').toLowerCase() === targetClean);
        setInspectedIsFriend(Boolean(inspectedProfileUser.explicitIsFriend) || matchedFr);
        setInspectedHasSentRequest(!matchedFr && (Boolean(inspectedProfileUser.explicitHasSentRequest) || matchedSent));
      }).catch(() => {});
      return;
    }
    try {
      const groups = JSON.parse(localStorage.getItem(`quizgen_qgroups_${myClean}`) || localStorage.getItem('quizgen_qgroups') || '[]');
      const isFr = Boolean(inspectedProfileUser.explicitIsFriend) || (Array.isArray(groups) && groups.some((g: any) => {
        if ((!g.isDirect && g.type !== 'direct') || g.isUnfriended) return false;
        const m = (g.members || []).map((x: any) => String(x).toLowerCase().trim());
        const o = (g.ownerEmail || '').toLowerCase().trim(), p = (g.directPartnerEmail || '').toLowerCase().trim();
        return (o === targetClean && p === myClean) || (p === targetClean && o === myClean) || (m.includes(targetClean) && m.includes(myClean));
      }));
      setInspectedIsFriend(isFr);
      if (!isFr) {
        const reqs = JSON.parse(localStorage.getItem(`quizgen_friend_requests_${myClean}`) || localStorage.getItem('quizgen_friend_requests') || '[]');
        if (Array.isArray(reqs) && reqs.some((r: any) => r.senderEmail?.toLowerCase().trim() === myClean && (r.targetEmail?.toLowerCase().trim() === targetClean || r.recipientEmail?.toLowerCase().trim() === targetClean) && r.status === 'pending')) setInspectedHasSentRequest(true);
      }
    } catch {}
  }, [inspectedProfileUser, currentUser?.email, currentUser?.role]);

  const handleStartDirectChat = (targetEmail: string) => {
    setInspectedProfileUser(null);
    if (currentUser?.role === 'student') {
      setStudentTab('groups'); setCurrentScreen('dashboard');
      setTimeout(() => window.dispatchEvent(new CustomEvent('quizgen:student-open-dm', { detail: { email: targetEmail } })), 60);
      return;
    }
    try { sessionStorage.setItem('quizgen_direct_open_chat', 'true'); sessionStorage.setItem('quizgen_target_chat_email', targetEmail); } catch {}
    setCurrentScreen('qgroup');
  };

  const handleSendFriendRequest = async (targetEmail: string, targetName?: string, targetRole?: string) => {
    try {
      const email = targetEmail.trim().toLowerCase();
      let resolvedRole = String(targetRole || '').trim().toLowerCase();
      if (currentUser?.role !== 'student' && !resolvedRole) {
        try { const r = await apiClient.fetch(`${API_BASE}/auth/users/lookup?email=${encodeURIComponent(email)}&for_profile=1`); if (r.ok) resolvedRole = String((await r.json().catch(() => null))?.user?.role || '').trim().toLowerCase(); } catch {}
      }
      if (currentUser?.role === 'student' || resolvedRole === 'student') {
        const res = await apiClient.fetch(`${API_BASE}/student/social/friends/request`, {
          method: 'POST', headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ target_email: email, target_name: targetName || email.split('@')[0], target_title: resolvedRole === 'student' ? 'Sinh viên' : 'Giảng viên', sender_name: currentUser?.fullName || '', sender_title: currentUser?.role === 'student' ? 'Sinh viên' : (currentUser?.academicTitle || 'Giảng viên'), sender_avatar_url: currentUser?.avatarUrl || '' }),
        });
        const data = await res.json().catch(() => ({}));
        if (res.ok) { if (data.status === 'accepted') setInspectedIsFriend(true); else setInspectedHasSentRequest(true); window.dispatchEvent(new CustomEvent('quanta:study-groups-sync', { detail: { action: 'add_friend' } })); onShowToast('success', 'Đã gửi lời mời kết bạn', `Đã gửi lời mời tới ${targetName || targetEmail}`); }
        else onShowToast('warning', 'Không gửi được lời mời', data?.detail || 'Vui lòng thử lại.');
        return;
      }
      const cmdRes = await runCommand('qgroup.membership', { action: 'add_friend', targetEmail: email, targetName, skipVisual: true, skipNavigate: true, silentSync: true });
      if (!cmdRes.ok) { onShowToast('error', 'Lỗi', cmdRes.error || 'Không thể gửi lời mời kết bạn.'); return; }
      const list = JSON.parse(localStorage.getItem('quizgen_friend_requests') || '[]');
      list.push({ id: `req-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`, senderEmail: currentUser?.email || '', senderName: currentUser?.fullName || '', senderTitle: currentUser?.academicTitle || 'ThS.', targetEmail: email, recipientEmail: email, requestedAt: new Date().toISOString(), status: 'pending' });
      localStorage.setItem('quizgen_friend_requests', JSON.stringify(list));
      setInspectedHasSentRequest(true);
      onShowToast('success', 'Đã gửi lời mời kết bạn', `Đã gửi lời mời tới ${targetName || targetEmail}`);
    } catch { onShowToast('error', 'Lỗi', 'Không thể gửi lời mời kết bạn lúc này.'); }
  };

  const handleCancelFriendRequest = async (targetEmail: string) => {
    try {
      const email = targetEmail.trim().toLowerCase(), myEmail = (currentUser?.email || '').toLowerCase().trim();
      const ids = new Set<string>();
      const list = JSON.parse(localStorage.getItem('quizgen_friend_requests') || '[]');
      list.filter((r: any) => r.senderEmail?.toLowerCase() === myEmail && (r.targetEmail?.toLowerCase() === email || r.recipientEmail?.toLowerCase() === email)).forEach((r: any) => { if (r.id) ids.add(String(r.id)); });
      localStorage.setItem('quizgen_friend_requests', JSON.stringify(list.filter((r: any) => !(r.senderEmail?.toLowerCase() === myEmail && (r.targetEmail?.toLowerCase() === email || r.recipientEmail?.toLowerCase() === email)))));
      if (myEmail && currentUser?.role !== 'student') {
        try { const res = await apiClient.fetch(`${API_BASE}/documents/friend-requests?email=${encodeURIComponent(myEmail)}&type=sent`); if (res.ok) (await res.json()).forEach((r: any) => { if (String(r?.targetEmail || r?.recipientEmail || '').toLowerCase().trim() === email && r?.id) ids.add(String(r.id)); }); } catch {}
      }
      for (const requestId of ids) await runCommand('qgroup.membership', { action: 'cancel_friend_request', requestId, skipVisual: true, skipNavigate: true, silentSync: true });
      setInspectedHasSentRequest(false);
      onShowToast('info', 'Đã thu hồi lời mời', `Đã hủy lời mời kết bạn tới ${targetEmail}`);
    } catch {}
  };

  const handleConfirmUnfriend = async () => {
    const target = pendingUnfriendTarget; if (!target) return;
    setIsConfirmingUnfriend(true);
    try {
      const myEmail = (currentUser?.email || '').toLowerCase().trim(), cleanTarget = target.email.trim().toLowerCase();
      if (currentUser?.role === 'student') {
        const res = await apiClient.fetch(`${API_BASE}/student/social/friends/${encodeURIComponent(cleanTarget)}`, { method: 'DELETE' });
        if (!res.ok) { onShowToast('error', 'Lỗi', 'Không thể hủy kết bạn lúc này.'); return; }
        setInspectedIsFriend(false); setPendingUnfriendTarget(null);
        window.dispatchEvent(new CustomEvent('quanta:study-groups-sync', { detail: { action: 'unfriend' } }));
        onShowToast('success', 'Đã hủy kết bạn', `Đã hủy kết nối với ${target.name}.`);
        return;
      }
      const cmdRes = await runCommand('qgroup.membership', { action: 'unfriend', targetEmail: cleanTarget, targetName: target.name, skipVisual: true, skipNavigate: true, silentSync: true });
      if (!cmdRes.ok) { onShowToast('error', 'Lỗi', cmdRes.error || 'Không thể hủy kết bạn lúc này.'); return; }
      const raw = localStorage.getItem(`quizgen_qgroups_${myEmail}`) || localStorage.getItem('quizgen_qgroups');
      if (raw) {
        const next = JSON.parse(raw).map((g: any) => {
          if (!g.isDirect && g.type !== 'direct') return g;
          const m = (g.members || []).map((x: any) => String(x).toLowerCase().trim());
          const o = (g.ownerEmail || '').toLowerCase().trim(), p = (g.directPartnerEmail || '').toLowerCase().trim();
          return ((o === cleanTarget || p === cleanTarget || m.includes(cleanTarget)) && (o === myEmail || p === myEmail || m.includes(myEmail))) ? { ...g, isUnfriended: true } : g;
        });
        localStorage.setItem(`quizgen_qgroups_${myEmail}`, JSON.stringify(next));
        localStorage.setItem('quizgen_qgroups', JSON.stringify(next));
      }
      setInspectedIsFriend(false); setPendingUnfriendTarget(null);
      onShowToast('success', 'Đã hủy kết bạn', `Đã hủy kết nối đồng nghiệp với ${target.name}.`);
    } catch { onShowToast('error', 'Lỗi', 'Không thể hủy kết bạn lúc này.'); }
    finally { setIsConfirmingUnfriend(false); }
  };

  return {
    inspectedProfileUser, setInspectedProfileUser, inspectedIsFriend, inspectedHasSentRequest,
    pendingUnfriendTarget, setPendingUnfriendTarget, isConfirmingUnfriend,
    profileInitialTab, setProfileInitialTab, pricingInitialSpec, setPricingInitialSpec,
    handleStartDirectChat, handleSendFriendRequest, handleCancelFriendRequest, handleConfirmUnfriend,
  };
}
