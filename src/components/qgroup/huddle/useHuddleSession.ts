import { useState, useEffect, useRef, useMemo } from 'react';
import type { QGroup, UserProfile } from '../../../types';
import apiClient, { API_BASE, resolveApiUrl, resolveWsUrl } from '../../../services/apiClient';
import { validateTrustedWsUrl } from '../../../utils/securitySanitizer';
import { ringtoneManager } from '../../../utils/huddleRingtone';
import { getCanonicalHuddleRoomId, type TargetHuddleSession } from '../../../utils/huddleRoomId';
import { getOptimalAudioDeviceId } from '../../../utils/audioDeviceManager';
import type { HuddlePeerMesh } from '../huddleAudioEngine';
import type { LiveKitHuddleController } from '../livekitHuddleClient';
import { resolveChatDisplayInfo } from '../chatUtils';
import {
  resolveHuddlePartnerAndMembers,
  type HuddleConnectionStatus,
  type HuddlePeer,
  type HuddlePeerState,
  type HuddleTransportMode,
} from './huddleTypes';
import { startLiveKitTransport } from './huddleLiveKitTransport';
import { startMeshTransport } from './huddleMeshTransport';
import { useHuddleMic } from './useHuddleMic';

interface UseHuddleSessionArgs {
  group?: QGroup | null;
  session?: TargetHuddleSession | null;
  currentUser?: UserProfile | null;
  onClose: () => void;
}

export function useHuddleSession({ group, session, currentUser, onClose }: UseHuddleSessionArgs) {
  const [isMuted, setIsMuted] = useState(false);
  const [isSpeaking, setIsSpeaking] = useState(false);
  const [activePeers, setActivePeers] = useState<HuddlePeer[]>([]);
  const [peerStates, setPeerStates] = useState<Record<string, HuddlePeerState>>({});
  const [connectionStatus, setConnectionStatus] = useState<HuddleConnectionStatus>('connecting');
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [needsAudioGesture, setNeedsAudioGesture] = useState(false);
  const [, setInputLevel] = useState<number>(0);
  const [, setRxAudioPeers] = useState<Record<string, boolean>>({});
  const [transportMode, setTransportMode] = useState<HuddleTransportMode>('mesh');

  const remoteAudioContainerRef = useRef<HTMLDivElement | null>(null);
  const localStreamRef = useRef<MediaStream | null>(null);
  const wsRef = useRef<WebSocket | null>(null);
  const peerMeshRef = useRef<HuddlePeerMesh | null>(null);
  const livekitCtrlRef = useRef<LiveKitHuddleController | null>(null);
  const isLiveKitModeRef = useRef<boolean>(false);
  const activePeerIdsRef = useRef<string[]>([]);
  const rxConfirmedByRemoteRef = useRef<Set<string>>(new Set());
  const lastSpeakingEmitRef = useRef<number>(0);
  const audioContextRef = useRef<AudioContext | null>(null);
  const srcNodeRef = useRef<MediaStreamAudioSourceNode | null>(null);
  const analyserRef = useRef<AnalyserNode | null>(null);
  const processorRef = useRef<ScriptProcessorNode | null>(null);
  const animFrameRef = useRef<number | null>(null);
  const isMutedRef = useRef(false);
  const peerPlayTimesRef = useRef<Record<string, number>>({});
  const lastSpokeTimeRef = useRef(0);
  const speakingTimersRef = useRef<Record<string, number>>({});

  useEffect(() => {
    isMutedRef.current = isMuted;
  }, [isMuted]);

  const mic = useHuddleMic({
    isMutedRef,
    livekitCtrlRef,
    audioContextRef,
    peerMeshRef,
    srcNodeRef,
    analyserRef,
    processorRef,
    localStreamRef,
    setNeedsAudioGesture,
  });

  const myEmail = (currentUser?.email || 'user').trim().toLowerCase();
  const myName = currentUser?.fullName || 'Giảng viên';
  const myPeerId = useMemo(() => `${myEmail}_${Math.random().toString(36).substring(2, 8)}`, [myEmail]);

  const resolvedChatInfo = useMemo(() => (group ? resolveChatDisplayInfo(group, myEmail) : null), [group, myEmail]);
  const isDirectCall = Boolean(session ? session.isDirect : group?.isDirect || group?.type === 'direct');
  const displayGroupName =
    (isDirectCall ? resolvedChatInfo?.displayName : undefined) ||
    session?.groupName || group?.name || session?.callerName || 'Cuộc gọi Huddle';
  const displayPartnerName =
    (isDirectCall ? resolvedChatInfo?.displayName : undefined) ||
    session?.directPartnerName ||
    (session?.callerEmail && session.callerEmail.toLowerCase() !== myEmail ? session.callerName : undefined) ||
    group?.directPartnerName || displayGroupName;

  const isDirectCallRef = useRef(isDirectCall);
  isDirectCallRef.current = isDirectCall;
  const displayGroupNameRef = useRef(displayGroupName);
  displayGroupNameRef.current = displayGroupName;
  const groupRef = useRef(group);
  groupRef.current = group;
  const sessionRef = useRef(session);
  sessionRef.current = session;

  const normalizedRoomId = useMemo(() => {
    if (session?.roomId) return session.roomId.trim().toLowerCase();
    if (group) return getCanonicalHuddleRoomId(group);
    return 'huddle_room';
  }, [session?.roomId, group]);

  const displayPeers = useMemo(() => {
    if (isDirectCall) {
      const map = new Map<string, HuddlePeer>();
      activePeers.forEach((p) => {
        if (!p.peerId || p.peerId.toLowerCase() === myPeerId.toLowerCase()) return;
        map.set((p.email || p.name || p.peerId).trim().toLowerCase(), p);
      });
      return Array.from(map.values());
    }
    return activePeers.filter((p) => p.peerId && p.peerId.toLowerCase() !== myPeerId.toLowerCase());
  }, [activePeers, isDirectCall, myPeerId]);

  useEffect(() => {
    let isCancelled = false;
    let hasRung = false;
    let reconnectTimer: number | null = null;
    const scheduleReconnect = (fn: () => void, delayMs: number) => {
      reconnectTimer = window.setTimeout(() => { reconnectTimer = null; fn(); }, delayMs);
    };

    const startHuddle = async () => {
      try {
        let activeDeviceId = mic.selectedDeviceIdRef.current;
        if (!activeDeviceId) {
          try {
            const optimal = await getOptimalAudioDeviceId();
            if (optimal?.deviceId) {
              activeDeviceId = optimal.deviceId;
              if (!isCancelled) mic.setSelectedDeviceId(activeDeviceId);
            }
          } catch {}
        }

        const audioConstraints: MediaTrackConstraints = { echoCancellation: true, noiseSuppression: true, autoGainControl: true };
        if (activeDeviceId) audioConstraints.deviceId = { exact: activeDeviceId };

        let stream: MediaStream;
        try { stream = await navigator.mediaDevices.getUserMedia({ audio: audioConstraints }); }
        catch { stream = await navigator.mediaDevices.getUserMedia({ audio: true }); }
        if (isCancelled) { stream.getTracks().forEach((t) => t.stop()); return; }
        localStreamRef.current = stream;

        try {
          const devices = await navigator.mediaDevices.enumerateDevices();
          const inputs = devices.filter((d) => d.kind === 'audioinput').map((d, i) => ({ deviceId: d.deviceId, label: d.label || `Microphone ${i + 1}` }));
          if (inputs.length > 0) mic.setAudioDevices(inputs);
        } catch {}

        const { actualPartnerEmail, allMembers } = resolveHuddlePartnerAndMembers(groupRef.current, sessionRef.current, myEmail);
        const triggerRingOnce = () => {
          if (hasRung || isCancelled) return;
          hasRung = true;
          apiClient
            .fetch(`${API_BASE}/huddle/ring`, {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({
                roomId: normalizedRoomId,
                groupId: sessionRef.current?.groupId || groupRef.current?.id || normalizedRoomId,
                callerName: myName, callerEmail: myEmail, groupName: displayGroupNameRef.current,
                isDirect: isDirectCallRef.current, directPartnerEmail: actualPartnerEmail, members: allMembers,
              }),
            })
            .then(async (res) => {
              if (res.status === 409) {
                const body = await res.json().catch(() => ({}));
                ringtoneManager.stop();
                if (!isCancelled) {
                  setConnectionStatus('error');
                  setErrorMessage(body?.message || 'Người nhận hiện đang bận trong một cuộc gọi Huddle khác.');
                  if (isDirectCallRef.current) window.setTimeout(() => { if (!isCancelled) onClose(); }, 1800);
                }
              }
            })
            .catch(() => {});
          void ringtoneManager.playSingleNotificationChime(`ring_${normalizedRoomId}`);
        };

        let leaveToken = '';
        const sendBeaconLeave = () => {
          try {
            const payload = JSON.stringify({ roomId: normalizedRoomId, clientId: myPeerId, email: myEmail, leaveToken });
            navigator.sendBeacon?.(resolveApiUrl('/api/v1/huddle/beacon-leave'), new Blob([payload], { type: 'application/json' }));
          } catch {}
        };
        window.addEventListener('pagehide', sendBeaconLeave);
        window.addEventListener('beforeunload', sendBeaconLeave);
        (window as any).__huddleBeaconLeave = sendBeaconLeave;

        let tokenData: { mode?: string; url?: string; token?: string; leaveToken?: string } = { mode: 'mesh' };
        try {
          const tokRes = await apiClient.fetch(`${API_BASE}/huddle/token`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ roomId: normalizedRoomId, clientId: myPeerId, name: myName, isDirect: isDirectCall, directPartnerEmail: actualPartnerEmail, members: allMembers }),
          });
          if (tokRes.status === 401 || tokRes.status === 403 || tokRes.status === 409) {
            const errBody = await tokRes.json().catch(() => ({}));
            stream.getTracks().forEach((t) => t.stop());
            setConnectionStatus('error');
            setErrorMessage(errBody?.detail || errBody?.message || 'Bạn không thể tham gia cuộc gọi Huddle này.');
            return;
          }
          if (tokRes.ok) {
            tokenData = await tokRes.json();
            if (tokenData.leaveToken) leaveToken = tokenData.leaveToken;
          }
        } catch {}
        if (isCancelled) { stream.getTracks().forEach((t) => t.stop()); return; }

        const accessToken = apiClient.getAccessToken() || '';
        const wsUrl = validateTrustedWsUrl(resolveWsUrl(`/ws/huddle/${encodeURIComponent(normalizedRoomId)}?email=${encodeURIComponent(myEmail)}&name=${encodeURIComponent(myName)}&client_id=${encodeURIComponent(myPeerId)}&token=${encodeURIComponent(accessToken)}`));

        if (tokenData.mode === 'livekit' && tokenData.url && tokenData.token) {
          isLiveKitModeRef.current = true;
          setTransportMode('livekit');
          stream.getTracks().forEach((t) => t.stop());
          localStreamRef.current = null;
          await startLiveKitTransport({
            wsUrl, livekitUrl: tokenData.url, livekitToken: tokenData.token, activeDeviceId,
            isCancelled: () => isCancelled, isDirectCallRef, isMutedRef, wsRef, livekitCtrlRef,
            remoteAudioContainerRef, onScheduleReconnect: scheduleReconnect, triggerRingOnce,
            setActivePeers, setPeerStates, setNeedsAudioGesture, setIsSpeaking, setInputLevel,
            setConnectionStatus, setErrorMessage, onClose,
          });
          return;
        }

        isLiveKitModeRef.current = false;
        setTransportMode('mesh');
        startMeshTransport({
          stream, wsUrl, myPeerId, isDirectCall, isCancelled: () => isCancelled,
          isDirectCallRef, isMutedRef, localStreamRef, remoteAudioContainerRef, wsRef,
          peerMeshRef, activePeerIdsRef, rxConfirmedByRemoteRef, lastSpeakingEmitRef,
          audioContextRef, srcNodeRef, analyserRef, processorRef, animFrameRef,
          peerPlayTimesRef, lastSpokeTimeRef, speakingTimersRef,
          onScheduleReconnect: scheduleReconnect, triggerRingOnce,
          setActivePeers, setPeerStates, setRxAudioPeers, setNeedsAudioGesture,
          setIsSpeaking, setInputLevel, setConnectionStatus, setErrorMessage, onClose,
        });
      } catch (err: any) {
        if (!isCancelled) {
          setConnectionStatus('error');
          setErrorMessage(
            err.name === 'NotAllowedError'
              ? 'Quyền truy cập micro đã bị từ chối. Vui lòng cho phép quyền micro trên trình duyệt.'
              : 'Không thể khởi động thiết bị âm thanh trên máy tính.'
          );
        }
      }
    };

    void startHuddle();

    return () => {
      isCancelled = true;
      ringtoneManager.stop();
      const beaconFn = (window as any).__huddleBeaconLeave;
      if (beaconFn) {
        window.removeEventListener('pagehide', beaconFn);
        window.removeEventListener('beforeunload', beaconFn);
        delete (window as any).__huddleBeaconLeave;
      }
      if (reconnectTimer !== null) { window.clearTimeout(reconnectTimer); reconnectTimer = null; }
      if (livekitCtrlRef.current) { void livekitCtrlRef.current.disconnect().catch(() => {}); livekitCtrlRef.current = null; }
      isLiveKitModeRef.current = false;
      peerMeshRef.current?.closeAll();
      peerMeshRef.current = null;
      activePeerIdsRef.current = [];
      if (wsRef.current) { try { wsRef.current.close(); } catch {} wsRef.current = null; }

      const { actualPartnerEmail } = resolveHuddlePartnerAndMembers(groupRef.current, sessionRef.current, myEmail);
      apiClient
        .fetch(`${API_BASE}/huddle/dismiss`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            roomId: normalizedRoomId, clientId: myPeerId, email: myEmail,
            isDirect: isDirectCallRef.current, callerEmail: myEmail, directPartnerEmail: actualPartnerEmail, action: 'leave',
          }),
        })
        .then(() => window.dispatchEvent(new CustomEvent('quizgen:huddle-ended')))
        .catch(() => {});

      if (animFrameRef.current) cancelAnimationFrame(animFrameRef.current);
      if (processorRef.current) { try { processorRef.current.disconnect(); processorRef.current.onaudioprocess = null; } catch {} }
      if (audioContextRef.current) audioContextRef.current.close().catch(() => {});
      localStreamRef.current?.getTracks().forEach((t) => t.stop());
      Object.values(speakingTimersRef.current).forEach((t) => clearTimeout(t));
      speakingTimersRef.current = {};
      peerPlayTimesRef.current = {};
      rxConfirmedByRemoteRef.current.clear();
    };
  }, [normalizedRoomId, myEmail, myName, myPeerId]);

  const toggleMute = () => {
    mic.unlockAudio();
    const nextMuted = !isMuted;
    setIsMuted(nextMuted);
    if (livekitCtrlRef.current) { void livekitCtrlRef.current.setMuted(nextMuted); return; }
    if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
      try { wsRef.current.send(JSON.stringify({ type: 'mute_state', isMuted: nextMuted })); } catch {}
    }
    const audioTrack = localStreamRef.current?.getAudioTracks()[0];
    if (audioTrack) audioTrack.enabled = !nextMuted;
  };

  return {
    myEmail, myName, isMuted, isSpeaking, peerStates, connectionStatus, errorMessage,
    needsAudioGesture, audioDevices: mic.audioDevices, selectedDeviceId: mic.selectedDeviceId,
    transportMode, resolvedChatInfo, isDirectCall, displayGroupName, displayPartnerName,
    displayPeers, remoteAudioContainerRef, unlockAudio: mic.unlockAudio,
    handleSwitchMicrophone: mic.handleSwitchMicrophone, toggleMute,
  };
}
