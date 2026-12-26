import React, { useState, useEffect, useRef, useMemo } from 'react';
import { Sparkles, X, Mic, MicOff, LogOut, Radio, Volume2, Users, AlertCircle, PhoneCall, Minimize2, Maximize2, Headphones } from 'lucide-react';
import { QGroup, UserProfile } from '../../types';
import apiClient, { API_BASE, resolveApiUrl, resolveWsUrl } from '../../services/apiClient';
import { validateTrustedWsUrl } from '../../utils/securitySanitizer';
import { ringtoneManager } from '../../utils/huddleRingtone';
import { getCanonicalHuddleRoomId, type TargetHuddleSession } from '../../utils/huddleRoomId';
import { getUserAvatarUrl } from '../../utils/avatarHelper';
import { resolveChatDisplayInfo } from './chatUtils';
import {
  getAvailableMicrophones,
  getOptimalAudioDeviceId,
  setPreferredAudioDeviceId,
} from '../../utils/audioDeviceManager';
import { UserAvatar } from '../common/UserAvatar';
import {
  createHuddlePeerMesh,
  encodeWidebandPcmBase64,
  playWidebandPcmPacket,
  primeHuddleAudioOutput,
  HuddlePeerMesh,
} from './huddleAudioEngine';
import {
  connectLiveKitHuddle,
  type LiveKitHuddleController,
} from './livekitHuddleClient';

const initials = (name: string) =>
  String(name || 'GV')
    .trim()
    .slice(0, 2)
    .toUpperCase();

// ── AiSummarizeModal ──────────────────────────────────────────────────────────
export const AiSummarizeModal: React.FC<{
  group: QGroup;
  onClose: () => void;
}> = ({ group, onClose }) => {
  const msgs = group.messages || [];

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center backdrop-blur-sm bg-slate-900/50 p-4"
      onClick={onClose}
    >
      <div
        className="bg-white rounded-2xl max-w-lg w-full border border-slate-200 shadow-2xl overflow-hidden p-6 space-y-4 animate-fade-in"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between pb-3 border-b border-slate-200">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-lg bg-slate-100 text-teal-700 flex items-center justify-center border border-slate-200">
              <Sparkles className="w-4 h-4 text-teal-700" />
            </div>
            <div>
              <h3 className="text-sm font-bold text-slate-900">Tóm tắt nội dung trao đổi chuyên môn</h3>
              <p className="text-[10px] text-slate-500">Kênh #{group.name}</p>
            </div>
          </div>
          <button
            data-testid="qgroup-ai-summary-close-btn"
            type="button"
            onClick={onClose}
            className="w-7 h-7 rounded-lg bg-slate-100 hover:bg-slate-200 text-slate-500 flex items-center justify-center cursor-pointer"
          >
            <X className="w-3.5 h-3.5" />
          </button>
        </div>

        <div className="space-y-3 text-xs leading-relaxed text-slate-700">
          <div className="p-3.5 rounded-xl bg-slate-50 border border-slate-200 space-y-1.5">
            <h4 className="font-semibold text-slate-900">Tổng quan kênh trao đổi</h4>
            <p>
              Kênh hiện có <strong className="text-slate-900">{msgs.length} tin nhắn</strong> thảo luận giữa các giảng viên về đề thi, ngân hàng câu hỏi và giáo trình bộ môn.
            </p>
          </div>

          <div className="space-y-2">
            <h4 className="font-semibold text-slate-900">Các điểm thảo luận chính gần đây:</h4>
            <ul className="list-disc list-inside space-y-1 text-slate-600">
              <li>Thống nhất chuẩn ma trận đề thi trắc nghiệm học kỳ mới.</li>
              <li>Tải lên và đồng bộ giáo trình tham khảo cho phân hệ RAG.</li>
              <li>Thẩm định câu hỏi các mức độ Bloom (Nhận biết, Vận dụng).</li>
            </ul>
          </div>
        </div>

        <div className="pt-2 flex justify-end">
          <button
            data-testid="qgroup-ai-summary-ack-btn"
            type="button"
            onClick={onClose}
            className="px-4 py-2 rounded-xl bg-slate-900 hover:bg-slate-800 text-white font-semibold text-xs cursor-pointer transition-colors"
          >
            Đã hiểu
          </button>
        </div>
      </div>
    </div>
  );
};

// ── HuddleCallModal (Real-time WebRTC Voice Call) ──────────────────────────────
export const HuddleCallModal: React.FC<{
  group?: QGroup | null;
  session?: TargetHuddleSession | null;
  currentUser?: UserProfile | null;
  isMinimized?: boolean;
  onToggleMinimize?: (minimized: boolean) => void;
  onClose: () => void;
}> = ({ group, session, currentUser, isMinimized = false, onToggleMinimize, onClose }) => {
  const [isMuted, setIsMuted] = useState(false);
  const [isSpeaking, setIsSpeaking] = useState(false);
  const [activePeers, setActivePeers] = useState<
    Array<{ peerId: string; name: string; email?: string; avatarUrl?: string; isSpeaking?: boolean; isMuted?: boolean; audioLevel?: number }>
  >([]);
  const [peerStates, setPeerStates] = useState<{ [peerId: string]: 'connecting' | 'connected' | 'disconnected' }>({});
  const [connectionStatus, setConnectionStatus] = useState<'connecting' | 'connected' | 'error'>('connecting');
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [needsAudioGesture, setNeedsAudioGesture] = useState(false);
  const [audioDevices, setAudioDevices] = useState<Array<{ deviceId: string; label: string }>>([]);
  const [selectedDeviceId, setSelectedDeviceId] = useState<string>('');
  const [inputLevel, setInputLevel] = useState<number>(0);
  const [rxAudioPeers, setRxAudioPeers] = useState<{ [peerId: string]: boolean }>({});
  const [transportMode, setTransportMode] = useState<'livekit' | 'mesh'>('mesh');
  const [waterRipples, setWaterRipples] = useState<
    Array<{ id: number; x: number; y: number; tone: 'me' | 'peer' }>
  >([]);

  const glassCardRef = useRef<HTMLDivElement | null>(null);
  const avatarRefs = useRef<Record<string, HTMLDivElement | null>>({});
  const knownPeerAvatarsRef = useRef<Record<string, string>>({});
  const rippleIdRef = useRef<number>(1);
  const selectedDeviceIdRef = useRef<string>('');
  selectedDeviceIdRef.current = selectedDeviceId;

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
  const peerPlayTimesRef = useRef<{ [peerId: string]: number }>({});
  const lastSpokeTimeRef = useRef(0);
  const speakingTimersRef = useRef<{ [peerId: string]: number }>({});

  const myEmail = (currentUser?.email || 'user').trim().toLowerCase();
  const myName = currentUser?.fullName || 'Giảng viên';
  const myPeerId = useMemo(
    () => `${myEmail}_${Math.random().toString(36).substring(2, 8)}`,
    [myEmail]
  );

  // Liệt kê danh sách micro trên thiết bị với bộ lọc thông minh (ưu tiên Realtek / Mic Array, loại bỏ Stereo Mix)
  useEffect(() => {
    const listDevices = async () => {
      try {
        const inputs = await getAvailableMicrophones();
        if (inputs.length > 0) {
          setAudioDevices(inputs);
          const optimal = await getOptimalAudioDeviceId();
          setSelectedDeviceId(optimal.deviceId || inputs[0].deviceId);
        }
      } catch (e) {
        console.warn('Lỗi liệt kê microphone:', e);
      }
    };
    void listDevices();
  }, []);

  // Đồng bộ ref isMuted
  useEffect(() => {
    isMutedRef.current = isMuted;
  }, [isMuted]);

  const resolvedChatInfo = useMemo(
    () => (group ? resolveChatDisplayInfo(group, myEmail) : null),
    [group, myEmail]
  );

  const isDirectCall = Boolean(session ? session.isDirect : (group?.isDirect || group?.type === 'direct'));
  const displayGroupName =
    (isDirectCall ? resolvedChatInfo?.displayName : undefined) ||
    session?.groupName ||
    group?.name ||
    session?.callerName ||
    'Cuộc gọi Huddle';
  const displayPartnerName =
    (isDirectCall ? resolvedChatInfo?.displayName : undefined) ||
    session?.directPartnerName ||
    (session?.callerEmail && session.callerEmail.toLowerCase() !== myEmail ? session.callerName : undefined) ||
    group?.directPartnerName ||
    displayGroupName;

  const isDirectCallRef = useRef(isDirectCall);
  isDirectCallRef.current = isDirectCall;
  const displayGroupNameRef = useRef(displayGroupName);
  displayGroupNameRef.current = displayGroupName;
  const groupRef = useRef(group);
  groupRef.current = group;
  const sessionRef = useRef(session);
  sessionRef.current = session;

  // Định danh phòng hội thoại bất biến giữa người gọi và người nhận (không bị lệch theo activeGroup cục bộ)
  const normalizedRoomId = useMemo(() => {
    if (session?.roomId) {
      return session.roomId.trim().toLowerCase();
    }
    if (group) {
      return getCanonicalHuddleRoomId(group);
    }
    return 'huddle_room';
  }, [session?.roomId, group]);

  // Giải phóng âm thanh bị trình duyệt chặn phát tự động (Autoplay Policy trên Mobile & PC)
  const unlockAudio = () => {
    primeHuddleAudioOutput();
    ringtoneManager.primeFromUserGesture();
    if (livekitCtrlRef.current) {
      void livekitCtrlRef.current.startAudio().then((ok) => {
        if (ok) setNeedsAudioGesture(false);
      });
    }
    if (audioContextRef.current && audioContextRef.current.state === 'suspended') {
      audioContextRef.current.resume().catch(() => {});
    }
    void peerMeshRef.current?.resumeAudioElements().then((allOk) => {
      if (allOk && (!audioContextRef.current || audioContextRef.current.state === 'running')) {
        setNeedsAudioGesture(false);
      }
    });
  };

  // Đổi micro ngay trong cuộc gọi không làm rớt cuộc gọi (LiveKit switchActiveDevice / WebRTC replaceTrack)
  const handleSwitchMicrophone = async (newDeviceId: string) => {
    setSelectedDeviceId(newDeviceId);
    const matched = audioDevices.find((d) => d.deviceId === newDeviceId);
    setPreferredAudioDeviceId(newDeviceId, matched?.label);

    if (livekitCtrlRef.current) {
      await livekitCtrlRef.current.switchMicrophone(newDeviceId);
      return;
    }

    const ctx = audioContextRef.current;
    if (!ctx) return;

    try {
      const newStream = await navigator.mediaDevices.getUserMedia({
        audio: {
          deviceId: { exact: newDeviceId },
          echoCancellation: true,
          noiseSuppression: true,
          autoGainControl: true,
        },
      });
      const newTrack = newStream.getAudioTracks()[0];
      if (!newTrack) return;
      newTrack.enabled = !isMutedRef.current;

      if (peerMeshRef.current) {
        await peerMeshRef.current.replaceAudioTrack(newTrack, newStream);
      }

      if (srcNodeRef.current) {
        try {
          srcNodeRef.current.disconnect();
        } catch {}
      }
      const nextSrc = ctx.createMediaStreamSource(newStream);
      srcNodeRef.current = nextSrc;
      if (analyserRef.current) nextSrc.connect(analyserRef.current);
      if (processorRef.current) nextSrc.connect(processorRef.current);

      const oldStream = localStreamRef.current;
      localStreamRef.current = newStream;
      if (oldStream) {
        oldStream.getTracks().forEach((t) => {
          if (t !== newTrack) t.stop();
        });
      }
    } catch (err) {
      console.warn('[Huddle] Đổi micro thất bại:', err);
    }
  };

  // Lọc và khử trùng lặp người tham gia hiển thị trên giao diện (Đặc biệt cho cuộc gọi 1-1 không bao giờ bị hiện 3 người)
  const displayPeers = useMemo(() => {
    if (isDirectCall) {
      const map = new Map<string, (typeof activePeers)[0]>();
      activePeers.forEach((p) => {
        if (!p.peerId || p.peerId.toLowerCase() === myPeerId.toLowerCase()) return;
        const key = (p.email || p.name || p.peerId).trim().toLowerCase();
        map.set(key, p);
      });
      return Array.from(map.values());
    }
    return activePeers.filter((p) => p.peerId && p.peerId.toLowerCase() !== myPeerId.toLowerCase());
  }, [activePeers, isDirectCall, myPeerId]);

  useEffect(() => {
    let isCancelled = false;
    let hasRung = false;
    let reconnectTimer: number | null = null;
    let reconnectAttempts = 0;

    const startHuddle = async () => {
      try {
        // 1. Xin quyền micro (tự chọn thiết bị tối ưu một lần mà không làm effect khởi động lại 2 lần)
        let activeDeviceId = selectedDeviceIdRef.current;
        if (!activeDeviceId) {
          try {
            const optimal = await getOptimalAudioDeviceId();
            if (optimal?.deviceId) {
              activeDeviceId = optimal.deviceId;
              if (!isCancelled) {
                setSelectedDeviceId(activeDeviceId);
              }
            }
          } catch {}
        }

        const audioConstraints: MediaTrackConstraints = {
          echoCancellation: true,
          noiseSuppression: true,
          autoGainControl: true,
        };
        if (activeDeviceId) {
          audioConstraints.deviceId = { exact: activeDeviceId };
        }

        let stream: MediaStream;
        try {
          stream = await navigator.mediaDevices.getUserMedia({ audio: audioConstraints });
        } catch {
          stream = await navigator.mediaDevices.getUserMedia({ audio: true });
        }
        if (isCancelled) {
          stream.getTracks().forEach((t) => t.stop());
          return;
        }
        localStreamRef.current = stream;

        // Cập nhật lại tên nhãn thực tế của thiết bị sau khi được cấp quyền
        try {
          const devices = await navigator.mediaDevices.enumerateDevices();
          const inputs = devices
            .filter((d) => d.kind === 'audioinput')
            .map((d, i) => ({
              deviceId: d.deviceId,
              label: d.label || `Microphone ${i + 1}`,
            }));
          if (inputs.length > 0) {
            setAudioDevices(inputs);
          }
        } catch {}

        const activeTrack = stream.getAudioTracks()[0];
        console.log('[Huddle] Đang thu âm từ microphone:', activeTrack?.label, activeTrack?.readyState);

        const currentGroup = groupRef.current;
        const currentSession = sessionRef.current;
        const currentIsDirect = isDirectCallRef.current;
        const currentGroupName = displayGroupNameRef.current;

        const actualPartnerEmail = currentSession?.directPartnerEmail
          || (currentGroup?.isDirect
            ? ((currentGroup.ownerEmail || '').trim().toLowerCase() === myEmail.trim().toLowerCase()
                ? (currentGroup.directPartnerEmail || '')
                : (currentGroup.ownerEmail || ''))
            : (currentGroup?.directPartnerEmail || ''));
        const allMembers = Array.from(
          new Set([
            ...(currentSession?.members || []),
            ...(currentGroup?.members || []).map((m: any) => (typeof m === 'string' ? m : m.email || '')).filter(Boolean),
            currentGroup?.ownerEmail,
            currentGroup?.directPartnerEmail,
          ].filter(Boolean).map((e) => String(e).trim().toLowerCase()))
        );

        const triggerRingOnce = () => {
          if (hasRung || isCancelled) return;
          hasRung = true;
          apiClient
            .fetch(`${API_BASE}/huddle/ring`, {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({
                roomId: normalizedRoomId,
                groupId: currentSession?.groupId || currentGroup?.id || normalizedRoomId,
                callerName: myName,
                callerEmail: myEmail,
                groupName: currentGroupName,
                isDirect: currentIsDirect,
                directPartnerEmail: actualPartnerEmail,
                members: allMembers,
              }),
            })
            .then(async (res) => {
              if (res.status === 409) {
                const body = await res.json().catch(() => ({}));
                ringtoneManager.stop();
                if (!isCancelled) {
                  setConnectionStatus('error');
                  setErrorMessage(
                    body?.message || 'Người nhận hiện đang bận trong một cuộc gọi Huddle khác.'
                  );
                  if (currentIsDirect) {
                    window.setTimeout(() => {
                      if (!isCancelled) onClose();
                    }, 1800);
                  }
                }
              }
            })
            .catch(() => {});
          void ringtoneManager.playSingleNotificationChime(`ring_${normalizedRoomId}`);
        };

        // Gửi beacon rời phòng tức thời khi người dùng đóng tab hoặc khóa điện thoại
        let leaveToken = '';
        const sendBeaconLeave = () => {
          try {
            const beaconPayload = JSON.stringify({
              roomId: normalizedRoomId,
              clientId: myPeerId,
              email: myEmail,
              leaveToken,
            });
            navigator.sendBeacon?.(
              resolveApiUrl('/api/v1/huddle/beacon-leave'),
              new Blob([beaconPayload], { type: 'application/json' })
            );
          } catch {}
        };
        window.addEventListener('pagehide', sendBeaconLeave);
        window.addEventListener('beforeunload', sendBeaconLeave);
        (window as any).__huddleBeaconLeave = sendBeaconLeave;

        // 2. Xin token LiveKit SFU + TURN UDP từ Gateway (KHÔNG fallback Mesh khi 401/403/409)
        let tokenData: { mode?: string; url?: string; token?: string; leaveToken?: string; message?: string } = { mode: 'mesh' };
        try {
          const tokRes = await apiClient.fetch(`${API_BASE}/huddle/token`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
              roomId: normalizedRoomId,
              clientId: myPeerId,
              name: myName,
              isDirect: isDirectCall,
              directPartnerEmail: actualPartnerEmail,
              members: allMembers,
            }),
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
        if (isCancelled) {
          stream.getTracks().forEach((t) => t.stop());
          return;
        }

        const accessToken = apiClient.getAccessToken() || '';
        const wsUrl = validateTrustedWsUrl(
          resolveWsUrl(
            `/ws/huddle/${encodeURIComponent(normalizedRoomId)}?email=${encodeURIComponent(myEmail)}&name=${encodeURIComponent(myName)}&client_id=${encodeURIComponent(myPeerId)}&token=${encodeURIComponent(accessToken)}`
          )
        );

        // Chế độ chuẩn Discord: LiveKit SFU + TURN UDP
        if (tokenData.mode === 'livekit' && tokenData.url && tokenData.token) {
          isLiveKitModeRef.current = true;
          setTransportMode('livekit');
          // Giải phóng probe stream trước khi LiveKit mở micro chính thức (tránh xung đột mic trên iOS/Android)
          stream.getTracks().forEach((t) => t.stop());
          localStreamRef.current = null;

          let heartbeatTimer: number | null = null;
          const connectPresenceSocket = () => {
            if (isCancelled) return;
            const ws = new WebSocket(wsUrl);
            wsRef.current = ws;

            ws.onopen = () => {
              if (isCancelled) {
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
                  // Chỉ gửi ring khi phòng trên server hiện thật sự chỉ mới có mình ta (0 peer khác) -> không bao giờ sót ring hay đè phòng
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
                      if (!isCancelled) onClose();
                    }, 1800);
                  }
                } else if (msgType === 'call_missed') {
                  ringtoneManager.stop();
                  setErrorMessage('Không có phản hồi — cuộc gọi đã kết thúc.');
                  if (isDirectCallRef.current) {
                    window.setTimeout(() => {
                      if (!isCancelled) onClose();
                    }, 1800);
                  }
                } else if (msgType === 'call_ended') {
                  ringtoneManager.stop();
                  setErrorMessage('Cuộc gọi đã kết thúc.');
                  if (isDirectCallRef.current) {
                    window.setTimeout(() => {
                      if (!isCancelled) onClose();
                    }, 1500);
                  }
                } else if (msgType === 'peer_left' && data.callEnded && isDirectCallRef.current) {
                  setErrorMessage('Đối phương đã rời khỏi cuộc gọi 1-1.');
                  window.setTimeout(() => {
                    if (!isCancelled) onClose();
                  }, 1500);
                }
              } catch {}
            };

            ws.onclose = () => {
              if (heartbeatTimer !== null) {
                window.clearInterval(heartbeatTimer);
                heartbeatTimer = null;
              }
              if (!isCancelled && reconnectAttempts < 4) {
                reconnectAttempts += 1;
                reconnectTimer = window.setTimeout(() => {
                  reconnectTimer = null;
                  connectPresenceSocket();
                }, 1500 * reconnectAttempts);
              }
            };
          };
          connectPresenceSocket();

          const lkCtrl = await connectLiveKitHuddle({
            url: tokenData.url,
            token: tokenData.token,
            selectedDeviceId: activeDeviceId,
            getAudioContainer: () => remoteAudioContainerRef.current,
            onPeersChanged: (lkPeers) => {
              if (isCancelled) return;
              if (lkPeers.length > 0) {
                ringtoneManager.stop();
                setErrorMessage(null);
              }
              setActivePeers(lkPeers);
              setPeerStates(() => {
                const next: { [peerId: string]: 'connecting' | 'connected' | 'disconnected' } = {};
                lkPeers.forEach((p) => {
                  next[p.peerId] = 'connected';
                });
                return next;
              });
            },
            onAudioBlockedChange: (blocked) => {
              if (!isCancelled) setNeedsAudioGesture(blocked);
            },
            onLocalSpeakingChange: (speaking, level) => {
              if (isCancelled) return;
              setIsSpeaking(speaking && !isMutedRef.current);
              setInputLevel(level);
            },
            onDisconnected: () => {
              if (wsRef.current && wsRef.current.readyState <= WebSocket.OPEN) {
                try {
                  wsRef.current.close();
                } catch {}
              }
              if (!isCancelled) setConnectionStatus('error');
            },
          });

          if (isCancelled) {
            await lkCtrl.disconnect().catch(() => {});
            return;
          }
          livekitCtrlRef.current = lkCtrl;
          setConnectionStatus('connected');
          return;
        }

        // Chế độ dự phòng Mesh WebRTC + PCM khi Gateway chưa bật LiveKit
        isLiveKitModeRef.current = false;
        setTransportMode('mesh');

        // 3. Thiết lập Web Audio Engine: Vừa làm visualizer sóng âm, vừa thu & phát âm thanh PCM độ trễ cực thấp
        const AudioCtxClass = window.AudioContext || (window as any).webkitAudioContext;
        if (!AudioCtxClass) {
          throw new Error('Trình duyệt không hỗ trợ Web Audio');
        }
        const ctx = new AudioCtxClass();
        audioContextRef.current = ctx;

        // Tự động khôi phục AudioContext nếu bị trình duyệt tạm dừng (Autoplay policy)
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

        // Nhẹ nhàng phân tích sóng âm VU Meter trực tiếp từ mic đã bật AEC/NS/AGC
        const analyser = ctx.createAnalyser();
        analyser.fftSize = 64;
        analyserRef.current = analyser;
        srcNode.connect(analyser);

        // ScriptProcessorNode 4096 (~85ms) cho đường dự phòng 20kHz PCM mượt mà qua WebSocket
        const bufferSize = 4096;
        const processorNode = ctx.createScriptProcessor(bufferSize, 1, 1);
        processorRef.current = processorNode;
        (window as any).__huddleProcessor = processorNode;
        srcNode.connect(processorNode);

        // Nối silent gain = 0 để kích hoạt onaudioprocess mà không dội tiếng ra loa
        const silentGain = ctx.createGain();
        silentGain.gain.value = 0;
        processorNode.connect(silentGain);
        silentGain.connect(ctx.destination);

        // Kiểm tra sóng âm giao diện local & trạng thái Autoplay (bao gồm cả HTMLAudioElement trên mobile!)
        const dataArray = new Uint8Array(analyser.frequencyBinCount);
        const checkVoice = () => {
          if (isCancelled) return;
          const isAudioBlocked =
            ctx.state === 'suspended' || Boolean(peerMeshRef.current?.hasAnyBlockedAudio());
          setNeedsAudioGesture(isAudioBlocked);

          analyser.getByteFrequencyData(dataArray);
          let sum = 0;
          for (let i = 0; i < dataArray.length; i++) sum += dataArray[i];
          const avg = sum / dataArray.length;

          const level = Math.min(100, Math.round((avg / 50) * 100));
          setInputLevel(level);

          const speaking = (avg > 6 || level > 10) && !isMutedRef.current;
          setIsSpeaking(speaking);
          animFrameRef.current = requestAnimationFrame(checkVoice);
        };
        animFrameRef.current = requestAnimationFrame(checkVoice);

        const peerMesh = createHuddlePeerMesh({
          getLocalStream: () => localStreamRef.current,
          getAudioContainer: () => remoteAudioContainerRef.current,
          onPeerConnected: (connectedPeerId) => {
            setPeerStates((prev) => ({ ...prev, [connectedPeerId]: 'connected' }));
          },
          onPlaybackBlocked: () => {
            setNeedsAudioGesture(true);
          },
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
          if (isCancelled || isMutedRef.current || !wsRef.current || wsRef.current.readyState !== WebSocket.OPEN) {
            return;
          }
          const currentPeerIds = activePeerIdsRef.current;
          if (currentPeerIds.length === 0) return;

          const input = e.inputBuffer.getChannelData(0);
          let sumSquares = 0;
          for (let i = 0; i < input.length; i++) {
            sumSquares += input[i] * input[i];
          }
          const rms = Math.sqrt(sumSquares / input.length);
          const nowMs = Date.now();
          if (rms > 0.0003) {
            lastSpokeTimeRef.current = nowMs;
          }
          const shouldTransmit = !isMutedRef.current && (nowMs - lastSpokeTimeRef.current < 2500 || rms > 0.00025);

          // Chỉ ngừng gửi PCM khi TẤT CẢ phía nhận xác nhận đã nghe được WebRTC (webrtc_rx_ready: true)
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
        const connectSignalingSocket = () => {
          if (isCancelled) return;
          const ws = new WebSocket(wsUrl);
          wsRef.current = ws;

          ws.onopen = () => {
            if (isCancelled) {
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
                if (data.ready) {
                  rxConfirmedByRemoteRef.current.add(fromPeer);
                } else {
                  rxConfirmedByRemoteRef.current.delete(fromPeer);
                }
                return;
              }

              if (msgType === 'call_declined') {
                ringtoneManager.stop();
                setErrorMessage('Đồng nghiệp hiện đang bận hoặc đã từ chối cuộc gọi.');
                if (isDirectCallRef.current) {
                  window.setTimeout(() => {
                    if (!isCancelled) onClose();
                  }, 1800);
                }
                return;
              }
              if (msgType === 'call_missed') {
                ringtoneManager.stop();
                setErrorMessage('Không có phản hồi — cuộc gọi đã kết thúc.');
                if (isDirectCallRef.current) {
                  window.setTimeout(() => {
                    if (!isCancelled) onClose();
                  }, 1800);
                }
                return;
              }
              if (msgType === 'call_ended') {
                ringtoneManager.stop();
                setErrorMessage('Cuộc gọi đã kết thúc.');
                if (isDirectCallRef.current) {
                  window.setTimeout(() => {
                    if (!isCancelled) onClose();
                  }, 1500);
                }
                return;
              }

              if (msgType === 'room_state') {
                const peers = data.peers || [];
                setActivePeers(peers);
                activePeerIdsRef.current = peers.map((p: any) => String(p.peerId || '').toLowerCase());
                if (peers.length === 0) {
                  triggerRingOnce();
                } else {
                  ringtoneManager.stop();
                }
                peers.forEach((p: any) => {
                  const pid = String(p.peerId || '').toLowerCase();
                  setPeerStates((prev) => ({ ...prev, [pid]: 'connecting' }));
                  peerMesh.ensurePeer(pid, myPeerId, ws);
                });
                setConnectionStatus('connected');
              } else if (msgType === 'peer_joined') {
                ringtoneManager.stop();
                const pid = String(data.peerId || '').toLowerCase();
                setActivePeers((prev) => {
                  if (prev.some((p) => p.peerId.toLowerCase() === pid)) return prev;
                  return [...prev, { peerId: pid, name: data.name, email: data.email }];
                });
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
                if (speakingTimersRef.current[fromPeer]) {
                  clearTimeout(speakingTimersRef.current[fromPeer]);
                }
                speakingTimersRef.current[fromPeer] = window.setTimeout(() => {
                  setActivePeers((prev) =>
                    prev.map((p) => (p.peerId.toLowerCase() === fromPeer ? { ...p, isSpeaking: false } : p))
                  );
                }, 400);

                // Chỉ bỏ qua PCM fallback khi chính thẻ <audio> WebRTC của máy này thực sự đang phát & có bytes chảy về
                if (peerMesh.isPeerRxFlowing(fromPeer)) return;

                try {
                  const playCtx = audioContextRef.current;
                  if (playCtx) {
                    playWidebandPcmPacket(
                      playCtx,
                      data.data,
                      data.sampleRate || 20000,
                      fromPeer,
                      peerPlayTimesRef.current
                    );
                  }
                } catch (e) {
                  console.warn('[AudioRelay] Phát âm thanh lỗi:', e);
                }
              } else if (msgType === 'speaking') {
                setActivePeers((prev) =>
                  prev.map((p) =>
                    p.peerId.toLowerCase() === fromPeer ? { ...p, isSpeaking: Boolean(data.isSpeaking) } : p
                  )
                );
              } else if (msgType === 'mute_state') {
                const muted = Boolean(data.isMuted);
                setActivePeers((prev) =>
                  prev.map((p) =>
                    p.peerId.toLowerCase() === fromPeer
                      ? { ...p, isMuted: muted, isSpeaking: muted ? false : p.isSpeaking }
                      : p
                  )
                );
              }
            } catch (err) {
              console.error('Lỗi phân tích WebSocket message:', err);
            }
          };

          ws.onerror = () => {
            // Reconnect cleanly in onclose
          };

          ws.onclose = () => {
            if (heartbeatTimer !== null) {
              window.clearInterval(heartbeatTimer);
              heartbeatTimer = null;
            }
            if (isCancelled) return;
            peerMesh.closeAll();
            rxConfirmedByRemoteRef.current.clear();
            if (reconnectAttempts < 4) {
              reconnectAttempts += 1;
              setConnectionStatus('connecting');
              reconnectTimer = window.setTimeout(() => {
                reconnectTimer = null;
                connectSignalingSocket();
              }, 1500 * reconnectAttempts);
            } else {
              setConnectionStatus('error');
              setErrorMessage('Không thể kết nối đến máy chủ Huddle. Vui lòng thử lại sau.');
            }
          };
        };

        connectSignalingSocket();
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
      if (reconnectTimer !== null) {
        window.clearTimeout(reconnectTimer);
        reconnectTimer = null;
      }
      if (livekitCtrlRef.current) {
        void livekitCtrlRef.current.disconnect().catch(() => {});
        livekitCtrlRef.current = null;
      }
      isLiveKitModeRef.current = false;
      peerMeshRef.current?.closeAll();
      peerMeshRef.current = null;
      activePeerIdsRef.current = [];

      if (wsRef.current) {
        try {
          wsRef.current.close();
        } catch {}
        wsRef.current = null;
      }

      if (hasRung || myPeerId) {
        const currentGroup = groupRef.current;
        const currentSession = sessionRef.current;
        const currentIsDirect = isDirectCallRef.current;
        const partnerEmail = currentSession?.directPartnerEmail
          || (currentGroup?.isDirect
            ? ((currentGroup.ownerEmail || '').trim().toLowerCase() === myEmail.trim().toLowerCase()
                ? (currentGroup.directPartnerEmail || '')
                : (currentGroup.ownerEmail || ''))
            : (currentGroup?.directPartnerEmail || ''));
        apiClient
          .fetch(`${API_BASE}/huddle/dismiss`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
              roomId: normalizedRoomId,
              clientId: myPeerId,
              email: myEmail,
              isDirect: currentIsDirect,
              callerEmail: myEmail,
              directPartnerEmail: partnerEmail,
              action: 'leave',
            }),
          })
          .then(() => {
            window.dispatchEvent(new CustomEvent('quizgen:huddle-ended'));
          })
          .catch(() => {});
      }

      if (animFrameRef.current) cancelAnimationFrame(animFrameRef.current);
      if (processorRef.current) {
        try {
          processorRef.current.disconnect();
          processorRef.current.onaudioprocess = null;
        } catch {}
      }
      if (audioContextRef.current) audioContextRef.current.close().catch(() => {});
      if (localStreamRef.current) {
        localStreamRef.current.getTracks().forEach((t) => t.stop());
      }
      Object.values(speakingTimersRef.current).forEach((t) => clearTimeout(t));
      speakingTimersRef.current = {};
      peerPlayTimesRef.current = {};
      rxConfirmedByRemoteRef.current.clear();
    };
  }, [normalizedRoomId, myEmail, myName, myPeerId]);

  const toggleMute = () => {
    unlockAudio();
    const nextMuted = !isMuted;
    setIsMuted(nextMuted);
    if (livekitCtrlRef.current) {
      void livekitCtrlRef.current.setMuted(nextMuted);
      return;
    }
    if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
      try {
        wsRef.current.send(JSON.stringify({ type: 'mute_state', isMuted: nextMuted }));
      } catch {}
    }
    if (localStreamRef.current) {
      const audioTrack = localStreamRef.current.getAudioTracks()[0];
      if (audioTrack) {
        audioTrack.enabled = !nextMuted;
      }
    }
  };

  const localActiveSpeaking = isSpeaking && !isMuted;
  const speakingPeerKeys = displayPeers
    .filter((p) => p.isSpeaking && !p.isMuted)
    .map((p) => p.peerId)
    .join('|');
  const anyoneSpeaking = localActiveSpeaking || speakingPeerKeys.length > 0;
  const liveRemotePartnerName =
    isDirectCall && displayPeers.length > 0 && displayPeers[0].name
      ? displayPeers[0].name
      : displayPartnerName;
  const modalHeaderTitle = isDirectCall ? liveRemotePartnerName : `#${displayGroupName}`;

  const spawnWaterRipple = (speakerKey: string, tone: 'me' | 'peer') => {
    const cardEl = glassCardRef.current;
    const avtEl = avatarRefs.current[speakerKey];
    if (!cardEl || !avtEl) return;
    const cardRect = cardEl.getBoundingClientRect();
    const avtRect = avtEl.getBoundingClientRect();
    const x = avtRect.left - cardRect.left + avtRect.width / 2;
    const y = avtRect.top - cardRect.top + avtRect.height / 2;
    const id = rippleIdRef.current++;
    setWaterRipples((prev) => [...prev.slice(-14), { id, x, y, tone }]);
    window.setTimeout(() => {
      setWaterRipples((prev) => prev.filter((r) => r.id !== id));
    }, 2450);
  };

  // Gieo sóng mặt nước xuất phát đúng từ avatar người đang nói (lan 1 chiều đến khi tan biến, không dội lại)
  useEffect(() => {
    if (!localActiveSpeaking) return;
    spawnWaterRipple('me', 'me');
    const iv = window.setInterval(() => {
      spawnWaterRipple('me', 'me');
    }, 520);
    return () => window.clearInterval(iv);
  }, [localActiveSpeaking]);

  useEffect(() => {
    if (!speakingPeerKeys) return;
    const keys = speakingPeerKeys.split('|').filter(Boolean);
    keys.forEach((k) => spawnWaterRipple(k, 'peer'));
    const iv = window.setInterval(() => {
      keys.forEach((k) => spawnWaterRipple(k, 'peer'));
    }, 520);
    return () => window.clearInterval(iv);
  }, [speakingPeerKeys]);

  const resolvePeerAvatar = (peer?: { peerId?: string; email?: string; name?: string; avatarUrl?: string } | null): string | undefined => {
    if (!peer) return undefined;
    const emailKey = (peer.email || '').trim().toLowerCase();
    const idKey = (peer.peerId || '').trim().toLowerCase();
    const cacheKey = emailKey || idKey;
    const directFallback = isDirectCall ? (resolvedChatInfo?.avatarUrl || session?.directPartnerAvatarUrl) : undefined;
    const candidate =
      (peer.avatarUrl && peer.avatarUrl.trim()) ||
      (emailKey && session?.peerAvatars?.[emailKey]) ||
      directFallback ||
      getUserAvatarUrl(peer.email, peer.name) ||
      undefined;
    if (candidate && cacheKey) {
      knownPeerAvatarsRef.current[cacheKey] = candidate;
      return candidate;
    }
    return cacheKey ? knownPeerAvatarsRef.current[cacheKey] : undefined;
  };

  const primaryPeer = displayPeers[0] || null;
  const primaryPeerAvatar = primaryPeer ? resolvePeerAvatar(primaryPeer) : (isDirectCall ? (resolvedChatInfo?.avatarUrl || session?.directPartnerAvatarUrl) : undefined);

  return (
    <>
      <div ref={remoteAudioContainerRef} className="hidden" aria-hidden="true" />

      {isMinimized ? (
        <div
          data-testid="qgroup-huddle-mini-bar"
          className="fixed bottom-4 left-4 sm:bottom-6 sm:left-6 z-[250] max-w-[calc(100vw-2rem)] sm:max-w-sm w-auto animate-fade-in select-none"
        >
          <div
            className={`flex items-center gap-3 px-3 py-2.5 rounded-2xl bg-white/90 backdrop-blur-2xl border shadow-[0_18px_45px_-12px_rgba(15,23,42,0.28)] transition-all ${
              anyoneSpeaking ? 'border-teal-400 ring-2 ring-teal-400/25' : 'border-slate-200/90'
            }`}
          >
            <div className="relative shrink-0">
              {primaryPeer ? (
                <UserAvatar
                  avatarUrl={primaryPeerAvatar}
                  name={primaryPeer.name}
                  email={primaryPeer.email}
                  size="md"
                  rounded="rounded-full"
                  className="border-2 border-white shadow-sm"
                />
              ) : (
                <div className="w-10 h-10 rounded-full bg-gradient-to-tr from-teal-600 to-emerald-500 text-white flex items-center justify-center shadow-sm">
                  <Headphones className="w-5 h-5" />
                </div>
              )}
              <span className="absolute -bottom-0.5 -right-0.5 w-3 h-3 rounded-full bg-emerald-500 ring-2 ring-white">
                <span className="animate-ping absolute inset-0 rounded-full bg-emerald-400 opacity-75" />
              </span>
            </div>

            <div className="min-w-0 flex-1 pr-1">
              <div className="text-xs font-bold text-slate-900 truncate max-w-[140px] sm:max-w-[170px]">
                {modalHeaderTitle}
              </div>
              {needsAudioGesture ? (
                <button
                  data-testid="qgroup-huddle-mini-unlock-audio-btn"
                  type="button"
                  onClick={unlockAudio}
                  className="text-[11px] font-semibold text-amber-700 hover:text-amber-800 underline cursor-pointer truncate block text-left"
                >
                  Chạm để bật loa
                </button>
              ) : (
                <div className="text-[11px] font-medium text-teal-700 truncate">
                  {anyoneSpeaking
                    ? 'Đang đàm thoại...'
                    : displayPeers.length > 0
                      ? `${displayPeers.length + 1} người trong phòng`
                      : connectionStatus === 'connected'
                        ? 'Đang chờ tham gia...'
                        : 'Đang kết nối...'}
                </div>
              )}
            </div>

            <div className="flex items-center gap-1.5 shrink-0">
              <button
                data-testid="qgroup-huddle-mini-mute-btn"
                type="button"
                onClick={toggleMute}
                className={`w-9 h-9 rounded-full flex items-center justify-center transition-all cursor-pointer border ${
                  isMuted
                    ? 'bg-rose-500 hover:bg-rose-600 text-white border-rose-300'
                    : 'bg-slate-100 hover:bg-slate-200 text-slate-700 border-slate-200'
                }`}
                title={isMuted ? 'Bật micro' : 'Tắt micro'}
              >
                {isMuted ? <MicOff className="w-4 h-4" /> : <Mic className="w-4 h-4 text-teal-600" />}
              </button>

              <button
                data-testid="qgroup-huddle-mini-expand-btn"
                type="button"
                onClick={() => {
                  unlockAudio();
                  onToggleMinimize?.(false);
                }}
                className="w-9 h-9 rounded-full bg-teal-50 hover:bg-teal-100 text-teal-700 border border-teal-200 flex items-center justify-center transition-all cursor-pointer"
                title="Mở rộng cửa sổ Huddle"
              >
                <Maximize2 className="w-4 h-4" />
              </button>

              <button
                data-testid="qgroup-huddle-mini-leave-btn"
                type="button"
                onClick={() => {
                  unlockAudio();
                  onClose();
                }}
                className="w-9 h-9 rounded-full bg-rose-500 hover:bg-rose-600 text-white border border-rose-300 flex items-center justify-center transition-all cursor-pointer shadow-xs"
                title="Rời Huddle"
              >
                <LogOut className="w-4 h-4" />
              </button>
            </div>
          </div>
        </div>
      ) : (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center backdrop-blur-sm bg-slate-900/15 p-4"
          onClick={() => {
            unlockAudio();
          }}
        >
      <style>{`
        @keyframes stoneWaterRipple {
          0% {
            width: 64px;
            height: 64px;
            opacity: 0.72;
            border-width: 2.5px;
          }
          35% {
            opacity: 0.42;
            border-width: 1.75px;
          }
          100% {
            width: 880px;
            height: 880px;
            opacity: 0;
            border-width: 0.75px;
          }
        }
      `}</style>
      <div
        ref={glassCardRef}
        className={`relative overflow-hidden rounded-[30px] max-w-md w-full bg-white/65 backdrop-blur-2xl border transition-all duration-300 p-6 space-y-5 text-center animate-fade-in select-none text-slate-900 ${
          anyoneSpeaking
            ? 'border-teal-300/90 shadow-[0_24px_85px_-12px_rgba(20,184,166,0.28),inset_0_1px_2px_rgba(255,255,255,0.95)]'
            : 'border-white/85 shadow-[0_24px_75px_-12px_rgba(15,23,42,0.18),inset_0_1px_2px_rgba(255,255,255,0.95)]'
        }`}
        onClick={(e) => {
          e.stopPropagation();
          unlockAudio();
        }}
      >
        {onToggleMinimize && (
          <button
            data-testid="qgroup-huddle-minimize-btn"
            type="button"
            onClick={(e) => {
              e.stopPropagation();
              unlockAudio();
              onToggleMinimize(true);
            }}
            className="absolute top-4 right-4 z-20 inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-full bg-white/75 hover:bg-white border border-white/90 text-slate-700 hover:text-teal-700 text-[11px] font-semibold shadow-xs transition-all cursor-pointer"
            title="Thu nhỏ để vừa nghe gọi vừa làm việc"
          >
            <Minimize2 className="w-3.5 h-3.5" />
            <span>Thu nhỏ</span>
          </button>
        )}

        {/* Crystal White Sheen + Expanding Water-Drop Ripples anchored at the speaker's avatar */}
        <div className="pointer-events-none absolute inset-0 overflow-hidden rounded-[30px]">
          <div className="absolute inset-0 bg-gradient-to-br from-white/55 via-white/15 to-cyan-50/35" />
          {waterRipples.map((r) => (
            <span
              key={r.id}
              className={`absolute -translate-x-1/2 -translate-y-1/2 rounded-full ${
                r.tone === 'me'
                  ? 'border-teal-500/55 shadow-[0_0_16px_rgba(20,184,166,0.18)]'
                  : 'border-emerald-500/55 shadow-[0_0_16px_rgba(16,185,129,0.18)]'
              }`}
              style={{
                left: `${r.x}px`,
                top: `${r.y}px`,
                animation: 'stoneWaterRipple 2.4s cubic-bezier(0.12, 0.72, 0.25, 1) forwards',
              }}
            />
          ))}
        </div>

        {/* Header */}
        <div className="relative z-10 space-y-1.5">
          <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-white/70 border border-white/90 backdrop-blur-md text-teal-700 font-semibold text-[11px] tracking-wide shadow-xs">
            <span className="relative flex h-2 w-2">
              <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-emerald-500 opacity-75" />
              <span className="relative inline-flex rounded-full h-2 w-2 bg-emerald-500" />
            </span>
            <span>{isDirectCall ? 'Đàm thoại 1-1' : 'Phòng thoại nhóm'}</span>
          </div>
          <h3 className="text-lg font-bold text-slate-900 tracking-tight pt-0.5 truncate px-2">
            {modalHeaderTitle}
          </h3>
          <p className="text-[11px] text-slate-600 font-medium">
            {isDirectCall
              ? 'Kết nối giọng nói trực tiếp hai chiều'
              : 'Không gian trao đổi học thuật thời gian thực'}
          </p>
        </div>

        {/* Cảnh báo tự động phát âm thanh bị chặn */}
        {needsAudioGesture && (
          <button
            data-testid="qgroup-huddle-unlock-audio-btn"
            type="button"
            onClick={unlockAudio}
            className="relative z-10 w-full p-2.5 rounded-2xl bg-amber-100/80 border border-amber-300 backdrop-blur-md text-amber-900 text-xs font-semibold animate-pulse flex items-center justify-center gap-2 cursor-pointer shadow-sm"
          >
            <Volume2 className="w-4 h-4 text-amber-600 shrink-0" />
            <span>Trình duyệt đang chặn loa. Bấm vào đây để MỞ ÂM THANH!</span>
          </button>
        )}

        {errorMessage && (
          <div className="relative z-10 p-3 rounded-2xl bg-rose-50/85 border border-rose-200 backdrop-blur-md text-rose-700 text-xs flex items-center gap-2 text-left">
            <AlertCircle className="w-4 h-4 shrink-0 text-rose-500" />
            <span>{errorMessage}</span>
          </div>
        )}

        {/* Luminous Spatial Avatars */}
        <div className="relative z-10 py-1">
          <div className="max-h-60 overflow-y-auto px-2 py-3 flex flex-wrap items-center justify-center gap-6">
            {/* My Avatar */}
            <div className="flex flex-col items-center gap-2">
              <div
                ref={(el) => {
                  avatarRefs.current.me = el;
                }}
                className="relative"
              >
                <UserAvatar
                  avatarUrl={currentUser?.avatarUrl}
                  name={myName}
                  email={myEmail}
                  size="xl"
                  rounded="rounded-full"
                  className={`relative w-16 h-16 border-2 transition-all duration-200 ${
                    localActiveSpeaking
                      ? 'border-teal-500 ring-4 ring-teal-400/35 shadow-[0_0_26px_rgba(20,184,166,0.5)] scale-105'
                      : isMuted
                        ? 'border-rose-300 opacity-85'
                        : 'border-white shadow-md'
                  }`}
                />
                {isMuted ? (
                  <span
                    className="absolute -bottom-0.5 -right-0.5 w-6 h-6 rounded-full bg-rose-500 ring-2 ring-white flex items-center justify-center shadow-sm"
                    title="Bạn đang tắt micro"
                  >
                    <MicOff className="w-3 h-3 text-white" />
                  </span>
                ) : (
                  <span
                    className={`absolute -bottom-0.5 -right-0.5 w-4 h-4 rounded-full ring-2 ring-white transition-colors ${
                      localActiveSpeaking ? 'bg-teal-500 shadow-[0_0_10px_rgba(20,184,166,0.75)]' : 'bg-emerald-500'
                    }`}
                    title="Micro đang bật"
                  />
                )}
              </div>
              <div className="flex flex-col items-center">
                <span className="text-xs font-bold text-slate-900 max-w-[116px] truncate">
                  {myName}
                </span>
                <span className="text-[10px] font-medium text-slate-500">
                  {isMuted ? 'Bạn • Tắt mic' : localActiveSpeaking ? 'Bạn • Đang nói' : 'Bạn'}
                </span>
              </div>
            </div>

            {/* Remote Peers Avatars */}
            {displayPeers.map((p) => {
              const pState = peerStates[p.peerId] || 'connecting';
              const isConnected = pState === 'connected';
              const peerMuted = Boolean(p.isMuted);
              const peerSpeaking = Boolean(p.isSpeaking) && !peerMuted;

              return (
                <div key={p.peerId} className="flex flex-col items-center gap-2 animate-fadeIn">
                  <div
                    ref={(el) => {
                      avatarRefs.current[p.peerId] = el;
                    }}
                    className="relative"
                  >
                    <UserAvatar
                      avatarUrl={resolvePeerAvatar(p)}
                      name={p.name}
                      email={p.email}
                      size="xl"
                      rounded="rounded-full"
                      className={`relative w-16 h-16 border-2 transition-all duration-200 ${
                        peerSpeaking
                          ? 'border-emerald-500 ring-4 ring-emerald-400/35 shadow-[0_0_26px_rgba(16,185,129,0.5)] scale-105'
                          : peerMuted
                            ? 'border-rose-300 opacity-85'
                            : isConnected
                              ? 'border-white shadow-md'
                              : 'border-white/70 opacity-75'
                      }`}
                    />
                    {peerMuted ? (
                      <span
                        className="absolute -bottom-0.5 -right-0.5 w-6 h-6 rounded-full bg-rose-500 ring-2 ring-white flex items-center justify-center shadow-sm"
                        title={`${p.name} đang tắt micro`}
                      >
                        <MicOff className="w-3 h-3 text-white" />
                      </span>
                    ) : isConnected ? (
                      <span
                        className={`absolute -bottom-0.5 -right-0.5 w-4 h-4 rounded-full ring-2 ring-white ${
                          peerSpeaking ? 'bg-emerald-500 shadow-[0_0_10px_rgba(16,185,129,0.75)]' : 'bg-emerald-500'
                        }`}
                        title="Micro đang bật"
                      />
                    ) : (
                      <span
                        className="absolute -bottom-0.5 -right-0.5 w-4 h-4 rounded-full bg-amber-400 ring-2 ring-white animate-pulse"
                        title="Đang kết nối..."
                      />
                    )}
                  </div>
                  <div className="flex flex-col items-center">
                    <span className="text-xs font-bold text-slate-900 max-w-[116px] truncate">
                      {p.name}
                    </span>
                    <span className="text-[10px] font-medium text-slate-500">
                      {peerMuted
                        ? 'Đang tắt mic'
                        : peerSpeaking
                          ? 'Đang nói'
                          : isConnected
                            ? 'Đang nghe'
                            : 'Đang vào...'}
                    </span>
                  </div>
                </div>
              );
            })}
          </div>

          <div className="mt-2">
            {displayPeers.length === 0 ? (
              isDirectCall ? (
                <div className="flex flex-col items-center gap-1">
                  <div className="inline-flex items-center gap-1.5 text-xs font-semibold text-teal-700">
                    <PhoneCall className="w-3.5 h-3.5 animate-bounce" />
                    <span>Đang đổ chuông tới {displayPartnerName}...</span>
                  </div>
                  <p className="text-[11px] text-slate-500">
                    Đã gửi lời mời đàm thoại tới thiết bị đồng nghiệp
                  </p>
                </div>
              ) : (
                <div className="flex flex-col items-center gap-1">
                  <span className="text-xs font-semibold text-teal-700 animate-pulse">
                    Đang chờ thành viên tham gia #{displayGroupName}...
                  </span>
                  <p className="text-[11px] text-slate-500">
                    Thành viên trong nhóm có thể tham gia ngay trên thanh thông báo
                  </p>
                </div>
              )
            ) : (
              <div className="inline-flex items-center gap-1.5 px-3.5 py-1 rounded-full bg-white/75 border border-white/95 backdrop-blur-md text-[11px] text-emerald-700 font-semibold shadow-xs">
                <Radio className="w-3 h-3 text-emerald-600" />
                <span>
                  {displayPeers.length + 1} người trong phòng •{' '}
                  {transportMode === 'livekit' ? 'Âm thanh HD' : 'Kết nối trực tiếp'}
                </span>
              </div>
            )}
          </div>
        </div>

        {/* Crystal Glass Mic Picker */}
        {audioDevices.length > 0 && (
          <div className="relative z-10 flex items-center gap-2 px-3.5 py-2 rounded-full bg-white/65 hover:bg-white/85 border border-white/90 backdrop-blur-md text-xs text-slate-800 max-w-xs mx-auto transition-colors shadow-xs">
            <Mic className="w-3.5 h-3.5 text-teal-600 shrink-0" />
            <select
              data-testid="qgroup-huddle-mic-select"
              value={selectedDeviceId}
              onChange={(e) => {
                unlockAudio();
                void handleSwitchMicrophone(e.target.value);
              }}
              className="bg-transparent text-slate-800 text-xs font-medium focus:outline-none w-full truncate cursor-pointer"
              title="Chọn thiết bị Microphone đầu vào"
            >
              {audioDevices.map((d) => (
                <option key={d.deviceId} value={d.deviceId} className="bg-white text-slate-900">
                  {d.label}
                </option>
              ))}
            </select>
          </div>
        )}

        {/* Crystal Control Dock */}
        <div className="relative z-10 flex items-center justify-center gap-3.5 pt-1">
          <button
            data-testid="qgroup-huddle-toggle-mute-btn"
            type="button"
            onClick={toggleMute}
            className={`w-12 h-12 rounded-full flex items-center justify-center transition-all cursor-pointer backdrop-blur-md border focus:outline-none ${
              isMuted
                ? 'bg-rose-500/90 hover:bg-rose-600 text-white border-rose-300 shadow-[0_8px_24px_rgba(244,63,94,0.35)]'
                : 'bg-white/80 hover:bg-white text-slate-800 border-white shadow-[0_6px_20px_rgba(15,23,42,0.1)]'
            }`}
            title={isMuted ? 'Bật micro' : 'Tắt micro'}
          >
            {isMuted ? <MicOff className="w-5 h-5" /> : <Mic className="w-5 h-5 text-teal-600" />}
          </button>

          <button
            data-testid="qgroup-huddle-leave-btn"
            type="button"
            onClick={() => {
              unlockAudio();
              onClose();
            }}
            className="h-12 px-6 rounded-full bg-rose-500/90 hover:bg-rose-600 border border-rose-300/60 backdrop-blur-md text-white font-semibold text-xs flex items-center gap-2 cursor-pointer transition-all shadow-[0_8px_24px_rgba(244,63,94,0.32)] active:scale-95 focus:outline-none"
          >
            <LogOut className="w-4 h-4" />
            <span>Rời Huddle</span>
          </button>
        </div>
      </div>
        </div>
      )}
    </>
  );
};
