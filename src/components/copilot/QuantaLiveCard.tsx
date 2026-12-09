import React from 'react';
import {
  Database,
  BookOpen,
  Users,
  FileSpreadsheet,
  CheckCircle2,
  Clock,
  Loader2,
  ShieldCheck,
  Sparkles,
  AlertCircle
} from 'lucide-react';
import { useTheme } from '../../context/ThemeContext';

export interface PlatformMetricsPayload {
  metric_type?: string;
  documents?: {
    total_documents: number;
    total_pages: number;
    total_chapters: number;
    total_chunks_indexed: number;
  };
  users?: {
    total_users: number;
    total_lecturers: number;
    total_students: number;
    total_admins: number;
  };
  exams?: {
    total_exams: number;
    total_questions: number;
  };
}

export interface WorkflowLiveStepPayload {
  workflowName: string;
  currentStepIndex: number;
  totalSteps: number;
  stepDescription: string;
  status: 'running' | 'completed' | 'failed' | 'aborted';
  steps?: { index: number; label: string; status: 'pending' | 'running' | 'done' | 'failed' }[];
}

export const QuantaMetricCard: React.FC<{ data: PlatformMetricsPayload | any }> = ({ data }) => {
  const { quantaLogoUrl } = useTheme();
  const payload: PlatformMetricsPayload = data?.payload || data || {};
  const docs = payload.documents;
  const users = payload.users;
  const exams = payload.exams;

  return (
    <div className="my-3 rounded-2xl border border-teal-200/80 bg-linear-to-br from-teal-50/70 via-white to-cyan-50/50 p-4 shadow-xs backdrop-blur-xs">
      <div className="flex items-center justify-between pb-3 border-b border-teal-100">
        <div className="flex items-center gap-2">
          <div className="flex h-8 w-8 items-center justify-center rounded-xl bg-teal-600 text-white shadow-xs">
            <Database className="h-4 w-4" />
          </div>
          <div>
            <h4 className="text-xs font-bold text-slate-800 tracking-tight flex items-center gap-1.5">
              Quản gia Số liệu QuizGen AI
              <span className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded-full text-[10px] font-semibold bg-teal-100 text-teal-800">
                {quantaLogoUrl ? (
                  <img src={quantaLogoUrl} alt="Quanta" className="h-3 w-3 object-contain" />
                ) : (
                  <Sparkles className="h-2.5 w-2.5 text-teal-600 animate-pulse" />
                )}
                Thời gian thực
              </span>
            </h4>
            <p className="text-[11px] text-slate-500">Truy vấn SQLite nội bộ với 0 tool trễ</p>
          </div>
        </div>
      </div>

      <div className="mt-3 grid grid-cols-1 sm:grid-cols-3 gap-2.5">
        {docs && (
          <div className="rounded-xl border border-teal-100 bg-white/80 p-2.5 shadow-2xs">
            <div className="flex items-center gap-1.5 text-teal-700 text-xs font-semibold mb-1">
              <BookOpen className="h-3.5 w-3.5" />
              Kho Giáo Trình
            </div>
            <div className="text-lg font-bold text-slate-800">{docs.total_documents.toLocaleString()}</div>
            <div className="text-[11px] text-slate-500">
              {docs.total_pages.toLocaleString()} trang • {docs.total_chapters} chương
            </div>
            <div className="text-[10px] text-teal-600 mt-1">
              {docs.total_chunks_indexed.toLocaleString()} đoạn RAG
            </div>
          </div>
        )}

        {users && (
          <div className="rounded-xl border border-cyan-100 bg-white/80 p-2.5 shadow-2xs">
            <div className="flex items-center gap-1.5 text-cyan-700 text-xs font-semibold mb-1">
              <Users className="h-3.5 w-3.5" />
              Người Dùng
            </div>
            <div className="text-lg font-bold text-slate-800">{users.total_users.toLocaleString()}</div>
            <div className="text-[11px] text-slate-500">
              {users.total_lecturers} giảng viên • {users.total_students} sinh viên
            </div>
            <div className="text-[10px] text-cyan-600 mt-1">
              {users.total_admins} quản trị viên
            </div>
          </div>
        )}

        {exams && (
          <div className="rounded-xl border border-indigo-100 bg-white/80 p-2.5 shadow-2xs">
            <div className="flex items-center gap-1.5 text-indigo-700 text-xs font-semibold mb-1">
              <FileSpreadsheet className="h-3.5 w-3.5" />
              Khảo Thí & Đề Thi
            </div>
            <div className="text-lg font-bold text-slate-800">{exams.total_exams.toLocaleString()}</div>
            <div className="text-[11px] text-slate-500">
              {exams.total_questions.toLocaleString()} câu hỏi ngân hàng
            </div>
            <div className="text-[10px] text-indigo-600 mt-1">
              Chuẩn 4 mức Bloom
            </div>
          </div>
        )}
      </div>

      <div className="mt-3 pt-2 border-t border-teal-100/70 flex items-center justify-between text-[11px] text-slate-500">
        <span className="flex items-center gap-1 text-teal-700 font-medium">
          <ShieldCheck className="h-3.5 w-3.5 text-teal-600" />
          Số liệu thực tế từ cơ sở dữ liệu
        </span>
        <span className="text-[10px] text-slate-400">QuizGen AI Steward</span>
      </div>
    </div>
  );
};

export const QuantaWorkflowStepCard: React.FC<{ data: WorkflowLiveStepPayload | any }> = ({ data }) => {
  const payload: WorkflowLiveStepPayload = data?.payload || data || {};
  const {
    workflowName = 'Bàn tay ảo Quanta',
    currentStepIndex = 1,
    totalSteps = 4,
    stepDescription = 'Đang thực thi thao tác...',
    status = 'running',
    steps = []
  } = payload;

  const doneCount = Array.isArray(steps) ? steps.filter((s) => s.status === 'done').length : 0;
  const effectiveTotal = Math.max(1, Array.isArray(steps) && steps.length > 0 ? steps.length : totalSteps);
  const progressPercent =
    status === 'completed'
      ? 100
      : Array.isArray(steps) && steps.length > 0
      ? Math.min(95, Math.round(((doneCount + (status === 'running' ? 0.25 : 0)) / effectiveTotal) * 100))
      : Math.min(status === 'running' ? 95 : 100, Math.round((currentStepIndex / effectiveTotal) * 100));

  return (
    <div
      data-quanta-workflow-card="true"
      className="my-3 rounded-2xl border border-white/75 bg-white/55 p-4 shadow-[0_12px_32px_rgba(15,23,42,0.08),inset_0_1px_0_rgba(255,255,255,0.85)] ring-1 ring-cyan-400/25 backdrop-blur-2xl backdrop-saturate-150"
    >
      <div className="flex items-center justify-between pb-2 border-b border-cyan-100">
        <div className="flex items-center gap-2">
          <div
            className={`flex h-8 w-8 items-center justify-center rounded-xl text-white shadow-xs ${
              status === 'completed'
                ? 'bg-emerald-600'
                : status === 'failed'
                ? 'bg-rose-600'
                : status === 'aborted'
                ? 'bg-amber-500'
                : 'bg-cyan-600'
            }`}
          >
            {status === 'running' ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : status === 'completed' ? (
              <CheckCircle2 className="h-4 w-4" />
            ) : (
              <AlertCircle className="h-4 w-4" />
            )}
          </div>
          <div>
            <h4 className="text-xs font-bold text-slate-800 tracking-tight flex items-center gap-1.5">
              {workflowName}
              <span
                className={`inline-flex items-center gap-1 px-1.5 py-0.5 rounded-full text-[10px] font-semibold ${
                  status === 'running'
                    ? 'bg-cyan-100 text-cyan-800'
                    : status === 'completed'
                    ? 'bg-emerald-100 text-emerald-800'
                    : status === 'failed'
                    ? 'bg-rose-100 text-rose-800'
                    : 'bg-amber-100 text-amber-800'
                }`}
              >
                {status === 'running' && 'Đang điều khiển'}
                {status === 'completed' && 'Hoàn thành'}
                {status === 'aborted' && 'Đã dừng an toàn'}
                {status === 'failed' && 'Lỗi thực thi'}
              </span>
            </h4>
            <p className="text-[11px] text-slate-500">
              Bước {currentStepIndex}/{totalSteps}: {stepDescription}
            </p>
          </div>
        </div>
        <div
          className={`text-xs font-bold ${
            status === 'failed'
              ? 'text-rose-700'
              : status === 'aborted'
              ? 'text-amber-700'
              : status === 'completed'
              ? 'text-emerald-700'
              : 'text-cyan-700'
          }`}
        >
          {progressPercent}%
        </div>
      </div>

      <div className="mt-2.5 h-1.5 w-full overflow-hidden rounded-full bg-cyan-100">
        <div
          className={`h-full transition-all duration-300 rounded-full ${
            status === 'completed'
              ? 'bg-emerald-500'
              : status === 'failed'
              ? 'bg-rose-500'
              : status === 'aborted'
              ? 'bg-amber-500'
              : 'bg-cyan-600'
          }`}
          style={{ width: `${progressPercent}%` }}
        />
      </div>

      {steps.length > 0 && (
        <div className="mt-3 space-y-1.5">
          {steps.map((st, i) => (
            <div
              key={i}
              className={`flex items-center justify-between gap-2 text-xs px-2 py-1 rounded-lg transition-colors ${
                st.status === 'running'
                  ? 'bg-cyan-100/70 text-cyan-900 font-medium'
                  : st.status === 'failed'
                  ? 'bg-rose-50/90 text-rose-700 font-medium'
                  : st.status === 'done'
                  ? 'text-slate-600'
                  : 'text-slate-400'
              }`}
            >
              <span className="flex items-center gap-2 min-w-0">
                {st.status === 'done' ? (
                  <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600 shrink-0" />
                ) : st.status === 'running' ? (
                  <Loader2 className="h-3.5 w-3.5 text-cyan-600 animate-spin shrink-0" />
                ) : st.status === 'failed' ? (
                  <AlertCircle className="h-3.5 w-3.5 text-rose-600 shrink-0" />
                ) : (
                  <Clock className="h-3.5 w-3.5 text-slate-300 shrink-0" />
                )}
                <span className="truncate">{st.label}</span>
              </span>
              <span className="text-[10px] shrink-0">
                {st.status === 'done' && 'Xong'}
                {st.status === 'running' && 'Đang làm...'}
                {st.status === 'failed' && (status === 'aborted' ? 'Đã dừng' : 'Thất bại')}
                {st.status === 'pending' && 'Chờ'}
              </span>
            </div>
          ))}
        </div>
      )}

      <div className="mt-3 pt-2 border-t border-cyan-100/70 flex items-center justify-between text-[10px] text-slate-500">
        <span className="flex items-center gap-1 text-cyan-800 font-medium">
          <ShieldCheck className="h-3 w-3 text-cyan-600" />
          Bấm Dừng trên thanh HUD hoặc chạm màn hình để ngắt an toàn
        </span>
        <span>Quanta Virtual Hands</span>
      </div>
    </div>
  );
};
