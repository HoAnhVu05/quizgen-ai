import React, { useEffect, useState } from 'react';
import {
  X,
  Sparkles,
  AlertTriangle,
  CheckCircle2,
  Info,
  ArrowRight,
  Loader2,
  ShieldAlert,
} from 'lucide-react';
import apiClient, { API_BASE } from '../../services/apiClient';
import { AdminTimeRange } from './AdminGlobalFilterBar';

export interface AdminAiAnalystModalProps {
  isOpen: boolean;
  onClose: () => void;
  timeRange: AdminTimeRange;
  department: string;
  onJumpToTab: (tab: string) => void;
}

export const AdminAiAnalystModal: React.FC<AdminAiAnalystModalProps> = ({
  isOpen,
  onClose,
  timeRange,
  department,
  onJumpToTab,
}) => {
  const [loading, setLoading] = useState(false);
  const [data, setData] = useState<any>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!isOpen) return;
    let mounted = true;
    const runAnalysis = async () => {
      setLoading(true);
      setError(null);
      try {
        const res = await apiClient.fetch(`${API_BASE}/admin/analytics/ai-insights`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ range: timeRange, department }),
        });
        if (!res.ok) throw new Error('Không thể phân tích dữ liệu hệ thống.');
        const json = await res.json();
        if (mounted) setData(json);
      } catch (e: any) {
        if (mounted) setError(e?.message || 'Lỗi kết nối máy chủ phân tích.');
      } finally {
        if (mounted) setLoading(false);
      }
    };
    runAnalysis();
    return () => {
      mounted = false;
    };
  }, [isOpen, timeRange, department]);

  if (!isOpen) return null;

  return (
    <div className="fixed inset-0 z-50 bg-slate-900/60 backdrop-blur-xs flex items-center justify-center p-4" onClick={onClose}>
      <div
        className="bg-white rounded-2xl border border-slate-200 shadow-2xl w-full max-w-2xl overflow-hidden flex flex-col max-h-[88vh]"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="px-6 py-4 border-b border-slate-100 bg-gradient-to-r from-teal-50 via-white to-sky-50 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="p-2.5 rounded-xl bg-[#008689] text-white shadow-sm">
              <Sparkles className="w-5 h-5" />
            </div>
            <div>
              <h3 className="text-base font-bold text-slate-900">Quanta AI Phân tích Hệ thống</h3>
              <p className="text-xs text-slate-500">
                Chẩn đoán hiệu suất, chuyển đổi phễu học thuật &amp; cảnh báo bất thường ({timeRange})
              </p>
            </div>
          </div>
          <button
            type="button"
            data-testid="admin-ai-analyst-close-btn"
            onClick={onClose}
            className="p-1.5 rounded-lg text-slate-400 hover:text-slate-700 hover:bg-slate-100 cursor-pointer"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="p-6 overflow-y-auto space-y-4">
          {loading ? (
            <div className="py-12 flex flex-col items-center justify-center gap-3 text-slate-500">
              <Loader2 className="w-8 h-8 animate-spin text-[#008689]" />
              <p className="text-xs font-semibold">Đang tổng hợp dữ liệu từ 8 dịch vụ &amp; CSDL...</p>
            </div>
          ) : error ? (
            <div className="p-4 rounded-xl bg-rose-50 border border-rose-200 text-xs text-rose-700 flex items-center gap-2">
              <AlertTriangle className="w-4 h-4 shrink-0" />
              <span>{error}</span>
            </div>
          ) : data ? (
            <>
              <div className="p-4 rounded-xl bg-teal-50/70 border border-teal-200 text-xs font-semibold text-teal-900 leading-relaxed">
                {data.headline}
              </div>

              <div className="space-y-3">
                {(data.insights || []).map((item: any, idx: number) => {
                  const isCrit = item.severity === 'critical';
                  const isWarn = item.severity === 'warning';
                  const isOk = item.severity === 'success';
                  return (
                    <div
                      key={idx}
                      className={`p-4 rounded-xl border space-y-2 ${
                        isCrit
                          ? 'bg-rose-50/70 border-rose-200'
                          : isWarn
                          ? 'bg-amber-50/70 border-amber-200'
                          : isOk
                          ? 'bg-emerald-50/70 border-emerald-200'
                          : 'bg-sky-50/70 border-sky-200'
                      }`}
                    >
                      <div className="flex items-start justify-between gap-3">
                        <div className="flex items-start gap-2.5">
                          {isCrit ? (
                            <ShieldAlert className="w-4 h-4 text-rose-600 shrink-0 mt-0.5" />
                          ) : isWarn ? (
                            <AlertTriangle className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
                          ) : isOk ? (
                            <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0 mt-0.5" />
                          ) : (
                            <Info className="w-4 h-4 text-sky-600 shrink-0 mt-0.5" />
                          )}
                          <div>
                            <h4 className="text-xs font-bold text-slate-900">{item.title}</h4>
                            <p className="text-xs text-slate-600 mt-1">{item.detail}</p>
                            <p className="text-[11px] font-semibold text-slate-700 mt-1.5">
                              Đề xuất: {item.recommendedAction}
                            </p>
                          </div>
                        </div>

                        {item.targetTab && (
                          <button
                            type="button"
                            data-testid={`admin-ai-insight-jump-${idx}-btn`}
                            onClick={() => {
                              onJumpToTab(item.targetTab);
                              onClose();
                            }}
                            className="shrink-0 inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-white hover:bg-slate-50 border border-slate-200 text-[11px] font-bold text-[#008689] cursor-pointer"
                          >
                            <span>Mở mục</span>
                            <ArrowRight className="w-3 h-3" />
                          </button>
                        )}
                      </div>
                    </div>
                  );
                })}
              </div>
            </>
          ) : null}
        </div>
      </div>
    </div>
  );
};
