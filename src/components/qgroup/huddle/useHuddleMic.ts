import { useState, useEffect, useRef } from 'react';
import { ringtoneManager } from '../../../utils/huddleRingtone';
import {
  getAvailableMicrophones,
  getOptimalAudioDeviceId,
  setPreferredAudioDeviceId,
} from '../../../utils/audioDeviceManager';
import { primeHuddleAudioOutput, type HuddlePeerMesh } from '../huddleAudioEngine';
import type { LiveKitHuddleController } from '../livekitHuddleClient';
import type { HuddleAudioDevice } from './huddleTypes';

interface UseHuddleMicArgs {
  isMutedRef: React.MutableRefObject<boolean>;
  livekitCtrlRef: React.MutableRefObject<LiveKitHuddleController | null>;
  audioContextRef: React.MutableRefObject<AudioContext | null>;
  peerMeshRef: React.MutableRefObject<HuddlePeerMesh | null>;
  srcNodeRef: React.MutableRefObject<MediaStreamAudioSourceNode | null>;
  analyserRef: React.MutableRefObject<AnalyserNode | null>;
  processorRef: React.MutableRefObject<ScriptProcessorNode | null>;
  localStreamRef: React.MutableRefObject<MediaStream | null>;
  setNeedsAudioGesture: React.Dispatch<React.SetStateAction<boolean>>;
}

export function useHuddleMic({
  isMutedRef,
  livekitCtrlRef,
  audioContextRef,
  peerMeshRef,
  srcNodeRef,
  analyserRef,
  processorRef,
  localStreamRef,
  setNeedsAudioGesture,
}: UseHuddleMicArgs) {
  const [audioDevices, setAudioDevices] = useState<HuddleAudioDevice[]>([]);
  const [selectedDeviceId, setSelectedDeviceId] = useState<string>('');
  const selectedDeviceIdRef = useRef<string>('');
  selectedDeviceIdRef.current = selectedDeviceId;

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

      if (peerMeshRef.current) await peerMeshRef.current.replaceAudioTrack(newTrack, newStream);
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
      oldStream?.getTracks().forEach((t) => {
        if (t !== newTrack) t.stop();
      });
    } catch (err) {
      console.warn('[Huddle] Đổi micro thất bại:', err);
    }
  };

  return {
    audioDevices,
    setAudioDevices,
    selectedDeviceId,
    setSelectedDeviceId,
    selectedDeviceIdRef,
    unlockAudio,
    handleSwitchMicrophone,
  };
}
