import React from 'react';
import { ringtoneManager } from '../../../utils/huddleRingtone';
import {
  createHuddlePeerMesh,
  encodeWidebandPcmBase64,
  playWidebandPcmPacket,
  type HuddlePeerMesh,
} from '../huddleAudioEngine';
import type { HuddleConnectionStatus, HuddlePeer, HuddlePeerState } from './huddleTypes';

export interface StartMeshTransportArgs {
  stream: MediaStream;
  wsUrl: string;
  myPeerId: string;
  isDirectCall: boolean;
  isCancelled: () => boolean;
  isDirectCallRef: React.MutableRefObject<boolean>;
  isMutedRef: React.MutableRefObject<boolean>;
  localStreamRef: React.MutableRefObject<MediaStream | null>;
  remoteAudioContainerRef: React.MutableRefObject<HTMLDivElement | null>;
  wsRef: React.MutableRefObject<WebSocket | null>;
  peerMeshRef: React.MutableRefObject<HuddlePeerMesh | null>;
  activePeerIdsRef: React.MutableRefObject<string[]>;
  rxConfirmedByRemoteRef: React.MutableRefObject<Set<string>>;
  lastSpeakingEmitRef: React.MutableRefObject<number>;
  audioContextRef: React.MutableRefObject<AudioContext | null>;
  srcNodeRef: React.MutableRefObject<MediaStreamAudioSourceNode | null>;
  analyserRef: React.MutableRefObject<AnalyserNode | null>;
  processorRef: React.MutableRefObject<ScriptProcessorNode | null>;
  animFrameRef: React.MutableRefObject<number | null>;
  peerPlayTimesRef: React.MutableRefObject<Record<string, number>>;
  lastSpokeTimeRef: React.MutableRefObject<number>;
  speakingTimersRef: React.MutableRefObject<Record<string, number>>;
  onScheduleReconnect: (fn: () => void, delayMs: number) => void;
  triggerRingOnce: () => void;
  setActivePeers: React.Dispatch<React.SetStateAction<HuddlePeer[]>>;
  setPeerStates: React.Dispatch<React.SetStateAction<Record<string, HuddlePeerState>>>;
  setRxAudioPeers: React.Dispatch<React.SetStateAction<Record<string, boolean>>>;
  setNeedsAudioGesture: React.Dispatch<React.SetStateAction<boolean>>;
  setIsSpeaking: React.Dispatch<React.SetStateAction<boolean>>;
  setInputLevel: React.Dispatch<React.SetStateAction<number>>;
  setConnectionStatus: React.Dispatch<React.SetStateAction<HuddleConnectionStatus>>;
  setErrorMessage: React.Dispatch<React.SetStateAction<string | null>>;
  onClose: () => void;
}

export function startMeshTransport(args: StartMeshTransportArgs): void {
  const {
    stream,
    wsUrl,
    myPeerId,
    isDirectCall,
    isCancelled,
    isDirectCallRef,
    isMutedRef,
    localStreamRef,
    remoteAudioContainerRef,
    wsRef,
    peerMeshRef,
    activePeerIdsRef,
    rxConfirmedByRemoteRef,
    lastSpeakingEmitRef,
    audioContextRef,
    srcNodeRef,
    analyserRef,
    processorRef,
    animFrameRef,
    peerPlayTimesRef,
    lastSpokeTimeRef,
    speakingTimersRef,
    onScheduleReconnect,
    triggerRingOnce,
    setActivePeers,
    setPeerStates,
    setRxAudioPeers,
    setNeedsAudioGesture,
    setIsSpeaking,
    setInputLevel,
    setConnectionStatus,
    setErrorMessage,
    onClose,
  } = args;

  const AudioCtxClass = window.AudioContext || (window as any).webkitAudioContext;
  if (!AudioCtxClass) {
    throw new Error('Trình duyệt không hỗ trợ Web Audio');
  }
  const ctx = new AudioCtxClass();
  audioContextRef.current = ctx;

  const resumeAudio = () => {
    if (ctx.state === 'suspended') {
      ctx.resume().catch(() => {});
    }
  };
  resumeAudio();
  window.addEventListener('click', resumeAudio, { passive: true });
  window.addEventListener('touchstart', resumeAudio, { passive: true });
  window.addEventListener('keydown', resumeAudio, { passive: true });

  const srcNode = ctx.createMediaStreamSource(stream);
  srcNodeRef.current = srcNode;

  const analyser = ctx.createAnalyser();
  analyser.fftSize = 64;
  analyserRef.current = analyser;
  srcNode.connect(analyser);

  const processorNode = ctx.createScriptProcessor(4096, 1, 1);
  processorRef.current = processorNode;
  (window as any).__huddleProcessor = processorNode;
  srcNode.connect(processorNode);

  const silentGain = ctx.createGain();
  silentGain.gain.value = 0;
  processorNode.connect(silentGain);
  silentGain.connect(ctx.destination);

  const dataArray = new Uint8Array(analyser.frequencyBinCount);
  const checkVoice = () => {
    if (isCancelled()) return;
    const isAudioBlocked =
      ctx.state === 'suspended' || Boolean(peerMeshRef.current?.hasAnyBlockedAudio());
    setNeedsAudioGesture(isAudioBlocked);

    analyser.getByteFrequencyData(dataArray);
    let sum = 0;
    for (let i = 0; i < dataArray.length; i++) sum += dataArray[i];
    const avg = sum / dataArray.length;

    const level = Math.min(100, Math.round((avg / 50) * 100));
    setInputLevel(level);
    setIsSpeaking((avg > 6 || level > 10) && !isMutedRef.current);
    animFrameRef.current = requestAnimationFrame(checkVoice);
  };
  animFrameRef.current = requestAnimationFrame(checkVoice);

  const peerMesh = createHuddlePeerMesh({
    getLocalStream: () => localStreamRef.current,
    getAudioContainer: () => remoteAudioContainerRef.current,
    onPeerConnected: (connectedPeerId) => {
      setPeerStates((prev) => ({ ...prev, [connectedPeerId]: 'connected' }));
    },
    onPlaybackBlocked: () => setNeedsAudioGesture(true),
    onRxFlowingChange: (peerId, flowing) => {
      setRxAudioPeers((prev) => ({ ...prev, [peerId]: flowing }));
      if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
        try {
          wsRef.current.send(
            JSON.stringify({ type: 'webrtc_rx_ready', target: peerId, ready: flowing })
          );
        } catch {}
      }
    },
  });
  peerMeshRef.current = peerMesh;

  processorNode.onaudioprocess = (e) => {
    if (isCancelled() || isMutedRef.current || !wsRef.current || wsRef.current.readyState !== WebSocket.OPEN) {
      return;
    }
    const currentPeerIds = activePeerIdsRef.current;
    if (currentPeerIds.length === 0) return;

    const input = e.inputBuffer.getChannelData(0);
    let sumSquares = 0;
    for (let i = 0; i < input.length; i++) sumSquares += input[i] * input[i];
    const rms = Math.sqrt(sumSquares / input.length);
    const nowMs = Date.now();
    if (rms > 0.0003) lastSpokeTimeRef.current = nowMs;
    const shouldTransmit = !isMutedRef.current && (nowMs - lastSpokeTimeRef.current < 2500 || rms > 0.00025);

    const allReceiversVerifiedWebRtc =
      currentPeerIds.length > 0 &&
      currentPeerIds.every((id) => rxConfirmedByRemoteRef.current.has(id));

    if (allReceiversVerifiedWebRtc) {
      if (nowMs - lastSpeakingEmitRef.current > 280) {
        lastSpeakingEmitRef.current = nowMs;
        try {
          wsRef.current.send(JSON.stringify({ type: 'speaking', isSpeaking: shouldTransmit && rms > 0.0004 }));
        } catch {}
      }
      return;
    }
    if (!shouldTransmit) return;

    wsRef.current.send(
      JSON.stringify({
        type: 'voice_data',
        data: encodeWidebandPcmBase64(input, ctx.sampleRate, 20000),
        sampleRate: 20000,
        isSpeaking: true,
      })
    );
  };

  let heartbeatTimer: number | null = null;
  let reconnectAttempts = 0;

  const connectSignalingSocket = () => {
    if (isCancelled()) return;
    const ws = new WebSocket(wsUrl);
    wsRef.current = ws;

    ws.onopen = () => {
      if (isCancelled()) {
        ws.close();
        return;
      }
      reconnectAttempts = 0;
      setConnectionStatus('connected');
      setErrorMessage(null);
      if (heartbeatTimer !== null) window.clearInterval(heartbeatTimer);
      heartbeatTimer = window.setInterval(() => {
        if (ws.readyState === WebSocket.OPEN) {
          try {
            ws.send(JSON.stringify({ type: 'ping' }));
          } catch {}
        }
      }, 7000);
    };

    ws.onmessage = async (event) => {
      try {
        const data = JSON.parse(event.data);
        const msgType = data.type;
        if (msgType === 'ping' || msgType === 'pong') {
          if (msgType === 'ping' && ws.readyState === WebSocket.OPEN) {
            ws.send(JSON.stringify({ type: 'pong' }));
          }
          return;
        }
        const fromPeer = String(data.from || '').trim().toLowerCase();

        if (msgType === 'offer' || msgType === 'answer' || msgType === 'candidate') {
          await peerMesh.handleSignal(data, myPeerId, ws);
          return;
        }
        if (msgType === 'webrtc_rx_ready') {
          if (data.ready) rxConfirmedByRemoteRef.current.add(fromPeer);
          else rxConfirmedByRemoteRef.current.delete(fromPeer);
          return;
        }
        if (msgType === 'call_declined' || msgType === 'call_missed' || msgType === 'call_ended') {
          ringtoneManager.stop();
          const msg =
            msgType === 'call_declined'
              ? 'Đồng nghiệp hiện đang bận hoặc đã từ chối cuộc gọi.'
              : msgType === 'call_missed'
                ? 'Không có phản hồi — cuộc gọi đã kết thúc.'
                : 'Cuộc gọi đã kết thúc.';
          setErrorMessage(msg);
          if (isDirectCallRef.current) {
            window.setTimeout(() => {
              if (!isCancelled()) onClose();
            }, msgType === 'call_ended' ? 1500 : 1800);
          }
          return;
        }
        if (msgType === 'room_state') {
          const peers = data.peers || [];
          setActivePeers(peers);
          activePeerIdsRef.current = peers.map((p: any) => String(p.peerId || '').toLowerCase());
          if (peers.length === 0) triggerRingOnce();
          else ringtoneManager.stop();
          peers.forEach((p: any) => {
            const pid = String(p.peerId || '').toLowerCase();
            setPeerStates((prev) => ({ ...prev, [pid]: 'connecting' }));
            peerMesh.ensurePeer(pid, myPeerId, ws);
          });
          setConnectionStatus('connected');
        } else if (msgType === 'peer_joined') {
          ringtoneManager.stop();
          const pid = String(data.peerId || '').toLowerCase();
          setActivePeers((prev) =>
            prev.some((p) => p.peerId.toLowerCase() === pid)
              ? prev
              : [...prev, { peerId: pid, name: data.name, email: data.email }]
          );
          if (!activePeerIdsRef.current.includes(pid)) {
            activePeerIdsRef.current = [...activePeerIdsRef.current, pid];
          }
          setPeerStates((prev) => ({ ...prev, [pid]: 'connecting' }));
          peerMesh.ensurePeer(pid, myPeerId, ws);
          setConnectionStatus('connected');
        } else if (msgType === 'peer_left') {
          const leftId = String(data.peerId || '').toLowerCase();
          peerMesh.removePeer(leftId);
          rxConfirmedByRemoteRef.current.delete(leftId);
          delete peerPlayTimesRef.current[leftId];
          activePeerIdsRef.current = activePeerIdsRef.current.filter((id) => id !== leftId);
          setActivePeers((prev) => prev.filter((p) => p.peerId.toLowerCase() !== leftId));
          setPeerStates((prev) => {
            const next = { ...prev };
            delete next[leftId];
            return next;
          });
          setRxAudioPeers((prev) => {
            const next = { ...prev };
            delete next[leftId];
            return next;
          });
          if (data.callEnded && isDirectCall) {
            setErrorMessage('Đối phương đã rời khỏi cuộc gọi 1-1.');
          }
        } else if (msgType === 'voice_data' && data.data) {
          if (fromPeer === myPeerId.toLowerCase()) return;
          setPeerStates((prev) => ({ ...prev, [fromPeer]: 'connected' }));
          setConnectionStatus('connected');
          setActivePeers((prev) =>
            prev.map((p) => (p.peerId.toLowerCase() === fromPeer ? { ...p, isSpeaking: true } : p))
          );
          if (speakingTimersRef.current[fromPeer]) clearTimeout(speakingTimersRef.current[fromPeer]);
          speakingTimersRef.current[fromPeer] = window.setTimeout(() => {
            setActivePeers((prev) =>
              prev.map((p) => (p.peerId.toLowerCase() === fromPeer ? { ...p, isSpeaking: false } : p))
            );
          }, 400);
          if (peerMesh.isPeerRxFlowing(fromPeer)) return;
          try {
            const playCtx = audioContextRef.current;
            if (playCtx) {
              playWidebandPcmPacket(playCtx, data.data, data.sampleRate || 20000, fromPeer, peerPlayTimesRef.current);
            }
          } catch (e) {
            console.warn('[AudioRelay] Phát âm thanh lỗi:', e);
          }
        } else if (msgType === 'speaking') {
          setActivePeers((prev) =>
            prev.map((p) => (p.peerId.toLowerCase() === fromPeer ? { ...p, isSpeaking: Boolean(data.isSpeaking) } : p))
          );
        } else if (msgType === 'mute_state') {
          const muted = Boolean(data.isMuted);
          setActivePeers((prev) =>
            prev.map((p) =>
              p.peerId.toLowerCase() === fromPeer ? { ...p, isMuted: muted, isSpeaking: muted ? false : p.isSpeaking } : p
            )
          );
        }
      } catch (err) {
        console.error('Lỗi phân tích WebSocket message:', err);
      }
    };

    ws.onerror = () => {};

    ws.onclose = () => {
      if (heartbeatTimer !== null) {
        window.clearInterval(heartbeatTimer);
        heartbeatTimer = null;
      }
      if (isCancelled()) return;
      peerMesh.closeAll();
      rxConfirmedByRemoteRef.current.clear();
      if (reconnectAttempts < 4) {
        reconnectAttempts += 1;
        setConnectionStatus('connecting');
        onScheduleReconnect(connectSignalingSocket, 1500 * reconnectAttempts);
      } else {
        setConnectionStatus('error');
        setErrorMessage('Không thể kết nối đến máy chủ Huddle. Vui lòng thử lại sau.');
      }
    };
  };

  connectSignalingSocket();
}
