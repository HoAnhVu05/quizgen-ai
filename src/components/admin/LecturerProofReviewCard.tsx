import React from 'react';
import { Bot, CheckCircle2, Clock, FileCheck, ShieldAlert, XCircle } from 'lucide-react';

export interface LecturerProofInfo {
  verificationStatus?: string | null;
  proofFileUrl?: string | null;
  proofFileName?: string | null;
  proofNote?: string | null;
  rejectReason?: string | null;
  reviewedBy?: string | null;
  reviewedAt?: string | null;
  status?: string | null;
}

interface ParsedAiReview {
  verdict: 'auto_approved' | 'manual_review' | 'none';
  confidence: number | null;
  reason: string;
  userNote: string;
}

/**
 * Tách kết quả thẩm định Quanta AI (`[Quanta AI ... (XX%): ...]`) và ghi chú gốc của giảng viên.
 */
export function parseLecturerProofNote(rawNote?: string | null): ParsedAiReview {
  const note = (rawNote || '').trim();
  if (!note) {
    return { verdict: 'none', confidence: null, reason: '', userNote: '' };
  }

  const aiRegex = /\[Quanta AI\s+(Tự Động Duyệt|Chuyển Admin Duyệt)\s*\((\d{1,3})%\)\s*:\s*([\s\S]*?)\]/i;
  const match = note.match(aiRegex);
  if (!match) {
    return { verdict: 'none', confidence: null, reason: '', userNote: note };
  }

  const isAuto = match[1].toLowerCase().includes('tự động');
  const confidenceNum = Math.max(0, Math.min(100, Number.parseInt(match[2], 10)));
  const reason = (match[3] || '').trim();
  const userNote = note.replace(match[0], '').trim();

  return {
    verdict: isAuto ? 'auto_approved' : 'manual_review',
    confidence: Number.isFinite(confidenceNum) ? confidenceNum : null,
    reason,
    userNote,
  };
}

interface LecturerProofReviewCardProps {
  proof: LecturerProofInfo;
  emptyText?: string;
}

export const LecturerProofReviewCard: React.FC<LecturerProofReviewCardProps> = ({
  proof,
  emptyText = 'Tài khoản này chưa nộp tệp minh chứng giảng viên.',
}) => {
  const parsed = parseLecturerProofNote(proof.proofNote);
  const proofUrl = proof.proofFileUrl || '';
  const isPdf =
    proofUrl.startsWith('data:application/pdf') ||
    (proof.proofFileName || '').toLowerCase().endsWith('.pdf');

  const hasAnyProofData = Boolean(
    proofUrl ||
      proof.proofNote ||
      proof.verificationStatus ||
      proof.rejectReason ||
      proof.status === 'pending_approval' ||
      proof.status === 'rejected'
  );

  if (!hasAnyProofData) {
    return (
      <div className="p-3 rounded-xl bg-slate-50 border border-slate-200 text-slate-500 text-xs">
        {emptyText}
      </div>
    );
  }

  const conf = parsed.confidence;
  const confBarColor =
    conf === null
      ? 'bg-slate-400'
      : conf >= 80
      ? 'bg-emerald-500'
      : conf >= 50
      ? 'bg-amber-500'
      : 'bg-rose-500';
  const confTextColor =
    conf === null
      ? 'text-slate-600'
      : conf >= 80
      ? 'text-emerald-700'
      : conf >= 50
      ? 'text-amber-700'
      : 'text-rose-700';

  const statusBadge =
    proof.verificationStatus === 'approved'
      ? {
          label: 'Đã duyệt hồ sơ GV',
          cls: 'bg-emerald-50 text-emerald-700 border-emerald-200',
          icon: <CheckCircle2 className="w-3.5 h-3.5" />,
        }
      : proof.verificationStatus === 'rejected' || proof.status === 'rejected'
      ? {
          label: 'Đã từ chối hồ sơ',
          cls: 'bg-rose-50 text-rose-700 border-rose-200',
          icon: <XCircle className="w-3.5 h-3.5" />,
        }
      : proof.verificationStatus === 'pending' || proof.status === 'pending_approval'
      ? {
          label: 'Đang chờ Admin duyệt',
          cls: 'bg-sky-50 text-sky-700 border-sky-200',
          icon: <Clock className="w-3.5 h-3.5" />,
        }
      : null;

  return (
    <div className="space-y-3 text-xs">
      {statusBadge && (
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span
            className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full border text-[11px] font-bold ${statusBadge.cls}`}
          >
            {statusBadge.icon}
            <span>{statusBadge.label}</span>
          </span>
          {(proof.reviewedBy || proof.reviewedAt) && (
            <span className="text-[11px] text-slate-500 font-mono">
              {proof.reviewedBy ? `Người duyệt: ${proof.reviewedBy}` : ''}
              {proof.reviewedBy && proof.reviewedAt ? ' • ' : ''}
              {proof.reviewedAt ? proof.reviewedAt : ''}
            </span>
          )}
        </div>
      )}

      {parsed.verdict !== 'none' && (
        <div
          className={`p-3 rounded-xl border space-y-2 ${
            parsed.verdict === 'auto_approved'
              ? 'bg-emerald-50/70 border-emerald-200'
              : 'bg-indigo-50/70 border-indigo-200'
          }`}
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="inline-flex items-center gap-1.5 font-extrabold text-slate-900">
              <Bot
                className={`w-4 h-4 ${
                  parsed.verdict === 'auto_approved' ? 'text-emerald-600' : 'text-indigo-600'
                }`}
              />
              <span>
                {parsed.verdict === 'auto_approved'
                  ? 'Quanta AI: Đạt ngưỡng tự động duyệt'
                  : 'Quanta AI: Chuyển Admin kiểm tra'}
              </span>
            </div>
            {conf !== null && (
              <span className={`font-black text-xs ${confTextColor}`}>
                Độ tin cậy: {conf}%
              </span>
            )}
          </div>

          {conf !== null && (
            <div className="w-full h-2 rounded-full bg-white/90 border border-slate-200/80 overflow-hidden">
              <div
                className={`h-full rounded-full transition-all ${confBarColor}`}
                style={{ width: `${conf}%` }}
              />
            </div>
          )}

          {parsed.reason && (
            <p className="text-slate-700 leading-relaxed">{parsed.reason}</p>
          )}
        </div>
      )}

      {parsed.userNote && (
        <div className="p-3 rounded-xl bg-amber-50/60 border border-amber-200/80">
          <span className="text-[10px] font-bold text-amber-800 uppercase block mb-1">
            Ghi chú từ giảng viên
          </span>
          <p className="text-slate-800 whitespace-pre-wrap">{parsed.userNote}</p>
        </div>
      )}

      {proof.rejectReason && (
        <div className="p-3 rounded-xl bg-rose-50 border border-rose-200 text-rose-800 flex items-start gap-2">
          <ShieldAlert className="w-4 h-4 shrink-0 mt-0.5 text-rose-600" />
          <div>
            <span className="text-[10px] font-bold uppercase block">Lý do từ chối</span>
            <p className="whitespace-pre-wrap">{proof.rejectReason}</p>
          </div>
        </div>
      )}

      {proofUrl ? (
        <div className="space-y-1.5">
          <div className="flex items-center gap-1.5 text-[11px] font-bold text-slate-700">
            <FileCheck className="w-3.5 h-3.5 text-[#008689]" />
            <span>Tệp minh chứng: {proof.proofFileName || 'minh-chung'}</span>
          </div>
          {isPdf ? (
            <iframe
              src={proofUrl}
              title="Minh chứng PDF"
              className="w-full h-64 rounded-xl border border-slate-200 bg-white"
            />
          ) : (
            <img
              src={proofUrl}
              alt="Minh chứng Giảng viên"
              className="w-full max-h-72 object-contain rounded-xl border border-slate-200 bg-slate-50"
            />
          )}
        </div>
      ) : (
        <div className="p-3 rounded-xl bg-slate-50 border border-slate-200 text-slate-500 text-center">
          Người dùng không đính kèm tệp ảnh/PDF (chỉ gửi ghi chú xác minh).
        </div>
      )}
    </div>
  );
};
