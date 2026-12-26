import React, { useEffect, useRef, useState } from 'react';
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Download,
  Eye,
  GitBranch,
  Globe,
  Loader2,
  Lock,
  MoreHorizontal,
  RefreshCw,
  Share2,
  Star,
  Trash2,
  XCircle,
} from 'lucide-react';
import { OcrPreflightMeta, SimilarMatchMeta, TextbookFile } from '../../types';

export interface BookVersionNode {
  id: string;
  userId?: string;
  name: string;
  size: string;
  totalPages: number;
  chaptersCount: number;
  status: TextbookFile['status'];
  progress: number;
  stage?: string;
  statusDetail?: string;
  errorMessage?: string | null;
  ocrMeta?: OcrPreflightMeta | null;
  similarMeta?: SimilarMatchMeta | null;
  lineageId: string;
  versionNumber: number;
  isActiveVersion: boolean;
  versionNote?: string;
  isShared?: boolean;
  sharingScope?: string;
  authorName?: string;
  isOwner?: boolean;
  uploadedAt: string;
}

const ACTIVE_PROCESSING_STATUSES = new Set(['uploading', 'screening', 'extracting', 'embedding']);

export interface BookLineageVersionCardProps {
  ver: BookVersionNode;
  canSetDefault: boolean;
  busyId: string | null;
  onPreview: (ver: BookVersionNode) => void;
  onDownload: (ver: BookVersionNode) => void;
  onUse: (ver: BookVersionNode) => void;
  onSetDefault: (ver: BookVersionNode) => void;
  onToggleShareVersion?: (ver: BookVersionNode) => void;
  onOpenShareModal?: (ver: BookVersionNode) => void;
  onRequestDelete?: (ver: BookVersionNode) => void;
  onCancelProcessing?: (ver: BookVersionNode) => void;
  onRetryProcessing?: (ver: BookVersionNode) => void;
  onConfirmOcr?: (ver: BookVersionNode) => void;
  onResolveSimilar?: (ver: BookVersionNode) => void;
}

export const BookLineageVersionCard: React.FC<BookLineageVersionCardProps> = ({
  ver,
  canSetDefault,
  busyId,
  onPreview,
  onDownload,
  onUse,
  onSetDefault,
  onToggleShareVersion,
  onOpenShareModal,
  onRequestDelete,
  onCancelProcessing,
  onRetryProcessing,
  onConfirmOcr,
  onResolveSimilar,
}) => {
  const [menuOpen, setMenuOpen] = useState(false);
  const menuRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!menuOpen) return;
    const onDocClick = (ev: MouseEvent) => {
      if (menuRef.current && !menuRef.current.contains(ev.target as Node)) {
        setMenuOpen(false);
      }
    };
    document.addEventListener('mousedown', onDocClick);
    return () => document.removeEventListener('mousedown', onDocClick);
  }, [menuOpen]);

  const isProcessing = ACTIVE_PROCESSING_STATUSES.has(String(ver.status || '').toLowerCase());
  const isReady = ver.status === 'ready';
  const isPublic = Boolean(ver.isShared) && String(ver.sharingScope || 'private').toLowerCase() !== 'private';
  const isBusy = busyId === ver.id;
  const pct = Math.max(0, Math.min(100, Number(ver.progress || 0)));

  return (
    <div
      data-testid={`textbook-lineage-node-${ver.id}`}
      data-doc-id={ver.id}
      className={`relative rounded-2xl border p-4 transition-all ${
        ver.isActiveVersion
          ? 'bg-teal-50/35 border-[#008689]/40 shadow-2xs'
          : 'bg-white border-slate-200 hover:border-slate-300'
      }`}
    >
      <span
        className={`absolute -left-[19px] top-5 w-3.5 h-3.5 rounded-full border-2 border-white shadow-2xs ${
          ver.isActiveVersion ? 'bg-[#008689]' : isProcessing ? 'bg-amber-400' : 'bg-slate-300'
        }`}
      />

      <div className="space-y-2.5">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div className="space-y-1 min-w-0 flex-1">
            <div className="flex items-center gap-2 flex-wrap">
              <span className="px-2 py-0.5 rounded-full text-[11px] font-extrabold bg-slate-900 text-white font-mono">
                v{ver.versionNumber}
              </span>
              {ver.isActiveVersion && (
                <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-bold bg-teal-50 text-[#008689] border border-teal-200">
                  <Star className="w-3 h-3 fill-[#008689] text-[#008689]" />
                  <span>Mặc định</span>
                </span>
              )}
              {ver.status === 'awaiting_ocr_confirm' && (
                <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-bold bg-amber-50 text-amber-800 border border-amber-200">
                  <AlertTriangle className="w-3 h-3" />
                  <span>Chờ xác nhận OCR</span>
                </span>
              )}
              {ver.status === 'awaiting_lineage_confirm' && (
                <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-bold bg-amber-50 text-amber-800 border border-amber-200">
                  <GitBranch className="w-3 h-3" />
                  <span>Chờ xác nhận trùng lặp</span>
                </span>
              )}
              {(ver.status === 'error' || ver.status === 'cancelled') && (
                <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-bold bg-rose-50 text-rose-700 border border-rose-200">
                  <XCircle className="w-3 h-3" />
                  <span>{ver.status === 'cancelled' ? 'Đã hủy' : 'Lỗi xử lý'}</span>
                </span>
              )}
              <span className="text-xs font-bold text-slate-900 truncate">{ver.name}</span>
            </div>
            <p className="text-[11px] text-slate-500">
              {ver.totalPages} trang · {ver.chaptersCount} chương · {ver.size} · {ver.uploadedAt}
            </p>
            {ver.versionNote && (
              <p className="text-[11px] text-slate-600">Ghi chú: {ver.versionNote}</p>
            )}
          </div>
        </div>

        {/* Live processing progress bar inside lineage modal */}
        {isProcessing && (
          <div className="space-y-1.5 pt-1">
            <div className="flex items-center justify-between gap-2 text-[11px]">
              <span className="inline-flex items-center gap-1.5 text-[#008689] font-semibold">
                <Loader2 className="w-3.5 h-3.5 animate-spin" />
                <span>{ver.stage || ver.statusDetail || 'Đang xử lý bóc tách nội dung...'}</span>
              </span>
              <span className="font-mono font-bold text-slate-700">{pct}%</span>
            </div>
            <div className="w-full h-1.5 rounded-full bg-slate-100 overflow-hidden">
              <div
                className="h-full bg-[#008689] transition-all duration-300"
                style={{ width: `${Math.max(4, pct)}%` }}
              />
            </div>
            {canSetDefault && onCancelProcessing && (
              <div className="flex justify-end">
                <button
                  type="button"
                  data-testid={`textbook-lineage-cancel-btn-${ver.id}`}
                  disabled={isBusy}
                  onClick={() => onCancelProcessing(ver)}
                  className="px-2.5 py-1 rounded-lg text-[11px] font-semibold text-rose-600 hover:bg-rose-50 cursor-pointer disabled:opacity-50"
                >
                  Dừng quét
                </button>
              </div>
            )}
          </div>
        )}

        {/* Non-ready actionable states */}
        {ver.status === 'awaiting_ocr_confirm' && canSetDefault && (
          <div className="flex items-center justify-end gap-2 pt-1">
            {onConfirmOcr && (
              <button
                type="button"
                data-testid={`textbook-lineage-ocr-confirm-btn-${ver.id}`}
                onClick={() => onConfirmOcr(ver)}
                className="px-3 py-1.5 rounded-xl bg-amber-500 hover:bg-amber-600 text-white text-[11px] font-bold cursor-pointer"
              >
                Xác nhận OCR
              </button>
            )}
            {onRequestDelete && (
              <button
                type="button"
                data-testid={`textbook-lineage-delete-btn-${ver.id}`}
                onClick={() => onRequestDelete(ver)}
                className="px-2.5 py-1.5 rounded-xl text-rose-600 hover:bg-rose-50 text-[11px] font-semibold cursor-pointer"
              >
                Xóa
              </button>
            )}
          </div>
        )}

        {ver.status === 'awaiting_lineage_confirm' && canSetDefault && (
          <div className="flex items-center justify-end gap-2 pt-1">
            {onResolveSimilar && (
              <button
                type="button"
                data-testid={`textbook-lineage-resolve-similar-btn-${ver.id}`}
                onClick={() => onResolveSimilar(ver)}
                className="px-3 py-1.5 rounded-xl bg-[#008689] hover:bg-[#006d70] text-white text-[11px] font-bold cursor-pointer"
              >
                Xác nhận trùng lặp
              </button>
            )}
            {onRequestDelete && (
              <button
                type="button"
                data-testid={`textbook-lineage-delete-btn-${ver.id}`}
                onClick={() => onRequestDelete(ver)}
                className="px-2.5 py-1.5 rounded-xl text-rose-600 hover:bg-rose-50 text-[11px] font-semibold cursor-pointer"
              >
                Xóa
              </button>
            )}
          </div>
        )}

        {(ver.status === 'error' || ver.status === 'cancelled') && (
          <div className="space-y-1.5 pt-1">
            {ver.errorMessage && (
              <p className="text-[11px] text-rose-700 bg-rose-50/70 border border-rose-100 rounded-lg px-2.5 py-1.5">
                {ver.errorMessage}
              </p>
            )}
            {canSetDefault && (
              <div className="flex items-center justify-end gap-2">
                {onRetryProcessing && (
                  <button
                    type="button"
                    data-testid={`textbook-lineage-retry-btn-${ver.id}`}
                    disabled={isBusy}
                    onClick={() => onRetryProcessing(ver)}
                    className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-xl bg-slate-900 hover:bg-slate-800 text-white text-[11px] font-bold cursor-pointer disabled:opacity-50"
                  >
                    <RefreshCw className="w-3 h-3" />
                    <span>Quét lại</span>
                  </button>
                )}
                {onRequestDelete && (
                  <button
                    type="button"
                    data-testid={`textbook-lineage-delete-btn-${ver.id}`}
                    onClick={() => onRequestDelete(ver)}
                    className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-xl text-rose-600 hover:bg-rose-50 text-[11px] font-semibold cursor-pointer"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                    <span>Xóa</span>
                  </button>
                )}
              </div>
            )}
          </div>
        )}

        {/* Single-row clean actions for Ready versions */}
        {isReady && (
          <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-slate-100">
            <div>
              {canSetDefault && onToggleShareVersion ? (
                <button
                  type="button"
                  data-testid={`textbook-lineage-share-toggle-${ver.id}`}
                  disabled={isBusy}
                  onClick={() => onToggleShareVersion(ver)}
                  title={isPublic ? 'Bản này đang chia sẻ lên Thư viện. Bấm để chuyển riêng tư chỉ bản này.' : 'Bản này đang Riêng tư. Bấm để chia sẻ riêng bản này lên Thư viện.'}
                  className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[11px] font-semibold border transition-colors cursor-pointer disabled:opacity-50 ${
                    isPublic
                      ? 'bg-teal-50 text-[#008689] border-teal-200 hover:bg-teal-100'
                      : 'bg-slate-50 text-slate-500 border-slate-200 hover:bg-slate-100'
                  }`}
                >
                  {isPublic ? <Globe className="w-3 h-3" /> : <Lock className="w-3 h-3" />}
                  <span>{isPublic ? 'Thư viện' : 'Riêng tư'}</span>
                </button>
              ) : (
                <span className={`inline-flex items-center gap-1 text-[11px] font-medium ${isPublic ? 'text-[#008689]' : 'text-slate-400'}`}>
                  {isPublic ? <Globe className="w-3 h-3" /> : <Lock className="w-3 h-3" />}
                  <span>{isPublic ? 'Thư viện' : 'Riêng tư'}</span>
                </span>
              )}
            </div>

            <div className="flex items-center gap-1">
              <button
                type="button"
                data-testid={`textbook-lineage-preview-btn-${ver.id}`}
                onClick={() => onPreview(ver)}
                title="Xem tệp gốc"
                aria-label="Xem tệp gốc"
                className="p-1.5 rounded-lg text-slate-500 hover:text-slate-800 hover:bg-slate-100 transition-colors cursor-pointer"
              >
                <Eye className="w-4 h-4" />
              </button>

              <button
                type="button"
                data-testid={`textbook-lineage-download-btn-${ver.id}`}
                onClick={() => onDownload(ver)}
                title="Tải xuống phiên bản này"
                aria-label="Tải xuống phiên bản này"
                className="p-1.5 rounded-lg text-slate-500 hover:text-slate-800 hover:bg-slate-100 transition-colors cursor-pointer"
              >
                <Download className="w-4 h-4" />
              </button>

              <button
                type="button"
                data-testid={`textbook-lineage-use-btn-${ver.id}`}
                onClick={() => onUse(ver)}
                className="ml-1 px-3 py-1.5 rounded-xl bg-[#008689] hover:bg-[#006b6e] text-white text-[11px] font-bold inline-flex items-center gap-1 cursor-pointer transition-colors"
              >
                <span>Sinh đề</span>
                <ArrowRight className="w-3 h-3" />
              </button>

              <div className="relative" ref={menuRef}>
                <button
                  type="button"
                  data-testid={`textbook-lineage-more-btn-${ver.id}`}
                  aria-label="Tùy chọn phiên bản"
                  title="Thêm tùy chọn"
                  onClick={() => setMenuOpen((o) => !o)}
                  className="p-1.5 rounded-lg text-slate-500 hover:text-slate-800 hover:bg-slate-100 transition-colors cursor-pointer"
                >
                  <MoreHorizontal className="w-4 h-4" />
                </button>

                {menuOpen && (
                  <div
                    role="menu"
                    className="absolute right-0 mt-1.5 w-60 rounded-xl bg-white border border-slate-200 shadow-xl py-1.5 z-30"
                  >
                    {canSetDefault && !ver.isActiveVersion && (
                      <button
                        type="button"
                        data-testid={`textbook-lineage-set-default-btn-${ver.id}`}
                        disabled={isBusy}
                        onClick={() => {
                          setMenuOpen(false);
                          onSetDefault(ver);
                        }}
                        className="w-full text-left px-3 py-2 hover:bg-slate-50 flex items-start gap-2 cursor-pointer disabled:opacity-50"
                      >
                        {isBusy ? (
                          <Loader2 className="w-3.5 h-3.5 mt-0.5 animate-spin text-[#008689] shrink-0" />
                        ) : (
                          <CheckCircle2 className="w-3.5 h-3.5 mt-0.5 text-[#008689] shrink-0" />
                        )}
                        <span className="flex flex-col">
                          <span className="text-[11px] font-bold text-slate-800">Đặt làm bản mặc định</span>
                          <span className="text-[10px] text-slate-400">Hiển thị làm bản đại diện trên kho &amp; thư viện</span>
                        </span>
                      </button>
                    )}

                    {onOpenShareModal && (
                      <button
                        type="button"
                        data-testid={`textbook-lineage-share-modal-btn-${ver.id}`}
                        onClick={() => {
                          setMenuOpen(false);
                          onOpenShareModal(ver);
                        }}
                        className="w-full text-left px-3 py-2 hover:bg-slate-50 flex items-center gap-2 text-[11px] font-semibold text-slate-700 cursor-pointer"
                      >
                        <Share2 className="w-3.5 h-3.5 text-slate-500" />
                        <span>Chia sẻ bản này...</span>
                      </button>
                    )}

                    {canSetDefault && onRequestDelete && (
                      <>
                        <div className="my-1 border-t border-slate-100" />
                        <button
                          type="button"
                          data-testid={`textbook-lineage-delete-btn-${ver.id}`}
                          onClick={() => {
                            setMenuOpen(false);
                            onRequestDelete(ver);
                          }}
                          className="w-full text-left px-3 py-2 hover:bg-rose-50 flex items-center gap-2 text-[11px] font-semibold text-rose-600 cursor-pointer"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                          <span>Xóa phiên bản này</span>
                        </button>
                      </>
                    )}
                  </div>
                )}
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
};
