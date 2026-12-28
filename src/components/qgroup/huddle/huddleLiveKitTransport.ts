import React from 'react';
import { ringtoneManager } from '../../../utils/huddleRingtone';
import { connectLiveKitHuddle, type LiveKitHuddleController } from '../livekitHuddleClient';
import type { HuddleConnectionStatus, HuddlePeer, HuddlePeerState } from './huddleTypes';

export interface StartLiveKitTransportArgs {
  wsUrl: string;
  livekitUrl: string;
  livekitToken: string;
  activeDeviceId: string;
  isCancelled: () => boolean;
  isDirectCallRef: React.MutableRefObject<boolean>;
  isMutedRef: React.MutableRefObject<boolean>;
  wsRef: React.MutableRefObject<WebSocket | null>;
  livekitCtrlRef: React.MutableRefObject<LiveKitHuddleController | null>;
  remoteAudioContainerRef: React.MutableRefObject<HTMLDivElement | null>;
  onScheduleReconnect: (fn: () => void, delayMs: number) => void;
  triggerRingOnce: () => void;
  setActivePeers: React.Dispatch<React.SetStateAction<HuddlePeer[]>>;
  setPeerStates: React.Dispatch<React.SetStateAction<Record<string, HuddlePeerState>>>;
  setNeedsAudioGesture: React.Dispatch<React.SetStateAction<boolean>>;
  setIsSpeaking: React.Dispatch<React.SetStateAction<boolean>>;
  setInputLevel: React.Dispatch<React.SetStateAction<number>>;
  setConnectionStatus: React.Dispatch<React.SetStateAction<HuddleConnectionStatus>>;
  setErrorMessage: React.Dispatch<React.SetStateAction<string | null>>;
  onClose: () => void;
}

export async function startLiveKitTransport(args: StartLiveKitTransportArgs): Promise<void> {
  const {
    wsUrl,
    livekitUrl,
    livekitToken,
    activeDeviceId,
    isCancelled,
    isDirectCallRef,
    isMutedRef,
    wsRef,
    livekitCtrlRef,
    remoteAudioContainerRef,
    onScheduleReconnect,
    triggerRingOnce,
    setActivePeers,
    setPeerStates,
    setNeedsAudioGesture,
    setIsSpeaking,
    setInputLevel,
    setConnectionStatus,
    setErrorMessage,
    onClose,
  } = args;

  let heartbeatTimer: number | null = null;
  let reconnectAttempts = 0;

  const connectPresenceSocket = () => {
    if (isCancelled()) return;
    const ws = new WebSocket(wsUrl);
    wsRef.current = ws;

    ws.onopen = () => {
      if (isCancelled()) {
        ws.close();
        return;
      }
      reconnectAttempts = 0;
      if (heartbeatTimer !== null) window.clearInterval(heartbeatTimer);
      heartbeatTimer = window.setInterval(() => {
        if (ws.readyState === WebSocket.OPEN) {
          try {
            ws.send(JSON.stringify({ type: 'ping' }));
          } catch {}
        }
      }, 7000);
    };

    ws.onmessage = (event) => {
      try {
        const data = JSON.parse(event.data);
        const msgType = data.type;
        if (msgType === 'ping' && ws.readyState === WebSocket.OPEN) {
          ws.send(JSON.stringify({ type: 'pong' }));
          return;
        }
        if (msgType === 'room_state') {
          const serverPeers = Array.isArray(data.peers) ? data.peers : [];
          if (serverPeers.length === 0) {
            triggerRingOnce();
          } else {
            ringtoneManager.stop();
          }
          return;
        }
        if (msgType === 'call_declined') {
          ringtoneManager.stop();
          setErrorMessage('Đồng nghiệp hiện đang bận hoặc đã từ chối cuộc gọi.');
          if (isDirectCallRef.current) {
            window.setTimeout(() => {
              if (!isCancelled()) onClose();
            }, 1800);
          }
        } else if (msgType === 'call_missed') {
          ringtoneManager.stop();
          setErrorMessage('Không có phản hồi — cuộc gọi đã kết thúc.');
          if (isDirectCallRef.current) {
            window.setTimeout(() => {
              if (!isCancelled()) onClose();
            }, 1800);
          }
        } else if (msgType === 'call_ended') {
          ringtoneManager.stop();
          setErrorMessage('Cuộc gọi đã kết thúc.');
          if (isDirectCallRef.current) {
            window.setTimeout(() => {
              if (!isCancelled()) onClose();
            }, 1500);
          }
        } else if (msgType === 'peer_left' && data.callEnded && isDirectCallRef.current) {
          setErrorMessage('Đối phương đã rời khỏi cuộc gọi 1-1.');
          window.setTimeout(() => {
            if (!isCancelled()) onClose();
          }, 1500);
        }
      } catch {}
    };

    ws.onclose = () => {
      if (heartbeatTimer !== null) {
        window.clearInterval(heartbeatTimer);
        heartbeatTimer = null;
      }
      if (!isCancelled() && reconnectAttempts < 4) {
        reconnectAttempts += 1;
        onScheduleReconnect(connectPresenceSocket, 1500 * reconnectAttempts);
      }
    };
  };
  connectPresenceSocket();

  const lkCtrl = await connectLiveKitHuddle({
    url: livekitUrl,
    token: livekitToken,
    selectedDeviceId: activeDeviceId,
    getAudioContainer: () => remoteAudioContainerRef.current,
    onPeersChanged: (lkPeers) => {
      if (isCancelled()) return;
      if (lkPeers.length > 0) {
        ringtoneManager.stop();
        setErrorMessage(null);
      }
      setActivePeers(lkPeers);
      setPeerStates(() => {
        const next: Record<string, HuddlePeerState> = {};
        lkPeers.forEach((p) => {
          next[p.peerId] = 'connected';
        });
        return next;
      });
    },
    onAudioBlockedChange: (blocked) => {
      if (!isCancelled()) setNeedsAudioGesture(blocked);
    },
    onLocalSpeakingChange: (speaking, level) => {
      if (isCancelled()) return;
      setIsSpeaking(speaking && !isMutedRef.current);
      setInputLevel(level);
    },
    onDisconnected: () => {
      if (wsRef.current && wsRef.current.readyState <= WebSocket.OPEN) {
        try {
          wsRef.current.close();
        } catch {}
      }
      if (!isCancelled()) setConnectionStatus('error');
    },
  });

  if (isCancelled()) {
    await lkCtrl.disconnect().catch(() => {});
    return;
  }
  livekitCtrlRef.current = lkCtrl;
  setConnectionStatus('connected');
}
