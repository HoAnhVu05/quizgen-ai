import React from 'react';
import {
  CheckCircle2,
  Eye,
  FileText,
  Loader2,
  Lock,
  MapPin,
  RefreshCw,
  Trash2,
  Unlock,
} from 'lucide-react';

export interface QuarantineLocationChip {
  label: string;
  page?: number | null;
  tileIndex?: number | null;
}

export interface QuarantineItem {
  id: string;
  userId: string;
  userEmail: string;
  userName: string;
  userRole: string;
  userStatus: string;
  strikePoints24h: number;
  isCooldownActive?: boolean;
  cooldownRemainingSeconds?: number;
  cooldownUntil?: string | null;
  name: string;
  size: string;
  status: string;
  moderationStatus: string;
  moderationCategory: string;
  moderationReason: string;
  moderationConfidence?: number | null;
  evidenceLocations?: QuarantineLocationChip[];
  appealStatus?: string | null;
  appealReason?: string | null;
  appealedAt?: string | null;
  reviewedBy?: string | null;
  adminReviewNote?: string | null;
  hasPhysicalFile: boolean;
  scanLanguage?: string;
  createdAt: string;
}

const CATEGORY_META: Record<string, { label: string; dot: string; accent: string }> = {
  nsfw_explicit: { label: 'Nội dung 18+ / Nhạy cảm', dot: 'bg-rose-500', accent: 'border-l-rose-500' },
  harmful_spam: { label: 'Spam / Độc hại', dot: 'bg-rose-500', accent: 'border-l-rose-500' },
  spam_ads_scam: { label: 'Quảng cáo / Lừa đảo', dot: 'bg-rose-500', accent: 'border-l-rose-500' },
  repeat_evasion_similar: { label: 'Tái tải đối phó tệp cấm', dot: 'bg-rose-500', accent: 'border-l-rose-500' },
  manga_comic: { label: 'Truyện tranh / Manga', dot: 'bg-amber-400', accent: 'border-l-amber-400' },
  fiction_novel: { label: 'Tiểu thuyết giải trí', dot: 'bg-amber-400', accent: 'border-l-amber-400' },
  personal_pii_junk: { label: 'Hồ sơ cá nhân / CV', dot: 'bg-amber-400', accent: 'border-l-amber-400' },
  invoice_receipt_form: { label: 'Hóa đơn / Biểu mẫu', dot: 'bg-amber-400', accent: 'border-l-amber-400' },
  technical_junk: { label: 'Log máy chủ / Dữ liệu thô', dot: 'bg-amber-400', accent: 'border-l-amber-400' },
  unrelated_junk: { label: 'Phi học thuật / Rác', dot: 'bg-amber-400', accent: 'border-l-amber-400' },
  academic_reference: { label: 'Cần Admin hậu kiểm', dot: 'bg-teal-500', accent: 'border-l-teal-500' },
};

interface AdminQuarantineRowCardProps {
  item: QuarantineItem;
  busy: boolean;
  onInspectEvidence: (item: QuarantineItem, page?: number | null) => void;
  onApproveReingest: (item: QuarantineItem) => void;
  onRequestReject: (item: QuarantineItem) => void;
  onToggleLock: (item: QuarantineItem, isLocked: boolean) => void;
  onClearCooldown: (item: QuarantineItem) => void;
}

export const AdminQuarantineRowCard: React.FC<AdminQuarantineRowCardProps> = ({
  item,
  busy,
  onInspectEvidence,
  onApproveReingest,
  onRequestReject,
  onToggleLock,
  onClearCooldown,
}) => {
  const cat = CATEGORY_META[item.moderationCategory] || CATEGORY_META.unrelated_junk;
  const isLocked = item.userStatus === 'locked';
  const isCooldown = Boolean(item.isCooldownActive && (item.cooldownRemainingSeconds || 0) > 0);
  const cdMinsLeft = Math.max(1, Math.ceil((item.cooldownRemainingSeconds || 0) / 60));
  const hasActivePenalty = isLocked || isCooldown || item.strikePoints24h > 0;

  const leftBorderCls =
    item.status === 'rejected_final'
      ? 'border-l-slate-300'
      : item.status === 'appealing'
      ? 'border-l-violet-500'
      : cat.accent;

  const initial = (item.userName || item.userEmail || 'U').trim().charAt(0).toUpperCase();
  const chips = (item.evidenceLocations || []).slice(0, 3);

  return (
    <article
      data-doc-id={item.id}
      data-testid={`admin-quarantine-row-${item.id}`}
      className={`bg-white border border-slate-200/90 border-l-[3px] ${leftBorderCls} rounded-2xl p-4 shadow-[0_1px_3px_rgba(15,23,42,0.04)] space-y-3`}
    >
      {/* Tầng 1 — Tiêu đề & Vị trí vi phạm */}
      <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-2">
        <div className="flex items-start gap-2.5 min-w-0">
          <FileText className="w-4 h-4 text-slate-400 mt-0.5 shrink-0" />
          <div className="min-w-0">
            <h4 className="text-sm font-bold text-[#142B45] break-all leading-snug">{item.name}</h4>
            <p className="text-[11px] font-mono text-slate-400">
              {item.id} • {item.size} • {item.createdAt}
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2 shrink-0">
          <span className="inline-flex items-center gap-1.5 text-[11px] font-semibold text-slate-700">
            <span className={`w-2 h-2 rounded-full ${item.status === 'appealing' ? 'bg-violet-500' : cat.dot}`} />
            <span>{item.status === 'appealing' ? 'Đang khiếu nại' : cat.label}</span>
          </span>
          {item.moderationConfidence != null && (
            <span className="text-[11px] font-mono text-slate-400 tabular-nums">{item.moderationConfidence}%</span>
          )}
          {chips.map((chip, idx) => (
            <button
              key={`${chip.label}-${idx}`}
              type="button"
              data-testid={`admin-quarantine-location-chip-${item.id}-${idx}`}
              onClick={() => onInspectEvidence(item, chip.page)}
              className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md text-[10.5px] font-bold bg-slate-100 hover:bg-teal-50 text-slate-700 hover:text-[#008689] border border-slate-200 hover:border-teal-200 cursor-pointer"
            >
              <MapPin className="w-3 h-3" />
              <span>{chip.label}</span>
            </button>
          ))}
        </div>
      </div>

      {/* Tầng 2 — Nội dung vi phạm dễ đọc */}
      <div className="space-y-2">
        <div className="bg-slate-50/90 border border-slate-200/70 rounded-xl px-3 py-2 text-xs text-slate-700 leading-relaxed">
          <strong className="text-slate-900">Lý do:</strong> {item.moderationReason}
        </div>
        {item.appealReason && (
          <p className="border-l-2 border-violet-400 pl-2.5 text-xs text-slate-700 leading-relaxed">
            <strong className="text-violet-700">Giải trình ({item.appealedAt}):</strong> &ldquo;{item.appealReason}&rdquo;
          </p>
        )}
        {item.adminReviewNote && (
          <p className="text-[11px] text-slate-500 italic">
            Ghi chú Admin ({item.reviewedBy}): {item.adminReviewNote}
          </p>
        )}
      </div>

      {/* Tầng 3 — Footer */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-2.5 pt-2 border-t border-slate-100">
        <div className="flex flex-wrap items-center gap-2 min-w-0 text-xs text-slate-600">
          <span className="w-6 h-6 rounded-full bg-slate-100 border border-slate-200 text-[#142B45] text-[11px] font-bold flex items-center justify-center shrink-0">
            {initial}
          </span>
          <span className="font-semibold text-slate-800 truncate max-w-[180px]">{item.userName}</span>
          <span className="text-[11px] text-slate-400 truncate max-w-[220px]">{item.userEmail}</span>
          {isLocked ? (
            <span className="px-2 py-0.5 rounded-full bg-rose-50 text-rose-700 border border-rose-200 text-[10.5px] font-bold">
              TK đang khóa
            </span>
          ) : isCooldown ? (
            <span className="px-2 py-0.5 rounded-full bg-amber-50 text-amber-800 border border-amber-200 text-[10.5px] font-bold">
              Cooldown {cdMinsLeft}p
            </span>
          ) : item.strikePoints24h > 0 ? (
            <span className="px-2 py-0.5 rounded-full bg-amber-50 text-amber-700 border border-amber-200 text-[10.5px] font-bold tabular-nums">
              {item.strikePoints24h} điểm Strike
            </span>
          ) : (
            <span className="text-[11px] text-slate-400">0 điểm Strike</span>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-1.5 shrink-0">
          <button
            type="button"
            data-testid={`admin-quarantine-preview-btn-${item.id}`}
            data-doc-id={item.id}
            onClick={() => onInspectEvidence(item, chips[0]?.page)}
            className="h-8 px-2.5 rounded-lg text-xs font-semibold inline-flex items-center gap-1.5 whitespace-nowrap border border-slate-200 bg-white text-slate-700 hover:border-[#008689] hover:text-[#008689] cursor-pointer"
          >
            <Eye className="w-3.5 h-3.5" />
            <span>Xem vi phạm</span>
          </button>

          {item.hasPhysicalFile && (
            <button
              type="button"
              data-testid={`admin-quarantine-approve-btn-${item.id}`}
              data-doc-id={item.id}
              disabled={busy}
              onClick={() => onApproveReingest(item)}
              className="h-8 px-2.5 rounded-lg text-xs font-semibold inline-flex items-center gap-1.5 whitespace-nowrap bg-[#008689] hover:bg-[#006f72] text-white cursor-pointer disabled:opacity-50"
            >
              {busy ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <CheckCircle2 className="w-3.5 h-3.5" />}
              <span>Duyệt &amp; Nạp</span>
            </button>
          )}

          {item.status !== 'rejected_final' && (
            <button
              type="button"
              data-testid={`admin-quarantine-reject-btn-${item.id}`}
              data-doc-id={item.id}
              disabled={busy}
              onClick={() => onRequestReject(item)}
              className="h-8 px-2.5 rounded-lg text-xs font-semibold inline-flex items-center gap-1.5 whitespace-nowrap text-rose-600 hover:bg-rose-50 cursor-pointer disabled:opacity-50"
            >
              <Trash2 className="w-3.5 h-3.5" />
              <span>Từ chối</span>
            </button>
          )}

          <span className="hidden sm:inline-block w-px h-4 bg-slate-200" aria-hidden="true" />

          <button
            type="button"
            data-testid={`admin-quarantine-lock-btn-${item.id}`}
            data-doc-id={item.id}
            disabled={busy}
            onClick={() => onToggleLock(item, isLocked)}
            className={`h-8 px-2.5 rounded-lg text-xs font-semibold inline-flex items-center gap-1.5 whitespace-nowrap cursor-pointer disabled:opacity-50 ${
              isLocked
                ? 'text-emerald-700 hover:bg-emerald-50'
                : 'text-slate-600 hover:bg-rose-50 hover:text-rose-700'
            }`}
          >
            {isLocked ? <Unlock className="w-3.5 h-3.5" /> : <Lock className="w-3.5 h-3.5" />}
            <span>{isLocked ? 'Mở khóa' : 'Khóa TK'}</span>
          </button>

          {item.userId && hasActivePenalty && (
            <button
              type="button"
              data-testid={`admin-quarantine-clear-cooldown-btn-${item.id}`}
              data-doc-id={item.id}
              disabled={busy}
              onClick={() => onClearCooldown(item)}
              className="h-8 px-2.5 rounded-lg text-xs font-semibold inline-flex items-center gap-1.5 whitespace-nowrap text-amber-700 hover:bg-amber-50 cursor-pointer disabled:opacity-50"
            >
              <RefreshCw className="w-3.5 h-3.5" />
              <span>Gỡ Strike</span>
            </button>
          )}
        </div>
      </div>
    </article>
  );
};

export default AdminQuarantineRowCard;
