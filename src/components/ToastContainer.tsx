import React from 'react';
import { CheckCircle2, AlertTriangle, AlertCircle, Info, X } from 'lucide-react';
import { ToastMessage } from '../types';

interface ToastContainerProps {
  toasts: ToastMessage[];
  onDismiss: (id: string) => void;
}

export const ToastContainer: React.FC<ToastContainerProps> = ({ toasts, onDismiss }) => {
  const visibleToasts = toasts.slice(-3);
  if (visibleToasts.length === 0) return null;

  return (
    <div className="fixed top-[68px] right-3 sm:top-[76px] sm:right-4 z-[9998] flex flex-col items-end space-y-1.5 sm:space-y-2 pointer-events-none pt-[env(safe-area-inset-top)] max-w-[calc(100vw-1.5rem)]">
      {visibleToasts.map((toast) => {
        let bg = 'bg-white text-slate-800 border-slate-200 shadow-lg';
        let icon = <Info className="w-4 h-4 text-[#008689] shrink-0" />;

        if (toast.type === 'success') {
          bg = 'bg-white text-slate-800 border-emerald-500/40 shadow-lg shadow-emerald-600/10';
          icon = <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" />;
        } else if (toast.type === 'warning') {
          bg = 'bg-white text-slate-800 border-amber-500/40 shadow-lg shadow-amber-500/10';
          icon = <AlertTriangle className="w-4 h-4 text-amber-600 shrink-0" />;
        } else if (toast.type === 'error') {
          bg = 'bg-white text-slate-800 border-rose-500/40 shadow-lg shadow-rose-500/10';
          icon = <AlertCircle className="w-4 h-4 text-[#da1c2d] shrink-0" />;
        }

        return (
          <div
            key={toast.id}
            onClick={() => {
              if (toast.onClick) {
                toast.onClick();
                onDismiss(toast.id);
              }
            }}
            className={`pointer-events-auto flex items-start space-x-2 sm:space-x-3 px-2.5 py-2 sm:p-4 rounded-xl border transition-all duration-300 w-auto max-w-[270px] sm:max-w-sm sm:min-w-[300px] animate-slideIn ${bg} ${
              toast.onClick
                ? 'cursor-pointer hover:shadow-xl hover:scale-[1.02] active:scale-[0.98] border-teal-500/60 ring-1 ring-teal-500/20'
                : ''
            }`}
          >
            {icon}
            <div className="flex-1 min-w-0">
              <div className="flex items-center justify-between gap-1.5">
                <h4 className="text-[11px] sm:text-xs font-bold leading-tight tracking-tight text-slate-900">{toast.title}</h4>
                {toast.onClick && (
                  <span className="text-[10px] text-teal-700 font-bold bg-teal-50 px-1.5 py-0.5 rounded border border-teal-200/80 shrink-0">
                    Mở tin nhắn →
                  </span>
                )}
              </div>
              <p className="text-[10px] sm:text-[11px] text-slate-600 mt-0.5 sm:mt-1 leading-snug break-words line-clamp-2 sm:line-clamp-3">{toast.message}</p>
            </div>
            <button
              type="button"
              data-testid={`toast-dismiss-btn-${toast.id}`}
              onClick={(e) => {
                e.stopPropagation();
                onDismiss(toast.id);
              }}
              className="text-slate-400 hover:text-slate-700 hover:bg-slate-100 rounded-lg transition-colors min-w-[24px] min-h-[24px] sm:min-w-[28px] sm:min-h-[28px] flex items-center justify-center shrink-0"
              title="Đóng thông báo"
            >
              <X className="w-3.5 h-3.5" />
            </button>
          </div>
        );
      })}
    </div>
  );
};
