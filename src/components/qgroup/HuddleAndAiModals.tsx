import React, { useState, useEffect, useRef, useMemo } from 'react';
import { Sparkles, X, Mic, MicOff, LogOut, Radio, Volume2, Users, AlertCircle, PhoneCall } from 'lucide-react';
import { QGroup, UserProfile } from '../../types';
import apiClient, { API_BASE, resolveApiUrl, resolveWsUrl } from '../../services/apiClient';
import { ringtoneManager } from '../../utils/huddleRingtone';
import { getCanonicalHuddleRoomId, type TargetHuddleSession } from '../../utils/huddleRoomId';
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
  onClose: () => void;
}> = ({ group, session, currentUser, onClose }) => {
  const [isMuted, setIsMuted] = useState(false);
  const [isSpeaking, setIsSpeaking] = useState(false);
  const [activePeers, setActivePeers] = useState<Array<{ peerId: string; name: string; email?: string; isSpeaking?: boolean }>>([]);
  const [peerStates, setPeerStates] = useState<{ [peerId: string]: 'connecting' | 'connected' | 'disconnected' }>({});
  const [connectionStatus, setConnectionStatus] = useState<'connecting' | 'connected' | 'error'>('connecting');
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [needsAudioGesture, setNeedsAudioGesture] = useState(false);
  const [audioDevices, setAudioDevices] = useState<Array<{ deviceId: string; label: string }>>([]);
  const [selectedDeviceId, setSelectedDeviceId] = useState<string>('');
  const [inputLevel, setInputLevel] = useState<number>(0);
  const [rxAudioPeers, setRxAudioPeers] = useState<{ [peerId: string]: boolean }>({});
  const [transportMode, setTransportMode] = useState<'livekit' | 'mesh'>('mesh');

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
    listDevices();
  }, []);

  // Đồng bộ ref isMuted
  useEffect(() => {
    isMutedRef.current = isMuted;
  }, [isMuted]);

  const isDirectCall = Boolean(session ? session.isDirect : (group?.isDirect || group?.type === 'direct'));
  const displayGroupName = session?.groupName || group?.name || session?.callerName || 'Cuộc gọi Huddle';
  const displayPartnerName = session?.directPartnerName || group?.directPartnerName || displayGroupName;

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

        const actualPartnerEmail = session?.directPartnerEmail
          || (group?.isDirect
            ? ((group.ownerEmail || '').trim().toLowerCase() === myEmail.trim().toLowerCase()
                ? (group.directPartnerEmail || '')
                : (group.ownerEmail || ''))
            : (group?.directPartnerEmail || ''));
        const allMembers = Array.from(
          new Set([
            ...(session?.members || []),
            ...(group?.members || []).map((m: any) => (typeof m === 'string' ? m : m.email || '')).filter(Boolean),
            group?.ownerEmail,
            group?.directPartnerEmail,
          ].filter(Boolean).map((e) => String(e).trim().toLowerCase()))
        );

        const triggerRingOnce = () => {
          if (hasRung || session?.isJoiningExisting || isCancelled) return;
          hasRung = true;
          apiClient
            .fetch(`${API_BASE}/huddle/ring`, {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({
                roomId: normalizedRoomId,
                groupId: session?.groupId || group?.id || normalizedRoomId,
                callerName: myName,
                callerEmail: myEmail,
                groupName: displayGroupName,
                isDirect: isDirectCall,
                directPartnerEmail: actualPartnerEmail,
                members: allMembers,
              }),
            })
            .catch(() => {});
          ringtoneManager.playSingleNotificationChime(`ring_${normalizedRoomId}`);
        };

        // Gửi beacon rời phòng tức thời khi người dùng đóng tab hoặc khóa điện thoại
        const sendBeaconLeave = () => {
          try {
            const beaconPayload = JSON.stringify({
              roomId: normalizedRoomId,
              clientId: myPeerId,
              email: myEmail,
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

        // 2. Xin token LiveKit SFU + TURN UDP từ Gateway (tự fallback Mesh nếu chưa cấu hình LiveKit)
        let tokenData: { mode?: string; url?: string; token?: string } = { mode: 'mesh' };
        try {
          const tokRes = await apiClient.fetch(`${API_BASE}/huddle/token`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
              roomId: normalizedRoomId,
              clientId: myPeerId,
              email: myEmail,
              name: myName,
              isDirect: isDirectCall,
              directPartnerEmail: actualPartnerEmail,
              members: allMembers,
            }),
          });
          if (tokRes.ok) {
            tokenData = await tokRes.json();
          }
        } catch {}
        if (isCancelled) {
          stream.getTracks().forEach((t) => t.stop());
          return;
        }

        const wsUrl = resolveWsUrl(
          `/ws/huddle/${encodeURIComponent(normalizedRoomId)}?email=${encodeURIComponent(myEmail)}&name=${encodeURIComponent(myName)}&client_id=${encodeURIComponent(myPeerId)}`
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
              // Chỉ gửi /huddle/ring SAU KHI WS đã vào phòng -> triệt tiêu 100% race condition rooms: {}
              triggerRingOnce();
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
                if (msgType === 'call_declined') {
                  setErrorMessage('Đồng nghiệp hiện đang bận hoặc đã từ chối cuộc gọi.');
                } else if (msgType === 'peer_left' && data.callEnded && isDirectCall) {
                  setErrorMessage('Đối phương đã rời khỏi cuộc gọi 1-1.');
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
            // Gửi /huddle/ring SAU KHI WS đã mở xong -> tránh 100% race rooms: {}
            triggerRingOnce();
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
                setErrorMessage('Đồng nghiệp hiện đang bận hoặc đã từ chối cuộc gọi.');
                return;
              }

              if (msgType === 'room_state') {
                const peers = data.peers || [];
                setActivePeers(peers);
                activePeerIdsRef.current = peers.map((p: any) => String(p.peerId || '').toLowerCase());
                if (peers.length > 0) {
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

      if (hasRung) {
        apiClient
          .fetch(`${API_BASE}/huddle/dismiss`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ roomId: normalizedRoomId, clientId: myPeerId, email: myEmail, action: 'leave' }),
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

      if (wsRef.current) {
        wsRef.current.close();
      }
    };
  }, [normalizedRoomId, myEmail, myName, myPeerId, isDirectCall, displayGroupName]);

  const toggleMute = () => {
    unlockAudio();
    const nextMuted = !isMuted;
    setIsMuted(nextMuted);
    if (livekitCtrlRef.current) {
      void livekitCtrlRef.current.setMuted(nextMuted);
      return;
    }
    if (localStreamRef.current) {
      const audioTrack = localStreamRef.current.getAudioTracks()[0];
      if (audioTrack) {
        audioTrack.enabled = !nextMuted;
      }
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center backdrop-blur-sm bg-slate-900/60 p-4"
      onClick={() => {
        unlockAudio();
        onClose();
      }}
    >
      <div
        className="bg-slate-900 text-white rounded-2xl max-w-sm w-full border border-slate-800 shadow-2xl p-6 space-y-5 text-center animate-fade-in select-none"
        onClick={(e) => {
          e.stopPropagation();
          unlockAudio();
        }}
      >
        <div ref={remoteAudioContainerRef} className="hidden" aria-hidden="true" />
        <div className="space-y-1">
          <div className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-emerald-500/20 text-emerald-400 font-semibold text-xs border border-emerald-500/30">
            <span className="w-2 h-2 rounded-full bg-emerald-400 animate-ping" />
            Đàm thoại Huddle trực tiếp
          </div>
          <h3 className="text-base font-bold text-white mt-2">#{displayGroupName}</h3>
          <p className="text-xs text-slate-400">Đàm thoại trực tiếp thời gian thực giữa các giảng viên</p>
        </div>

        {/* Cảnh báo tự động phát âm thanh bị chặn */}
        {needsAudioGesture && (
          <button
            data-testid="qgroup-huddle-unlock-audio-btn"
            type="button"
            onClick={unlockAudio}
            className="w-full p-2.5 rounded-xl bg-amber-500/20 border border-amber-500/40 text-amber-300 text-xs font-bold animate-pulse flex items-center justify-center gap-2 cursor-pointer shadow-md"
          >
            <Volume2 className="w-4 h-4 text-amber-400 shrink-0" />
            <span>Trình duyệt đang chặn loa. Bấm vào đây để MỞ ÂM THANH!</span>
          </button>
        )}

        {errorMessage && (
          <div className="p-3 rounded-xl bg-rose-500/10 border border-rose-500/30 text-rose-300 text-xs flex items-center gap-2 text-left">
            <AlertCircle className="w-4 h-4 shrink-0 text-rose-400" />
            <span>{errorMessage}</span>
          </div>
        )}

        {/* Visualizer & Avatars */}
        <div className="py-2">
          <div className="flex flex-wrap items-center justify-center gap-4">
            {/* My Avatar */}
            <div className="flex flex-col items-center gap-1.5">
              <div className="relative">
                <UserAvatar
                  avatarUrl={currentUser?.avatarUrl}
                  name={myName}
                  email={myEmail}
                  size="xl"
                  rounded="rounded-2xl"
                  className={`w-14 h-14 border transition-all ${
                    isSpeaking && !isMuted
                      ? 'border-emerald-400 ring-4 ring-emerald-500/30 shadow-lg scale-105'
                      : 'border-slate-700'
                  }`}
                />
                {isMuted ? (
                  <span className="absolute -bottom-1 -right-1 w-5 h-5 rounded-full bg-rose-600 ring-2 ring-slate-900 flex items-center justify-center text-[10px]">
                    <MicOff className="w-3 h-3 text-white" />
                  </span>
                ) : (
                  <span className="absolute -bottom-1 -right-1 w-4 h-4 rounded-full bg-emerald-500 ring-2 ring-slate-900" />
                )}
              </div>
              <span className="text-[11px] font-semibold text-slate-300 max-w-[80px] truncate">
                {myName} (Bạn)
              </span>
            </div>

            {/* Remote Peers Avatars */}
            {displayPeers.map((p) => {
              const pState = peerStates[p.peerId] || 'connecting';
              const isConnected = pState === 'connected';

              return (
                <div key={p.peerId} className="flex flex-col items-center gap-1.5 animate-fadeIn">
                  <div className="relative">
                    <UserAvatar
                      name={p.name}
                      email={p.email}
                      size="xl"
                      rounded="rounded-2xl"
                      className={`w-14 h-14 border transition-all ${
                        p.isSpeaking
                          ? 'border-emerald-400 ring-4 ring-emerald-500/30 shadow-lg scale-105'
                          : isConnected
                          ? 'border-emerald-500/60'
                          : 'border-slate-700'
                      }`}
                    />
                    {isConnected ? (
                      <span
                        className="absolute -bottom-1 -right-1 w-4 h-4 rounded-full bg-emerald-500 ring-2 ring-slate-900"
                        title="Đã kết nối âm thanh P2P"
                      />
                    ) : (
                      <span
                        className="absolute -bottom-1 -right-1 w-4 h-4 rounded-full bg-amber-500 ring-2 ring-slate-900 animate-pulse"
                        title="Đang kết nối âm thanh..."
                      />
                    )}
                  </div>
                  <span className="text-[11px] font-semibold text-slate-300 max-w-[80px] truncate">
                    {p.name}
                  </span>
                </div>
              );
            })}
          </div>

          <div className="mt-4">
            {displayPeers.length === 0 ? (
              isDirectCall ? (
                <div className="flex flex-col items-center gap-1.5 animate-pulse">
                  <div className="inline-flex items-center gap-1.5 text-xs font-semibold text-emerald-400">
                    <PhoneCall className="w-3.5 h-3.5 animate-bounce" />
                    <span>Đang đổ chuông tới {displayPartnerName}...</span>
                  </div>
                  <p className="text-[11px] text-slate-400">
                    Đã phát tín hiệu mời đàm thoại trực tiếp tới thiết bị đồng nghiệp
                  </p>
                </div>
              ) : (
                <div className="flex flex-col items-center gap-1">
                  <span className="text-xs font-semibold text-emerald-400 animate-pulse">
                    Đang mở phòng đàm thoại nhóm #{displayGroupName}...
                  </span>
                  <p className="text-[11px] text-slate-400">
                    Thành viên trong nhóm sẽ thấy biểu tượng đàm thoại và có thể tham gia ngay
                  </p>
                </div>
              )
            ) : (
              <p className="text-[11px] text-emerald-400 font-medium">
                🟢 Đang đàm thoại trực tiếp ({displayPeers.length + 1} người trong phòng
                {transportMode === 'livekit'
                  ? ' • LiveKit SFU + TURN UDP'
                  : Object.values(rxAudioPeers).some(Boolean)
                    ? ' • WebRTC Opus'
                    : ' • Âm thanh dự phòng'})
              </p>
            )}
          </div>
        </div>

        {/* Bộ chọn Micro (Đổi trực tiếp bằng replaceTrack không làm rớt cuộc gọi) */}
        {audioDevices.length > 0 && (
          <div className="flex items-center gap-2 px-3 py-1.5 rounded-xl bg-slate-800/80 border border-slate-700/60 text-xs text-slate-300 max-w-xs mx-auto">
            <Mic className="w-3.5 h-3.5 text-emerald-400 shrink-0" />
            <select
              data-testid="qgroup-huddle-mic-select"
              value={selectedDeviceId}
              onChange={(e) => {
                unlockAudio();
                void handleSwitchMicrophone(e.target.value);
              }}
              className="bg-transparent text-slate-200 text-xs font-medium focus:outline-none w-full truncate cursor-pointer"
              title="Chọn thiết bị Microphone đầu vào"
            >
              {audioDevices.map((d) => (
                <option key={d.deviceId} value={d.deviceId} className="bg-slate-900 text-white">
                  {d.label}
                </option>
              ))}
            </select>
          </div>
        )}

        {/* Call Controls */}
        <div className="flex items-center justify-center gap-3 pt-2">
          <button
            data-testid="qgroup-huddle-toggle-mute-btn"
            type="button"
            onClick={toggleMute}
            className={`w-11 h-11 rounded-xl flex items-center justify-center transition-colors cursor-pointer ${
              isMuted
                ? 'bg-rose-600 hover:bg-rose-700 text-white shadow-lg'
                : 'bg-slate-800 hover:bg-slate-700 text-white border border-slate-700'
            }`}
            title={isMuted ? 'Bật micro' : 'Tắt micro'}
          >
            {isMuted ? <MicOff className="w-5 h-5" /> : <Mic className="w-5 h-5 text-emerald-400" />}
          </button>

          <button
            data-testid="qgroup-huddle-leave-btn"
            type="button"
            onClick={() => {
              unlockAudio();
              onClose();
            }}
            className="px-5 py-2.5 rounded-xl bg-rose-600 hover:bg-rose-700 text-white font-semibold text-xs flex items-center gap-2 cursor-pointer transition-colors shadow-lg"
          >
            <LogOut className="w-4 h-4" />
            <span>Rời Huddle</span>
          </button>
        </div>
      </div>
    </div>
  );
};
