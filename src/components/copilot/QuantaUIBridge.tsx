import React, { useEffect, useState } from 'react';
import { ScreenId, Question } from '../../types';
import { quantaUIDispatcher, QuantaIntervention } from '../../services/quantaUIDispatcher';
import { Sparkles, Loader2, Square, Play, Hand, HelpCircle } from 'lucide-react';

interface QuantaUIBridgeProps {
  currentScreen: ScreenId;
  setCurrentScreen: (screen: ScreenId) => void;
  questions?: Question[];
  setQuestions?: React.Dispatch<React.SetStateAction<Question[]>>;
  onShowToast?: (type: 'success' | 'error' | 'warning' | 'info', title: string, message: string) => void;
  activeBook?: any;
}

const STEP_TO_SCREEN_MAP: Record<number, ScreenId> = {
  1: 'upload',
  2: 'generate',
  3: 'review',
  4: 'bank',
};

export const QuantaUIBridge: React.FC<QuantaUIBridgeProps> = ({
  currentScreen,
  setCurrentScreen,
  questions = [],
  setQuestions,
  onShowToast,
  activeBook,
}) => {
  const [isExecuting, setIsExecuting] = useState(false);
  const [currentLabel, setCurrentLabel] = useState('');
  const [intervention, setIntervention] = useState<QuantaIntervention | null>(null);

  // Lắng nghe trạng thái thực thi & can thiệp của Quanta Dispatcher
  useEffect(() => {
    let unbindExec = () => {};
    let unbindIntervention = () => {};

    try {
      if (typeof quantaUIDispatcher?.onExecutionChange === 'function') {
        unbindExec = quantaUIDispatcher.onExecutionChange((executing, label) => {
          setIsExecuting(executing);
          setCurrentLabel(label);
        });
      }
      if (typeof quantaUIDispatcher?.onIntervention === 'function') {
        unbindIntervention = quantaUIDispatcher.onIntervention((info) => {
          setIntervention(info);
        });
      }
    } catch (e) {
      console.warn('[QuantaUIBridge] Không thể đăng ký listener Quanta:', e);
    }

    return () => {
      try {
        unbindExec();
        unbindIntervention();
      } catch {}
    };
  }, []);

  // Đăng ký các hành động toàn cục của hệ thống
  useEffect(() => {
    if (!quantaUIDispatcher || typeof quantaUIDispatcher.register !== 'function') {
      return;
    }

    const unregNavScreen = quantaUIDispatcher.register('NAVIGATE_SCREEN', (payload) => {
      const targetScreen: ScreenId = typeof payload === 'string' ? (payload as ScreenId) : payload?.screen;
      if (targetScreen) {
        if (typeof window !== 'undefined') {
          window.dispatchEvent(new CustomEvent('quanta:close-global-modals', { detail: { targetScreen } }));
        }
        setCurrentScreen(targetScreen);
        onShowToast?.('info', 'Quanta điều hướng', `Đã chuyển sang giao diện ${targetScreen}.`);
      }
    });

    const unregNavStep = quantaUIDispatcher.register('NAVIGATE_STEP', (payload) => {
      const step = typeof payload === 'number' ? payload : Number(payload?.step || 1);
      const target = STEP_TO_SCREEN_MAP[step] || 'dashboard';
      if (typeof window !== 'undefined') {
        window.dispatchEvent(new CustomEvent('quanta:close-global-modals', { detail: { targetScreen: target } }));
      }
      setCurrentScreen(target);
      onShowToast?.('info', 'Quanta chuyển bước', `Đã chuyển sang Bước ${step} (${target}).`);
    });

    const unregToast = quantaUIDispatcher.register('SHOW_TOAST', (payload) => {
      if (payload && onShowToast) {
        onShowToast(payload.type || 'info', payload.title || 'Quanta', payload.message || '');
      }
    });

    const unregSetQuestions = quantaUIDispatcher.register('SET_QUESTIONS', (payload) => {
      if (Array.isArray(payload) && setQuestions) {
        setQuestions(payload);
      } else if (Array.isArray(payload?.questions) && setQuestions) {
        setQuestions(payload.questions);
      }
    });

    return () => {
      unregNavScreen();
      unregNavStep();
      unregToast();
      unregSetQuestions();
    };
  }, [setCurrentScreen, onShowToast, setQuestions]);

  // Cung cấp dữ liệu UI tổng thể (Đôi mắt Quanta)
  useEffect(() => {
    const unbindState = quantaUIDispatcher.registerStateGetter('global', () => ({
      currentScreen,
      totalQuestions: questions.length,
      activeBookId: activeBook?.id || null,
      activeBookName: activeBook?.name || null,
    }));
    return unbindState;
  }, [currentScreen, questions.length, activeBook]);

  // 1. Giao diện Hộp thoại Can thiệp Người dùng (Intervention Co-Pilot Dialog)
  if (intervention) {
    return (
      <div className="quanta-hud-banner fixed top-4 left-1/2 -translate-x-1/2 z-50 transition-all duration-300 animate-in fade-in zoom-in-95">
        <div className="flex flex-col gap-2.5 px-4 py-3 rounded-2xl bg-slate-900/98 text-white shadow-2xl border border-amber-500/50 backdrop-blur-md max-w-md">
          <div className="flex items-center gap-2 text-amber-400 text-xs font-semibold">
            <HelpCircle className="w-4 h-4 animate-bounce" />
            <span>Phát hiện Thầy/Cô vừa can thiệp</span>
          </div>

          <p className="text-xs text-slate-200 leading-relaxed">
            Em thấy Thầy/Cô vừa bấm vào <strong className="text-amber-300 font-bold bg-amber-950/60 px-1.5 py-0.5 rounded border border-amber-500/30">[{intervention.targetName || 'Giao diện'}]</strong>.
            Thầy/Cô có muốn em tiếp tục phần còn lại không, hay để Thầy/Cô tự thao tác tiếp ạ?
          </p>

          <div className="flex items-center justify-end gap-2 pt-1 border-t border-slate-800">
            <button
              type="button"
              data-testid="copilot-bridge-manual-btn"
              onClick={() => {
                intervention.cancel();
                setIntervention(null);
                onShowToast?.('info', 'Quanta nhường quyền', 'Quanta đã lui về sau để Thầy/Cô tự làm chủ giao diện.');
              }}
              className="px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-300 hover:text-white text-xs font-medium flex items-center gap-1.5 transition-colors cursor-pointer"
            >
              <Hand className="w-3.5 h-3.5" />
              Để Thầy tự làm
            </button>
            <button
              type="button"
              data-testid="copilot-bridge-resume-btn"
              onClick={() => {
                intervention.resume();
                setIntervention(null);
                onShowToast?.('info', 'Quanta tiếp tục', 'Quanta đang tiếp tục hoàn tất các thao tác còn lại...');
              }}
              className="px-3 py-1.5 rounded-lg bg-teal-600 hover:bg-teal-500 text-white text-xs font-medium flex items-center gap-1.5 transition-colors shadow-md shadow-teal-900/40 cursor-pointer"
            >
              <Play className="w-3.5 h-3.5" />
              Tiếp tục giúp Thầy
            </button>
          </div>
        </div>
      </div>
    );
  }

  // 2. Giao diện Thanh HUD Bàn tay ảo khi đang thực thi
  if (!isExecuting) return null;

  return (
    <div className="quanta-hud-banner fixed top-3 left-1/2 -translate-x-1/2 z-50 transition-all duration-300 animate-in fade-in slide-in-from-top-2">
      <div className="flex items-center gap-3 px-4 py-2 rounded-full bg-slate-900/95 text-white text-xs font-medium shadow-2xl border border-teal-500/40 backdrop-blur-md">
        <span className="flex items-center justify-center w-5 h-5 rounded-full bg-teal-500/20 text-teal-300 animate-pulse">
          <Sparkles className="w-3.5 h-3.5" />
        </span>
        <span className="text-teal-300 font-semibold">Quanta Bàn tay ảo:</span>
        <span className="text-slate-200">{currentLabel || 'Đang thao tác giao diện...'}</span>
        <Loader2 className="w-3.5 h-3.5 animate-spin text-teal-400" />
        <button
          type="button"
          data-testid="copilot-bridge-abort-btn"
          onClick={() => {
            quantaUIDispatcher.abort();
            onShowToast?.('info', 'Đã dừng', 'Đã dừng chuỗi thao tác Bàn tay ảo theo yêu cầu.');
          }}
          className="ml-2 px-2 py-0.5 rounded-full bg-rose-500/20 hover:bg-rose-500/30 text-rose-300 border border-rose-500/30 flex items-center gap-1 text-[11px] font-normal transition-colors cursor-pointer"
          title="Bấm để dừng thao tác của Quanta"
        >
          <Square className="w-2.5 h-2.5 fill-current" />
          Dừng lại
        </button>
      </div>
    </div>
  );
};
