import React from 'react';
import { createPortal } from 'react-dom';
import { X, Server, CheckCircle2, AlertTriangle, RefreshCw, Zap } from 'lucide-react';
import { MicroserviceStatus } from './adminTypes';

interface QuickHealthModalProps {
  isOpen: boolean;
  onClose: () => void;
  servicesStatus: MicroserviceStatus[];
  isChecking: boolean;
  onRefresh: () => void;
}

export const QuickHealthModal: React.FC<QuickHealthModalProps> = ({
  isOpen,
  onClose,
  servicesStatus,
  isChecking,
  onRefresh,
}) => {
  if (!isOpen) return null;

  const healthyCount = servicesStatus.filter((s) => s.status === 'healthy').length;
  if (typeof document === 'undefined') return null;

  return createPortal(
    <div
      className="fixed inset-0 z-[120] bg-slate-900/60 backdrop-blur-sm flex items-center justify-center p-4 animate-in fade-in duration-150"
      onClick={onClose}
    >
      <div
        onClick={(e) => e.stopPropagation()}
        className="bg-white rounded-2xl border border-slate-200 shadow-2xl w-full max-w-2xl overflow-hidden animate-in zoom-in-95 duration-150 flex flex-col max-h-[85vh]"
      >
        {/* Header */}
        <div className="px-5 py-4 border-b border-slate-100 flex items-center justify-between bg-slate-50/80">
          <div className="flex items-center gap-2.5">
            <div className="w-9 h-9 rounded-xl bg-teal-50 text-[#008689] border border-teal-200 flex items-center justify-center">
              <Server className="w-4 h-4" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h3 className="text-sm font-bold text-slate-900">Sức khỏe Dịch vụ Hệ thống</h3>
                <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-emerald-50 text-emerald-700 border border-emerald-200">
                  {healthyCount}/{servicesStatus.length} Hoạt động
                </span>
              </div>
              <p className="text-[11px] text-slate-500">Giám sát trạng thái cụm microservices cổng 8000–8008</p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              data-testid="admin-quick-health-refresh-btn"
              onClick={onRefresh}
              disabled={isChecking}
              className="p-1.5 rounded-lg text-slate-500 hover:text-[#008689] hover:bg-teal-50 transition-colors disabled:opacity-50 cursor-pointer"
              title="Kiểm tra lại toàn bộ"
            >
              <RefreshCw className={`w-4 h-4 ${isChecking ? 'animate-spin text-[#008689]' : ''}`} />
            </button>
            <button
              type="button"
              data-testid="admin-quick-health-close-btn"
              onClick={onClose}
              className="p-1.5 rounded-lg text-slate-400 hover:text-slate-700 hover:bg-slate-100 transition-colors cursor-pointer"
            >
              <X className="w-4 h-4" />
            </button>
          </div>
        </div>

        {/* Services List */}
        <div className="p-4 overflow-y-auto space-y-2.5 flex-1">
          {servicesStatus.map((svc) => {
            const isOk = svc.status === 'healthy';
            return (
              <div
                key={svc.port}
                className={`p-3 rounded-xl border flex items-center justify-between gap-3 transition-colors ${
                  isOk ? 'bg-white border-slate-200/80 hover:border-teal-200' : 'bg-rose-50/50 border-rose-200'
                }`}
              >
                <div className="flex items-center gap-3 min-w-0">
                  <div
                    className={`w-8 h-8 rounded-lg flex items-center justify-center shrink-0 ${
                      isOk ? 'bg-emerald-50 text-emerald-600' : 'bg-rose-100 text-rose-600'
                    }`}
                  >
                    {isOk ? <CheckCircle2 className="w-4 h-4" /> : <AlertTriangle className="w-4 h-4" />}
                  </div>
                  <div className="min-w-0">
                    <div className="flex items-center gap-2">
                      <span className="font-bold text-xs text-slate-900 truncate">{svc.name}</span>
                      <span className="px-1.5 py-0.2 rounded text-[10px] font-mono font-bold bg-slate-100 text-slate-600 border border-slate-200">
                        Port {svc.port}
                      </span>
                    </div>
                    <p className="text-[11px] text-slate-500 truncate">{svc.role}</p>
                  </div>
                </div>

                <div className="flex items-center gap-2 shrink-0">
                  {svc.latencyMs !== undefined && (
                    <span className="text-[10px] font-mono text-slate-400 flex items-center gap-0.5">
                      <Zap className="w-3 h-3 text-amber-500" />
                      {svc.latencyMs}ms
                    </span>
                  )}
                  <span
                    className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${
                      isOk ? 'bg-emerald-50 text-emerald-700' : 'bg-rose-100 text-rose-700'
                    }`}
                  >
                    {isOk ? 'Hoạt động' : 'Ngoại tuyến'}
                  </span>
                </div>
              </div>
            );
          })}
        </div>

        {/* Footer */}
        <div className="px-5 py-3 border-t border-slate-100 bg-slate-50 flex items-center justify-between text-[11px] text-slate-500">
          <span>Kiến trúc microservices độc lập với API Gateway làm trung tâm</span>
          <button
            type="button"
            data-testid="admin-quick-health-footer-close-btn"
            onClick={onClose}
            className="px-3.5 py-1.5 rounded-xl bg-slate-900 text-white font-bold text-xs hover:bg-slate-800 transition-colors cursor-pointer"
          >
            Đóng
          </button>
        </div>
      </div>
    </div>,
    document.body
  );
};

export default QuickHealthModal;
