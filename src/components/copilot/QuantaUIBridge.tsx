import React, { useEffect, useState } from 'react';
import { ScreenId, Question } from '../../types';
import { quantaUIDispatcher, QuantaIntervention } from '../../services/quantaUIDispatcher';
import { quantaRecoveryBus } from '../../services/quantaRecoveryBus';
import { QuantaVisualPlayer } from '../../services/quantaVisualPlayer';
import { registerDefaultQuantaCommands } from '../../services/quantaCommandRegistry';
import { Sparkles, Loader2, Square, Play, Hand, HelpCircle } from 'lucide-react';
import { QuantaVisualOverlay } from './QuantaVisualOverlay';
import { QuantaConfirmModal } from './QuantaConfirmModal';
import {
  QuantaConfirmRequest,
  resolveQuantaConfirmation,
  subscribeQuantaConfirm,
} from '../../utils/quantaConfirmBus';

interface QuantaUIBridgeProps {
  currentScreen: ScreenId;
  setCurrentScreen: (screen: ScreenId) => void;
  questions?: Question[];
  setQuestions?: React.Dispatch<React.SetStateAction<Question[]>>;
  onShowToast?: (type: 'success' | 'error' | 'warning' | 'info', title: string, message: string) => void;
  activeBook?: any;
  featureFlags?: Record<string, any> | object;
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
  featureFlags,
}) => {
  const [isExecuting, setIsExecuting] = useState(false);
  const [currentLabel, setCurrentLabel] = useState('');
  const [intervention, setIntervention] = useState<QuantaIntervention | null>(null);
  const [confirmRequest, setConfirmRequest] = useState<QuantaConfirmRequest | null>(null);

  useEffect(() => {
    return subscribeQuantaConfirm(setConfirmRequest);
  }, []);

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

    const handleWorkflowUpdate = (ev: Event) => {
      const detail = (ev as CustomEvent<any>).detail;
      if (!detail) return;
      const st = String(detail.status || '');
      if (st === 'running') {
        setIsExecuting(true);
        const stepPrefix =
          detail.totalSteps && detail.currentStepIndex
            ? `Bước ${detail.currentStepIndex}/${detail.totalSteps}: `
            : '';
        setCurrentLabel(`${stepPrefix}${detail.stepDescription || detail.workflowName || 'Đang thao tác giao diện...'}`);
      } else if (st === 'completed' || st === 'failed' || st === 'aborted') {
        setIsExecuting(false);
      }
    };
    const handleAbortWorkflow = () => {
      setIsExecuting(false);
    };
    if (typeof window !== 'undefined') {
      window.addEventListener('quanta:workflow-update', handleWorkflowUpdate);
      window.addEventListener('quanta:abort-workflow', handleAbortWorkflow);
    }

    return () => {
      try {
        unbindExec();
        unbindIntervention();
      } catch {}
      if (typeof window !== 'undefined') {
        window.removeEventListener('quanta:workflow-update', handleWorkflowUpdate);
        window.removeEventListener('quanta:abort-workflow', handleAbortWorkflow);
      }
    };
  }, []);

  // Đăng ký các hành động toàn cục của hệ thống
  useEffect(() => {
    registerDefaultQuantaCommands();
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
      activeBookId:
        activeBook?.id ||
        (typeof window !== 'undefined' ? localStorage.getItem('quizgen_selected_book_id') : null) ||
        null,
      activeBookName:
        activeBook?.name ||
        (typeof window !== 'undefined' ? localStorage.getItem('quizgen_selected_book_name') : null) ||
        null,
      featureFlags: featureFlags || null,
    }));
    return unbindState;
  }, [currentScreen, questions.length, activeBook, featureFlags]);

  // 1. Giao diện Hộp thoại Can thiệp Người dùng (Liquid Glass Co-Pilot Dialog)
  const hudContent = intervention ? (
    <div className="quanta-hud-banner fixed top-4 left-1/2 -translate-x-1/2 z-[99990] transition-all duration-300 animate-in fade-in zoom-in-95">
      <div className="flex flex-col gap-2.5 px-4 py-3.5 rounded-3xl bg-white/55 text-slate-800 shadow-[0_18px_48px_rgba(15,23,42,0.16),inset_0_1px_1px_rgba(255,255,255,0.9)] border border-white/75 ring-1 ring-amber-400/35 backdrop-blur-2xl backdrop-saturate-150 max-w-md">
        <div className="flex items-center gap-2 text-amber-700 text-xs font-bold">
          <HelpCircle className="w-4 h-4 text-amber-500 animate-bounce" />
          <span>Phát hiện Thầy/Cô vừa can thiệp</span>
        </div>

        <p className="text-xs text-slate-700 leading-relaxed">
          Em thấy Thầy/Cô vừa bấm vào <strong className="text-amber-800 font-bold bg-amber-100/70 px-1.5 py-0.5 rounded-md border border-amber-300/60">[{intervention.targetName || 'Giao diện'}]</strong>.
          Thầy/Cô có muốn em tiếp tục phần còn lại không, hay để Thầy/Cô tự thao tác tiếp ạ?
        </p>

        <div className="flex items-center justify-end gap-2 pt-1.5 border-t border-slate-200/60">
          <button
            type="button"
            data-testid="copilot-bridge-manual-btn"
            onClick={() => {
              intervention.cancel();
              setIntervention(null);
              onShowToast?.('info', 'Quanta nhường quyền', 'Quanta đã lui về sau để Thầy/Cô tự làm chủ giao diện.');
            }}
            className="px-3 py-1.5 rounded-full bg-white/70 hover:bg-white text-slate-700 hover:text-slate-900 border border-slate-200/80 text-xs font-semibold flex items-center gap-1.5 transition-colors cursor-pointer"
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
            className="px-3 py-1.5 rounded-full bg-teal-600/90 hover:bg-teal-600 text-white text-xs font-semibold flex items-center gap-1.5 transition-colors shadow-md shadow-teal-600/20 cursor-pointer"
          >
            <Play className="w-3.5 h-3.5" />
            Tiếp tục giúp Thầy
          </button>
        </div>
      </div>
    </div>
  ) : isExecuting ? (
    <div className="quanta-hud-banner fixed top-3.5 left-1/2 -translate-x-1/2 z-[99990] transition-all duration-300 animate-in fade-in slide-in-from-top-2">
      <div className="flex items-center gap-2.5 px-4 py-2 rounded-full bg-slate-900/90 text-white text-xs font-medium shadow-[0_14px_40px_rgba(15,23,42,0.28),0_0_0_1.5px_rgba(45,212,191,0.7)] border border-teal-400/60 backdrop-blur-2xl backdrop-saturate-150">
        <span className="flex items-center justify-center w-6 h-6 rounded-full bg-teal-500/25 text-teal-300 ring-1 ring-teal-400/60 animate-pulse">
          <Sparkles className="w-3.5 h-3.5" />
        </span>
        <span className="text-teal-300 font-bold tracking-tight">Quanta</span>
        <span className="text-slate-400">·</span>
        <span className="text-slate-100 font-medium max-w-[46vw] sm:max-w-xs truncate">{currentLabel || 'Đang thao tác giao diện...'}</span>
        <Loader2 className="w-3.5 h-3.5 animate-spin text-teal-300 shrink-0" />
        <button
          type="button"
          data-testid="copilot-bridge-abort-btn"
          onClick={() => {
            quantaRecoveryBus.requestAbort();
            quantaUIDispatcher.abort();
            QuantaVisualPlayer.abort();
            setIsExecuting(false);
            onShowToast?.('info', 'Đã dừng', 'Đã dừng chuỗi thao tác Bàn tay ảo theo yêu cầu.');
          }}
          className="ml-1 px-2.5 py-0.5 rounded-full bg-rose-500/25 hover:bg-rose-500/40 text-rose-200 border border-rose-400/60 flex items-center gap-1 text-[11px] font-semibold transition-colors cursor-pointer"
          title="Bấm để dừng thao tác của Quanta"
        >
          <Square className="w-2.5 h-2.5 fill-current" />
          Dừng
        </button>
      </div>
    </div>
  ) : null;

  return (
    <>
      {hudContent}
      <QuantaVisualOverlay />
      <QuantaConfirmModal
        request={confirmRequest}
        onProceed={() => resolveQuantaConfirmation(true)}
        onCancel={() => resolveQuantaConfirmation(false)}
      />
    </>
  );
};
