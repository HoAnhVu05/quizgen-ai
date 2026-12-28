import React from 'react';
import { Mic, MicOff, LogOut } from 'lucide-react';
import type { HuddleAudioDevice } from './huddleTypes';

interface HuddleControlsDockProps {
  audioDevices: HuddleAudioDevice[];
  selectedDeviceId: string;
  isMuted: boolean;
  onUnlockAudio: () => void;
  onSwitchMicrophone: (deviceId: string) => void;
  onToggleMute: () => void;
  onClose: () => void;
}

export const HuddleControlsDock: React.FC<HuddleControlsDockProps> = ({
  audioDevices,
  selectedDeviceId,
  isMuted,
  onUnlockAudio,
  onSwitchMicrophone,
  onToggleMute,
  onClose,
}) => {
  return (
    <>
      {/* Crystal Glass Mic Picker */}
      {audioDevices.length > 0 && (
        <div className="relative z-10 flex items-center gap-2 px-3.5 py-2 rounded-full bg-white/65 hover:bg-white/85 border border-white/90 backdrop-blur-md text-xs text-slate-800 max-w-xs mx-auto transition-colors shadow-sm">
          <Mic className="w-3.5 h-3.5 text-teal-600 shrink-0" />
          <select
            data-testid="qgroup-huddle-mic-select"
            value={selectedDeviceId}
            onChange={(e) => {
              onUnlockAudio();
              onSwitchMicrophone(e.target.value);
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
          onClick={onToggleMute}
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
            onUnlockAudio();
            onClose();
          }}
          className="h-12 px-6 rounded-full bg-rose-500/90 hover:bg-rose-600 border border-rose-300/60 backdrop-blur-md text-white font-semibold text-xs flex items-center gap-2 cursor-pointer transition-all shadow-[0_8px_24px_rgba(244,63,94,0.32)] active:scale-95 focus:outline-none"
        >
          <LogOut className="w-4 h-4" />
          <span>Rời Huddle</span>
        </button>
      </div>
    </>
  );
};
