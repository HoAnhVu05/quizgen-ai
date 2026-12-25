import React, { useState, useRef, useEffect } from 'react';
import {
  Plus,
  PenTool,
  Scissors,
  Upload,
  Link2,
  X,
  Trash2,
} from 'lucide-react';
import { resolveImageUrl } from '../../services/apiClient';
import { runCommand } from '../../services/quantaCommandRegistry';
import { DiagramStudioModal } from '../DiagramStudioModal';
import { TextbookSnipperModal } from '../TextbookSnipperModal';

export interface QuestionMediaEditorProps {
  questionId: string;
  textbookName?: string;
  imageUrl: string;
  imageCaption: string;
  onImageChange: (url: string, hasImage: boolean, caption?: string) => void;
  onCaptionChange: (caption: string) => void;
  onOpenZoom?: (url: string, caption?: string) => void;
  testIdPrefix?: string;
}

/**
 * Bộ chỉnh sửa Sơ đồ / Hình ảnh minh họa gọn nhẹ dùng chung cho form biên tập câu hỏi:
 * hỗ trợ Studio vẽ kỹ thuật (Draw.io/GeoGebra/Desmos/JSME/CircuitJS), Cắt hình từ giáo trình,
 * tải file ảnh lên server (kèm fallback Data URL), dán URL, sửa chú thích và gỡ ảnh.
 */
export const QuestionMediaEditor: React.FC<QuestionMediaEditorProps> = ({
  questionId,
  textbookName,
  imageUrl,
  imageCaption,
  onImageChange,
  onCaptionChange,
  onOpenZoom,
  testIdPrefix = 'qbank-preview-edit',
}) => {
  const [isAttachPopoverOpen, setIsAttachPopoverOpen] = useState(false);
  const [showUrlInput, setShowUrlInput] = useState(false);
  const [isDiagramStudioOpen, setIsDiagramStudioOpen] = useState(false);
  const [isSnipperOpen, setIsSnipperOpen] = useState(false);
  const attachPopoverRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (!isAttachPopoverOpen) return;
    const handleOutside = (e: MouseEvent) => {
      if (attachPopoverRef.current && !attachPopoverRef.current.contains(e.target as Node)) {
        setIsAttachPopoverOpen(false);
      }
    };
    document.addEventListener('mousedown', handleOutside);
    return () => document.removeEventListener('mousedown', handleOutside);
  }, [isAttachPopoverOpen]);

  const uploadLocalImageFile = async (file: File) => {
    try {
      const cmdRes = await runCommand('exam.review', {
        action: 'upload_image',
        file,
        skipVisual: true,
        skipNavigate: true,
        silentSync: true,
      });
      if (cmdRes.ok && cmdRes.data?.imageUrl) {
        onImageChange(cmdRes.data.imageUrl, true, imageCaption);
        return;
      }
    } catch (err) {
      console.warn('Lỗi tải ảnh lên máy chủ, dùng Data URL:', err);
    }
    const reader = new FileReader();
    reader.onload = () => {
      onImageChange(reader.result as string, true, imageCaption);
    };
    reader.readAsDataURL(file);
  };

  return (
    <div className="space-y-2">
      {!imageUrl ? (
        <>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-[11px] font-bold text-slate-700">Sơ đồ / Ảnh minh họa:</span>
            <div className="relative inline-block" ref={attachPopoverRef}>
              <button
                data-testid={`${testIdPrefix}-attach-toggle-${questionId}-btn`}
                type="button"
                onClick={() => setIsAttachPopoverOpen((prev) => !prev)}
                className="flex items-center gap-1.5 text-xs font-medium text-slate-700 hover:text-slate-900 bg-white hover:bg-slate-50 px-2.5 py-1.5 rounded-lg border border-slate-200 shadow-2xs transition-colors cursor-pointer"
              >
                <Plus className="w-3.5 h-3.5 text-slate-500" />
                <span>Đính kèm sơ đồ / ảnh</span>
              </button>

              {isAttachPopoverOpen && (
                <div className="absolute right-0 mt-1.5 w-60 bg-white rounded-xl shadow-xl border border-slate-200 py-1 z-30 text-xs">
                  <button
                    data-testid={`${testIdPrefix}-studio-${questionId}-btn`}
                    type="button"
                    onClick={() => {
                      setIsDiagramStudioOpen(true);
                      setIsAttachPopoverOpen(false);
                    }}
                    className="w-full flex items-center gap-2.5 px-3 py-2 text-slate-700 hover:bg-slate-50 hover:text-[#008689] text-left transition-colors font-medium cursor-pointer"
                  >
                    <PenTool className="w-4 h-4 text-slate-500" />
                    <div>
                      <div className="font-semibold text-slate-800">Mở Studio vẽ kỹ thuật</div>
                      <div className="text-[10px] text-slate-400">Draw.io, GeoGebra, Desmos, MolView</div>
                    </div>
                  </button>

                  <button
                    data-testid={`${testIdPrefix}-snipper-${questionId}-btn`}
                    type="button"
                    onClick={() => {
                      setIsSnipperOpen(true);
                      setIsAttachPopoverOpen(false);
                    }}
                    className="w-full flex items-center gap-2.5 px-3 py-2 text-slate-700 hover:bg-slate-50 hover:text-[#008689] text-left transition-colors font-medium cursor-pointer"
                  >
                    <Scissors className="w-4 h-4 text-slate-500" />
                    <div>
                      <div className="font-semibold text-slate-800">Cắt hình từ giáo trình</div>
                      <div className="text-[10px] text-slate-400">Trích xuất trực tiếp từ trang sách</div>
                    </div>
                  </button>

                  <label
                    data-testid={`${testIdPrefix}-upload-label-${questionId}`}
                    className="w-full flex items-center gap-2.5 px-3 py-2 text-slate-700 hover:bg-slate-50 hover:text-slate-900 text-left cursor-pointer transition-colors font-medium"
                  >
                    <Upload className="w-4 h-4 text-slate-500" />
                    <div>
                      <div className="font-semibold text-slate-800">Tải file ảnh từ máy</div>
                      <div className="text-[10px] text-slate-400">PNG, JPG, SVG, WebP</div>
                    </div>
                    <input
                      data-testid={`${testIdPrefix}-upload-${questionId}-input`}
                      type="file"
                      accept="image/*"
                      className="hidden"
                      onChange={async (e) => {
                        const file = e.target.files?.[0];
                        if (file) {
                          setIsAttachPopoverOpen(false);
                          await uploadLocalImageFile(file);
                        }
                      }}
                    />
                  </label>

                  <button
                    data-testid={`${testIdPrefix}-url-toggle-${questionId}-btn`}
                    type="button"
                    onClick={() => {
                      setShowUrlInput(true);
                      setIsAttachPopoverOpen(false);
                    }}
                    className="w-full flex items-center gap-2.5 px-3 py-2 text-slate-700 hover:bg-slate-50 text-left transition-colors font-medium cursor-pointer"
                  >
                    <Link2 className="w-4 h-4 text-slate-500" />
                    <div>
                      <div className="font-semibold text-slate-800">Dán URL liên kết</div>
                      <div className="text-[10px] text-slate-400">Hình ảnh từ internet</div>
                    </div>
                  </button>
                </div>
              )}
            </div>
          </div>

          {showUrlInput && (
            <div className="flex items-center gap-2 p-2 bg-slate-50 border border-slate-200 rounded-lg text-xs">
              <input
                data-testid={`${testIdPrefix}-url-input-${questionId}-input`}
                type="text"
                placeholder="Dán URL hình ảnh rồi nhấn Enter..."
                autoFocus
                onKeyDown={(e) => {
                  if (e.key === 'Enter' && (e.target as HTMLInputElement).value.trim()) {
                    onImageChange((e.target as HTMLInputElement).value.trim(), true, imageCaption);
                    setShowUrlInput(false);
                  } else if (e.key === 'Escape') {
                    setShowUrlInput(false);
                  }
                }}
                className="flex-1 px-2.5 py-1 rounded border border-slate-300 text-xs focus:outline-none focus:border-[#008689] bg-white"
              />
              <button
                data-testid={`${testIdPrefix}-url-close-${questionId}-btn`}
                type="button"
                onClick={() => setShowUrlInput(false)}
                className="text-slate-400 hover:text-slate-600 px-1 text-xs cursor-pointer"
                title="Đóng ô nhập URL"
              >
                <X className="w-3.5 h-3.5" />
              </button>
            </div>
          )}
        </>
      ) : (
        <div className="flex items-center gap-3 p-2.5 bg-white border border-slate-200 rounded-lg text-xs">
          <div className="relative group shrink-0 w-20 h-16 rounded overflow-hidden border border-slate-200 bg-slate-50 flex items-center justify-center">
            <img
              src={resolveImageUrl(imageUrl) || imageUrl}
              alt={imageCaption || 'Sơ đồ minh họa'}
              className="w-full h-full object-contain p-0.5"
            />
            {onOpenZoom && (
              <button
                data-testid={`${testIdPrefix}-img-zoom-${questionId}-btn`}
                type="button"
                onClick={() => onOpenZoom(resolveImageUrl(imageUrl) || imageUrl, imageCaption)}
                className="absolute inset-0 bg-black/40 opacity-0 group-hover:opacity-100 flex items-center justify-center text-white transition-opacity text-[10px] font-medium cursor-pointer"
              >
                Phóng to
              </button>
            )}
          </div>

          <div className="flex-1 min-w-0 space-y-1.5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="text-[11px] font-semibold text-slate-700">Sơ đồ đính kèm:</span>
              <div className="flex flex-wrap items-center gap-1.5">
                <button
                  data-testid={`${testIdPrefix}-img-studio-${questionId}-btn`}
                  type="button"
                  onClick={() => setIsDiagramStudioOpen(true)}
                  className="px-2 py-0.5 rounded text-[11px] font-medium text-slate-700 bg-white hover:bg-slate-100 border border-slate-200 transition-colors flex items-center gap-1 cursor-pointer"
                >
                  <PenTool className="w-3 h-3 text-slate-500" />
                  <span>Vẽ lại Studio</span>
                </button>
                <button
                  data-testid={`${testIdPrefix}-img-snipper-${questionId}-btn`}
                  type="button"
                  onClick={() => setIsSnipperOpen(true)}
                  className="px-2 py-0.5 rounded text-[11px] font-medium text-slate-700 bg-white hover:bg-slate-100 border border-slate-200 transition-colors flex items-center gap-1 cursor-pointer"
                >
                  <Scissors className="w-3 h-3 text-slate-500" />
                  <span>Cắt từ sách</span>
                </button>
                <label
                  data-testid={`${testIdPrefix}-img-change-label-${questionId}`}
                  className="px-2 py-0.5 rounded text-[11px] font-medium text-slate-700 bg-white hover:bg-slate-100 border border-slate-200 cursor-pointer transition-colors flex items-center gap-1"
                >
                  <Upload className="w-3 h-3 text-slate-500" />
                  <span>Đổi ảnh</span>
                  <input
                    data-testid={`${testIdPrefix}-img-change-${questionId}-input`}
                    type="file"
                    accept="image/*"
                    className="hidden"
                    onChange={async (e) => {
                      const file = e.target.files?.[0];
                      if (file) await uploadLocalImageFile(file);
                    }}
                  />
                </label>
                <button
                  data-testid={`${testIdPrefix}-img-remove-${questionId}-btn`}
                  type="button"
                  onClick={() => onImageChange('', false, '')}
                  className="px-1.5 py-0.5 rounded text-[11px] font-medium text-rose-600 hover:bg-rose-50 border border-rose-200 transition-colors flex items-center gap-1 cursor-pointer"
                  title="Gỡ bỏ hình ảnh"
                >
                  <Trash2 className="w-3 h-3" />
                  <span>Gỡ</span>
                </button>
              </div>
            </div>

            <input
              data-testid={`${testIdPrefix}-img-caption-${questionId}-input`}
              type="text"
              placeholder="Ghi chú chú thích sơ đồ (tùy chọn)..."
              value={imageCaption}
              onChange={(e) => onCaptionChange(e.target.value)}
              className="w-full px-2.5 py-1 text-xs rounded border border-slate-200 bg-white focus:outline-none focus:border-[#008689] text-slate-700 placeholder-slate-400"
            />
          </div>
        </div>
      )}

      <DiagramStudioModal
        isOpen={isDiagramStudioOpen}
        onClose={() => setIsDiagramStudioOpen(false)}
        initialCaption={imageCaption}
        initialImageUrl={imageUrl}
        onApplyImage={(imgUrl, cap) => {
          onImageChange(imgUrl, true, cap || imageCaption);
        }}
      />

      <TextbookSnipperModal
        isOpen={isSnipperOpen}
        onClose={() => setIsSnipperOpen(false)}
        textbookName={textbookName}
        initialCaption={imageCaption}
        onApplyImage={(imgUrl, cap) => {
          onImageChange(imgUrl, true, cap || imageCaption);
        }}
      />
    </div>
  );
};

export default QuestionMediaEditor;
