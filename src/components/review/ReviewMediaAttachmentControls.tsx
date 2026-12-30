import React, { useEffect, useRef, useState } from 'react';
import { Link2, PenTool, Plus, Scissors, Trash2, Upload, X } from 'lucide-react';
import { runCommand } from '../../services/quantaCommandRegistry';
import { resolveImageUrl } from '../../services/apiClient';

const MAX_UPLOAD_IMAGE_BYTES = 10 * 1024 * 1024;
const MAX_FALLBACK_BASE64_BYTES = 3 * 1024 * 1024;

export function validateAttachmentImageUrl(raw: string): string | null {
  const trimmed = String(raw || '').trim();
  if (!trimmed) return null;
  if (/^https?:\/\//i.test(trimmed)) return trimmed;
  if (trimmed.startsWith('/') && !trimmed.startsWith('//')) return trimmed;
  if (/^data:image\//i.test(trimmed)) return trimmed;
  return null;
}

interface ReviewMediaAttachmentControlsProps {
  editImageUrl: string;
  setEditImageUrl: (url: string) => void;
  setEditHasImage: (v: boolean) => void;
  editImageCaption: string;
  setEditImageCaption: (cap: string) => void;
  onOpenDiagramStudio: () => void;
  onOpenSnipper: () => void;
  onZoomImage: (url: string, caption: string) => void;
}

export const ReviewMediaAttachmentControls: React.FC<ReviewMediaAttachmentControlsProps> = ({
  editImageUrl,
  setEditImageUrl,
  setEditHasImage,
  editImageCaption,
  setEditImageCaption,
  onOpenDiagramStudio,
  onOpenSnipper,
  onZoomImage,
}) => {
  const [isAttachPopoverOpen, setIsAttachPopoverOpen] = useState(false);
  const [showUrlInput, setShowUrlInput] = useState(false);
  const [mediaError, setMediaError] = useState<string | null>(null);
  const attachPopoverRef = useRef<HTMLDivElement>(null);
  const isMountedRef = useRef(true);

  useEffect(() => {
    isMountedRef.current = true;
    return () => { isMountedRef.current = false; };
  }, []);

  useEffect(() => {
    const onOutside = (e: MouseEvent) => {
      if (attachPopoverRef.current && !attachPopoverRef.current.contains(e.target as Node)) {
        setIsAttachPopoverOpen(false);
      }
    };
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setIsAttachPopoverOpen(false);
    };
    if (isAttachPopoverOpen) {
      document.addEventListener('mousedown', onOutside);
      document.addEventListener('keydown', onKeyDown);
      return () => {
        document.removeEventListener('mousedown', onOutside);
        document.removeEventListener('keydown', onKeyDown);
      };
    }
  }, [isAttachPopoverOpen]);

  const handleUploadImageFile = async (file: File) => {
    setIsAttachPopoverOpen(false);
    setMediaError(null);
    if (!file.type || !file.type.startsWith('image/')) {
      setMediaError('Chỉ chấp nhận tệp hình ảnh (PNG, JPG, SVG, WebP).');
      return;
    }
    if (file.size > MAX_UPLOAD_IMAGE_BYTES) {
      setMediaError('Kích thước ảnh vượt quá giới hạn tối đa 10 MB.');
      return;
    }
    try {
      const uploadRes = await runCommand('exam.review', {
        action: 'upload_image',
        file,
        skipVisual: true,
        skipNavigate: true,
        silentSync: true,
      });
      if (!isMountedRef.current) return;
      if (uploadRes.ok && uploadRes.data?.imageUrl) {
        setEditImageUrl(uploadRes.data.imageUrl);
        setEditHasImage(true);
        return;
      }
    } catch (err) {
      console.warn('Lỗi tải ảnh server, dùng Data URL', err);
    }
    if (file.size > MAX_FALLBACK_BASE64_BYTES) {
      if (isMountedRef.current) {
        setMediaError('Không thể tải ảnh lên máy chủ. Vui lòng chọn ảnh nhỏ hơn 3 MB.');
      }
      return;
    }
    const reader = new FileReader();
    reader.onload = () => {
      if (!isMountedRef.current) return;
      setEditImageUrl(reader.result as string);
      setEditHasImage(true);
    };
    reader.readAsDataURL(file);
  };

  if (editImageUrl) {
    return (
      <div className="flex items-center gap-3 p-2.5 bg-slate-50 border border-slate-200 rounded-lg text-xs">
        <div className="relative group shrink-0 w-20 h-16 rounded overflow-hidden border border-slate-200 bg-white flex items-center justify-center">
          <img
            src={resolveImageUrl(editImageUrl)}
            alt="Minh họa"
            className="w-full h-full object-contain p-0.5"
          />
          <button
            data-testid="review-editor-preview-zoom-btn"
            type="button"
            onClick={() => onZoomImage(resolveImageUrl(editImageUrl) || editImageUrl, editImageCaption)}
            className="absolute inset-0 bg-black/35 hover:bg-black/50 opacity-85 hover:opacity-100 focus:opacity-100 flex items-center justify-center text-white transition-opacity text-xs font-medium cursor-pointer"
          >
            Phóng to
          </button>
        </div>

        <div className="flex-1 min-w-0 space-y-1.5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-xs font-semibold text-slate-700">Sơ đồ đính kèm:</span>
            <div className="flex items-center gap-1.5">
              <button
                data-testid="review-editor-edit-diagram-btn"
                type="button"
                onClick={onOpenDiagramStudio}
                className="h-8 px-2.5 rounded text-xs font-medium text-slate-700 bg-white hover:bg-slate-100 border border-slate-200 flex items-center gap-1 cursor-pointer"
              >
                <PenTool className="w-3 h-3 text-slate-500" />
                <span>Sửa trong Studio</span>
              </button>
              <label
                data-testid="review-editor-change-image-label"
                className="h-8 px-2.5 rounded text-xs font-medium text-slate-700 bg-white hover:bg-slate-100 border border-slate-200 cursor-pointer flex items-center gap-1"
              >
                <Upload className="w-3 h-3 text-slate-500" />
                <span>Đổi ảnh</span>
                <input
                  data-testid="review-editor-change-image-input"
                  type="file"
                  accept="image/*"
                  className="hidden"
                  onChange={(e) => {
                    const file = e.target.files?.[0];
                    e.target.value = '';
                    if (file) void handleUploadImageFile(file);
                  }}
                />
              </label>
              <button
                data-testid="review-editor-remove-image-btn"
                type="button"
                onClick={() => {
                  setEditImageUrl('');
                  setEditImageCaption('');
                  setEditHasImage(false);
                  setMediaError(null);
                }}
                className="h-8 px-2 rounded text-xs font-medium text-rose-600 hover:bg-rose-50 border border-rose-200 flex items-center gap-1 cursor-pointer"
                title="Gỡ bỏ hình ảnh"
              >
                <Trash2 className="w-3 h-3" />
                <span>Gỡ</span>
              </button>
            </div>
          </div>
          <input
            data-testid="review-editor-image-caption-input"
            type="text"
            placeholder="Ghi chú chú thích sơ đồ (tùy chọn)..."
            value={editImageCaption}
            onChange={(e) => setEditImageCaption(e.target.value)}
            className="w-full h-8 px-2.5 text-xs rounded border border-slate-200 bg-white focus:outline-none focus:border-[#008689] text-slate-700"
          />
          {mediaError && <p className="text-[11px] font-medium text-rose-600">{mediaError}</p>}
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-2">
      <div className="relative inline-block" ref={attachPopoverRef}>
        <button
          data-testid="review-editor-attach-toggle-btn"
          type="button"
          onClick={() => setIsAttachPopoverOpen((v) => !v)}
          className="flex items-center gap-1.5 h-8 text-xs font-medium text-slate-700 hover:text-slate-900 bg-white hover:bg-slate-50 px-3 rounded-lg border border-slate-200 shadow-sm cursor-pointer"
        >
          <Plus className="w-3.5 h-3.5 text-[#008689]" />
          <span>Đính kèm sơ đồ / ảnh</span>
        </button>

        {isAttachPopoverOpen && (
          <div className="absolute right-0 mt-1.5 w-64 bg-white rounded-xl shadow-xl border border-slate-200 py-1 z-popover text-xs animate-in fade-in duration-150">
            <button
              data-testid="review-editor-diagram-studio-btn"
              type="button"
              onClick={() => { onOpenDiagramStudio(); setIsAttachPopoverOpen(false); }}
              className="w-full flex items-center gap-2.5 px-3 py-2 text-slate-700 hover:bg-teal-50 hover:text-[#006d70] text-left font-medium cursor-pointer"
            >
              <PenTool className="w-4 h-4 text-[#008689] shrink-0" />
              <div>
                <div className="font-semibold text-slate-800">Mở Studio vẽ kỹ thuật</div>
                <div className="text-xs text-slate-500">Draw.io, GeoGebra, Desmos, MolView</div>
              </div>
            </button>
            <button
              data-testid="review-editor-snipper-btn"
              type="button"
              onClick={() => { onOpenSnipper(); setIsAttachPopoverOpen(false); }}
              className="w-full flex items-center gap-2.5 px-3 py-2 text-slate-700 hover:bg-teal-50 hover:text-[#006d70] text-left font-medium cursor-pointer"
            >
              <Scissors className="w-4 h-4 text-[#008689] shrink-0" />
              <div>
                <div className="font-semibold text-slate-800">Cắt hình từ giáo trình</div>
                <div className="text-xs text-slate-500">Trích xuất trực tiếp từ trang sách</div>
              </div>
            </button>
            <label className="w-full flex items-center gap-2.5 px-3 py-2 text-slate-700 hover:bg-slate-50 text-left cursor-pointer font-medium">
              <Upload className="w-4 h-4 text-slate-600 shrink-0" />
              <div>
                <div className="font-semibold text-slate-800">Tải file ảnh từ máy</div>
                <div className="text-xs text-slate-500">PNG, JPG, SVG, WebP</div>
              </div>
              <input
                data-testid="review-editor-upload-image-input"
                type="file"
                accept="image/*"
                className="hidden"
                onChange={(e) => {
                  const file = e.target.files?.[0];
                  e.target.value = '';
                  if (file) void handleUploadImageFile(file);
                }}
              />
            </label>
            <button
              data-testid="review-editor-url-btn"
              type="button"
              onClick={() => { setShowUrlInput(true); setIsAttachPopoverOpen(false); }}
              className="w-full flex items-center gap-2.5 px-3 py-2 text-slate-700 hover:bg-slate-50 text-left font-medium cursor-pointer"
            >
              <Link2 className="w-4 h-4 text-slate-600 shrink-0" />
              <div>
                <div className="font-semibold text-slate-800">Dán URL liên kết</div>
                <div className="text-xs text-slate-500">Hình ảnh từ internet</div>
              </div>
            </button>
          </div>
        )}
      </div>

      {showUrlInput && (
        <div className="flex items-center gap-2 p-2 bg-slate-50 border border-slate-200 rounded-lg text-xs">
          <input
            data-testid="review-editor-url-input"
            type="text"
            placeholder="Dán URL hình ảnh rồi nhấn Enter..."
            autoFocus
            onKeyDown={(e) => {
              if (e.key === 'Enter') {
                e.preventDefault();
                const safeUrl = validateAttachmentImageUrl((e.target as HTMLInputElement).value);
                if (!safeUrl) {
                  setMediaError('Liên kết ảnh không hợp lệ (chỉ hỗ trợ http/https, đường dẫn nội bộ hoặc data:image/).');
                  return;
                }
                setMediaError(null);
                setEditImageUrl(safeUrl);
                setEditHasImage(true);
                setShowUrlInput(false);
              } else if (e.key === 'Escape') {
                setMediaError(null);
                setShowUrlInput(false);
              }
            }}
            className="flex-1 h-8 px-2.5 rounded border border-slate-300 text-xs focus:outline-none focus:border-[#008689] bg-white"
          />
          <button
            data-testid="review-editor-url-close-btn"
            type="button"
            onClick={() => { setMediaError(null); setShowUrlInput(false); }}
            className="p-1 text-slate-500 hover:text-slate-800 cursor-pointer"
            aria-label="Đóng ô nhập URL"
          >
            <X className="w-3.5 h-3.5" />
          </button>
        </div>
      )}
      {mediaError && <p className="text-[11px] font-medium text-rose-600">{mediaError}</p>}
    </div>
  );
};
