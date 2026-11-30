import React, { useEffect, useState } from 'react';
import { ScreenId, Question } from '../../types';
import { quantaUIDispatcher, QuantaUIAction } from '../../services/quantaUIDispatcher';
import { Sparkles, Loader2 } from 'lucide-react';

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

  // Lắng nghe trạng thái thực thi của Quanta Dispatcher
  useEffect(() => {
    const unbind = quantaUIDispatcher.onExecutionChange((executing, label) => {
      setIsExecuting(executing);
      setCurrentLabel(label);
    });
    return unbind;
  }, []);

  // Đăng ký các hành động điều hướng toàn cục
  useEffect(() => {
    const unregNavScreen = quantaUIDispatcher.register('NAVIGATE_SCREEN', (payload) => {
      const targetScreen: ScreenId = typeof payload === 'string' ? (payload as ScreenId) : payload?.screen;
      if (targetScreen) {
        setCurrentScreen(targetScreen);
        onShowToast?.('info', 'Quanta điều hướng', `Đã chuyển sang giao diện ${targetScreen}.`);
      }
    });

    const unregNavStep = quantaUIDispatcher.register('NAVIGATE_STEP', (payload) => {
      const step = typeof payload === 'number' ? payload : Number(payload?.step || 1);
      const target = STEP_TO_SCREEN_MAP[step] || 'dashboard';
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

  if (!isExecuting) return null;

  return (
    <div className="fixed top-3 left-1/2 -translate-x-1/2 z-50 pointer-events-none transition-all duration-300 animate-in fade-in slide-in-from-top-2">
      <div className="flex items-center gap-2.5 px-4 py-2 rounded-full bg-slate-900/95 text-white text-xs font-medium shadow-2xl border border-teal-500/40 backdrop-blur-md">
        <span className="flex items-center justify-center w-5 h-5 rounded-full bg-teal-500/20 text-teal-300 animate-pulse">
          <Sparkles className="w-3.5 h-3.5" />
        </span>
        <span className="text-teal-300 font-semibold">Quanta Bàn tay ảo:</span>
        <span className="text-slate-200">{currentLabel || 'Đang thực hiện thao tác...'}</span>
        <Loader2 className="w-3.5 h-3.5 animate-spin text-teal-400 ml-1" />
      </div>
    </div>
  );
};
