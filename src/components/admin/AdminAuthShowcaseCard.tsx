import React, { useEffect, useRef, useState } from 'react';
import {
  ArrowDown,
  ArrowUp,
  Copy,
  Eye,
  EyeOff,
  Film,
  Image as ImageIcon,
  Layers,
  Loader2,
  Plus,
  RotateCcw,
  Save,
  Trash2,
  Upload,
} from 'lucide-react';
import { useTheme } from '../../context/ThemeContext';
import {
  DEFAULT_SHOWCASE_SLIDES,
  resolveShowcaseMediaUrl,
  ShowcaseIconKey,
  ShowcaseSlideConfig,
} from '../../data/defaultShowcaseSlides';
import apiClient, { API_BASE } from '../../services/apiClient';

const ICON_OPTIONS: { value: ShowcaseIconKey; label: string }[] = [
  { value: 'PlayCircle', label: 'Video / Play' },
  { value: 'Sparkles', label: 'AI / Sáng tạo' },
  { value: 'BookOpen', label: 'Giáo trình / Sách' },
  { value: 'FileCheck2', label: 'Đề thi / OMR' },
  { value: 'Users', label: 'Cộng đồng / Nhóm' },
  { value: 'ShieldCheck', label: 'Bảo mật / 2FA' },
  { value: 'Bot', label: 'Trợ lý Quanta' },
  { value: 'Layers', label: 'Hệ sinh thái' },
];

function serializeHighlights(items: { label: string; detail: string }[]): string {
  return (items || [])
    .map((h) => (h.detail ? `${h.label} | ${h.detail}` : h.label))
    .filter(Boolean)
    .join('\n');
}

function parseHighlights(raw: string): { label: string; detail: string }[] {
  return raw
    .split('\n')
    .map((line) => line.trim())
    .filter(Boolean)
    .map((line) => {
      const idx = line.indexOf('|');
      if (idx === -1) return { label: line, detail: '' };
      return {
        label: line.slice(0, idx).trim(),
        detail: line.slice(idx + 1).trim(),
      };
    });
}

export const AdminAuthShowcaseCard: React.FC<{ currentUserEmail?: string }> = ({ currentUserEmail }) => {
  const { showcaseSlides, updateShowcaseSlides, currentTheme } = useTheme();
  const [draftSlides, setDraftSlides] = useState<ShowcaseSlideConfig[]>(() =>
    JSON.parse(JSON.stringify(showcaseSlides))
  );
  const [selectedIdx, setSelectedIdx] = useState<number>(0);
  const [highlightsText, setHighlightsText] = useState<string>(() =>
    serializeHighlights(showcaseSlides[0]?.highlights || [])
  );
  const [saving, setSaving] = useState(false);
  const [uploadingKind, setUploadingKind] = useState<'image' | 'video' | null>(null);
  const [statusMsg, setStatusMsg] = useState<{ type: 'success' | 'error'; text: string } | null>(null);

  const imageInputRef = useRef<HTMLInputElement>(null);
  const videoInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    setDraftSlides(JSON.parse(JSON.stringify(showcaseSlides)));
    setSelectedIdx((prev) => {
      const safeIdx = Math.min(prev, Math.max(0, showcaseSlides.length - 1));
      setHighlightsText(serializeHighlights(showcaseSlides[safeIdx]?.highlights || []));
      return safeIdx;
    });
  }, [showcaseSlides]);

  const activeSlide = draftSlides[selectedIdx] || draftSlides[0];

  const selectSlide = (idx: number, sourceList = draftSlides) => {
    const safeIdx = Math.max(0, Math.min(idx, sourceList.length - 1));
    setSelectedIdx(safeIdx);
    setHighlightsText(serializeHighlights(sourceList[safeIdx]?.highlights || []));
  };

  const updateActiveField = <K extends keyof ShowcaseSlideConfig>(field: K, value: ShowcaseSlideConfig[K]) => {
    setDraftSlides((prev) =>
      prev.map((item, idx) => (idx === selectedIdx ? { ...item, [field]: value } : item))
    );
  };

  const handleAddSlide = () => {
    const newId = `tab-${Date.now().toString(36)}`;
    const newSlide: ShowcaseSlideConfig = {
      id: newId,
      badge: 'Tính năng mới',
      title: 'Tiêu đề tab giới thiệu mới',
      description: 'Mô tả ngắn gọn giá trị nổi bật cho giảng viên khi đăng nhập hệ thống.',
      image: '/showcase/ai-quiz.jpg',
      video: '',
      iconKey: 'Sparkles',
      highlights: [
        { label: 'Điểm nổi bật 1', detail: 'Mô tả chi tiết ưu điểm tính năng' },
      ],
      footerNote: 'Đồng bộ trên hệ thống QuizGen AI',
      enabled: true,
      durationSec: 5,
    };
    const next = [...draftSlides, newSlide];
    setDraftSlides(next);
    selectSlide(next.length - 1, next);
    setStatusMsg(null);
  };

  const handleDuplicateSlide = () => {
    if (!activeSlide) return;
    const copy: ShowcaseSlideConfig = {
      ...JSON.parse(JSON.stringify(activeSlide)),
      id: `${activeSlide.id}-copy-${Date.now().toString(36).slice(-4)}`,
      title: `${activeSlide.title} (Bản sao)`,
    };
    const next = [
      ...draftSlides.slice(0, selectedIdx + 1),
      copy,
      ...draftSlides.slice(selectedIdx + 1),
    ];
    setDraftSlides(next);
    selectSlide(selectedIdx + 1, next);
    setStatusMsg(null);
  };

  const handleDeleteSlide = () => {
    if (draftSlides.length <= 1) {
      setStatusMsg({ type: 'error', text: 'Cần giữ lại ít nhất 1 tab giới thiệu trên trang Đăng nhập.' });
      return;
    }
    const next = draftSlides.filter((_, idx) => idx !== selectedIdx);
    setDraftSlides(next);
    selectSlide(Math.max(0, selectedIdx - 1), next);
    setStatusMsg(null);
  };

  const handleMoveSlide = (direction: -1 | 1) => {
    const targetIdx = selectedIdx + direction;
    if (targetIdx < 0 || targetIdx >= draftSlides.length) return;
    const next = [...draftSlides];
    const [moved] = next.splice(selectedIdx, 1);
    next.splice(targetIdx, 0, moved);
    setDraftSlides(next);
    selectSlide(targetIdx, next);
  };

  const handleMediaUpload = async (kind: 'image' | 'video', e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = '';
    if (!file || !activeSlide) return;

    const maxBytes = kind === 'video' ? 40 * 1024 * 1024 : 5 * 1024 * 1024;
    if (file.size > maxBytes) {
      setStatusMsg({
        type: 'error',
        text: kind === 'video' ? 'Video tải lên tối đa 40MB.' : 'Ảnh tải lên tối đa 5MB.',
      });
      return;
    }

    setUploadingKind(kind);
    setStatusMsg(null);
    try {
      const res = await apiClient.fetch(`${API_BASE}/theme/showcase/upload`, {
        method: 'POST',
        headers: {
          'Content-Type': file.type || 'application/octet-stream',
          'X-File-Name': encodeURIComponent(file.name || 'media'),
        },
        body: file,
      });
      if (res.ok) {
        const data = await res.json();
        const mediaPath = String(data?.mediaPath || '');
        if (mediaPath) {
          if (kind === 'video') {
            updateActiveField('video', mediaPath);
            if (!activeSlide.durationSec || activeSlide.durationSec <= 5) {
              updateActiveField('durationSec', 30);
            }
          } else {
            updateActiveField('image', mediaPath);
          }
          setStatusMsg({
            type: 'success',
            text: `Đã tải ${kind === 'video' ? 'video' : 'ảnh'} lên máy chủ. Hãy bấm "Lưu & Đồng bộ" để áp dụng.`,
          });
          return;
        }
      }
      if (kind === 'image') {
        const reader = new FileReader();
        reader.onload = () => {
          if (typeof reader.result === 'string') {
            updateActiveField('image', reader.result);
            setStatusMsg({
              type: 'success',
              text: 'Đã chèn ảnh trực tiếp vào tab. Bấm "Lưu & Đồng bộ" để cập nhật.',
            });
          }
        };
        reader.readAsDataURL(file);
      } else {
        setStatusMsg({ type: 'error', text: 'Không thể tải video lên máy chủ. Vui lòng kiểm tra kết nối backend.' });
      }
    } catch {
      setStatusMsg({ type: 'error', text: 'Lỗi kết nối khi tải tệp media lên máy chủ.' });
    } finally {
      setUploadingKind(null);
    }
  };

  const handleSaveAll = async () => {
    setSaving(true);
    setStatusMsg(null);
    const syncedSlides = draftSlides.map((s, idx) =>
      idx === selectedIdx ? { ...s, highlights: parseHighlights(highlightsText) } : s
    );
    setDraftSlides(syncedSlides);
    const ok = await updateShowcaseSlides(syncedSlides, currentUserEmail);
    setSaving(false);
    setStatusMsg(
      ok
        ? { type: 'success', text: 'Đã lưu & đồng bộ toàn bộ tab giới thiệu lên Trang Đăng nhập / Đăng ký!' }
        : { type: 'error', text: 'Đã lưu tạm trên trình duyệt, nhưng không đồng bộ được lên máy chủ.' }
    );
  };

  const handleResetDefaults = async () => {
    setSaving(true);
    setStatusMsg(null);
    const defaultsCopy: ShowcaseSlideConfig[] = JSON.parse(JSON.stringify(DEFAULT_SHOWCASE_SLIDES));
    setDraftSlides(defaultsCopy);
    selectSlide(0, defaultsCopy);
    const ok = await updateShowcaseSlides([], currentUserEmail);
    setSaving(false);
    setStatusMsg(
      ok
        ? { type: 'success', text: 'Đã khôi phục 6 tab giới thiệu mặc định ban đầu.' }
        : { type: 'error', text: 'Đã khôi phục trên giao diện, nhưng không lưu được lên máy chủ.' }
    );
  };

  const previewVideo = resolveShowcaseMediaUrl(activeSlide?.video);
  const previewImage = resolveShowcaseMediaUrl(activeSlide?.image);

  return (
    <div className="bg-white border border-slate-200 rounded-2xl p-4 sm:p-5 shadow-xs space-y-4">
      {/* Header + Primary Actions */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h4 className="text-sm font-bold text-slate-900 flex items-center gap-2">
            <Layers className="w-4 h-4 text-[#008689]" />
            <span>Quản Lý Tab Giới Thiệu Trang Đăng Nhập / Đăng Ký</span>
          </h4>
          <p className="text-xs text-slate-500 mt-0.5">
            Thêm mới, sắp xếp, ẩn/hiện hoặc sửa nội dung, ảnh, video và thời lượng cho từng tab bên trái màn hình Đăng nhập.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2 shrink-0">
          <button
            data-testid="admin-showcase-add-tab-btn"
            type="button"
            onClick={handleAddSlide}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-teal-50 hover:bg-teal-100 text-[#008689] border border-teal-200 text-xs font-bold transition-colors cursor-pointer"
          >
            <Plus className="w-3.5 h-3.5" />
            <span>Thêm tab</span>
          </button>

          <button
            data-testid="admin-showcase-reset-btn"
            type="button"
            disabled={saving}
            onClick={() => void handleResetDefaults()}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-white hover:bg-slate-100 text-slate-600 border border-slate-200 text-xs font-semibold transition-colors cursor-pointer disabled:opacity-50"
          >
            <RotateCcw className="w-3.5 h-3.5" />
            <span>Mặc định</span>
          </button>

          <button
            data-testid="admin-showcase-save-btn"
            type="button"
            disabled={saving}
            onClick={() => void handleSaveAll()}
            style={{ backgroundColor: currentTheme.colors.primary }}
            className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-xl text-white text-xs font-bold shadow-xs hover:opacity-95 transition-opacity cursor-pointer disabled:opacity-50"
          >
            {saving ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Save className="w-3.5 h-3.5" />}
            <span>Lưu &amp; Đồng bộ</span>
          </button>
        </div>
      </div>

      {statusMsg && (
        <div
          className={`px-3.5 py-2.5 rounded-xl text-xs font-medium border ${
            statusMsg.type === 'success'
              ? 'bg-emerald-50 border-emerald-200 text-emerald-800'
              : 'bg-rose-50 border-rose-200 text-rose-700'
          }`}
        >
          {statusMsg.text}
        </div>
      )}

      {/* Slide Selector Bar + Order/Visibility Controls */}
      <div className="p-3 rounded-2xl bg-slate-50 border border-slate-200/80 flex flex-col sm:flex-row sm:items-center justify-between gap-2.5">
        <div className="flex-1 min-w-0 flex items-center gap-2">
          <label htmlFor="admin-showcase-slide-select" className="text-xs font-bold text-slate-700 shrink-0">
            Tab đang sửa ({selectedIdx + 1}/{draftSlides.length}):
          </label>
          <select
            id="admin-showcase-slide-select"
            data-testid="admin-showcase-slide-select"
            value={selectedIdx}
            onChange={(e) => selectSlide(Number(e.target.value))}
            className="flex-1 min-w-0 px-3 py-1.5 rounded-xl border border-slate-200 bg-white text-xs font-semibold text-slate-800 focus:outline-none focus:ring-2 focus:ring-teal-500/30"
          >
            {draftSlides.map((s, idx) => (
              <option key={s.id} value={idx}>
                {idx + 1}. {s.title} {s.enabled === false ? '(Đang ẩn)' : ''}
              </option>
            ))}
          </select>
        </div>

        <div className="flex flex-wrap items-center gap-1.5 shrink-0">
          <button
            data-testid="admin-showcase-toggle-enabled-btn"
            type="button"
            onClick={() => updateActiveField('enabled', activeSlide?.enabled === false)}
            className={`inline-flex items-center gap-1 px-2.5 py-1.5 rounded-xl text-xs font-semibold border transition-colors cursor-pointer ${
              activeSlide?.enabled === false
                ? 'bg-amber-50 border-amber-200 text-amber-800'
                : 'bg-emerald-50 border-emerald-200 text-emerald-800'
            }`}
            title="Ẩn hoặc hiện tab này trên màn hình Đăng nhập"
          >
            {activeSlide?.enabled === false ? <EyeOff className="w-3.5 h-3.5" /> : <Eye className="w-3.5 h-3.5" />}
            <span>{activeSlide?.enabled === false ? 'Đang ẩn' : 'Đang hiện'}</span>
          </button>

          <button
            data-testid="admin-showcase-move-up-btn"
            type="button"
            disabled={selectedIdx === 0}
            onClick={() => handleMoveSlide(-1)}
            className="p-1.5 rounded-xl bg-white hover:bg-slate-100 border border-slate-200 text-slate-600 disabled:opacity-40 cursor-pointer"
            title="Đưa tab lên trước"
          >
            <ArrowUp className="w-3.5 h-3.5" />
          </button>

          <button
            data-testid="admin-showcase-move-down-btn"
            type="button"
            disabled={selectedIdx >= draftSlides.length - 1}
            onClick={() => handleMoveSlide(1)}
            className="p-1.5 rounded-xl bg-white hover:bg-slate-100 border border-slate-200 text-slate-600 disabled:opacity-40 cursor-pointer"
            title="Đưa tab xuống sau"
          >
            <ArrowDown className="w-3.5 h-3.5" />
          </button>

          <button
            data-testid="admin-showcase-duplicate-btn"
            type="button"
            onClick={handleDuplicateSlide}
            className="p-1.5 rounded-xl bg-white hover:bg-slate-100 border border-slate-200 text-slate-600 cursor-pointer"
            title="Nhân bản tab này"
          >
            <Copy className="w-3.5 h-3.5" />
          </button>

          <button
            data-testid="admin-showcase-delete-btn"
            type="button"
            disabled={draftSlides.length <= 1}
            onClick={handleDeleteSlide}
            className="p-1.5 rounded-xl bg-white hover:bg-rose-50 border border-slate-200 hover:border-rose-200 text-rose-600 disabled:opacity-40 cursor-pointer"
            title="Xóa tab này"
          >
            <Trash2 className="w-3.5 h-3.5" />
          </button>
        </div>
      </div>

      {/* Active Slide Form + Media Preview */}
      {activeSlide && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
          {/* Left: Text Fields */}
          <div className="lg:col-span-7 space-y-3">
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
              <div>
                <label className="block text-[11px] font-bold text-slate-600 mb-1">Nhãn góc ảnh (Badge)</label>
                <input
                  data-testid="admin-showcase-badge-input"
                  type="text"
                  value={activeSlide.badge}
                  onChange={(e) => updateActiveField('badge', e.target.value)}
                  placeholder="VD: Công nghệ AI Khảo thí"
                  className="w-full px-3 py-1.5 rounded-xl border border-slate-200 text-xs text-slate-800 focus:outline-none focus:ring-2 focus:ring-teal-500/30"
                />
              </div>

              <div>
                <label className="block text-[11px] font-bold text-slate-600 mb-1">Biểu tượng (Icon)</label>
                <select
                  data-testid="admin-showcase-icon-select"
                  value={activeSlide.iconKey}
                  onChange={(e) => updateActiveField('iconKey', e.target.value as ShowcaseIconKey)}
                  className="w-full px-3 py-1.5 rounded-xl border border-slate-200 text-xs text-slate-800 bg-white focus:outline-none focus:ring-2 focus:ring-teal-500/30"
                >
                  {ICON_OPTIONS.map((opt) => (
                    <option key={opt.value} value={opt.value}>
                      {opt.label}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="block text-[11px] font-bold text-slate-600 mb-1">Thời lượng (giây)</label>
                <input
                  data-testid="admin-showcase-duration-input"
                  type="number"
                  min={2}
                  max={180}
                  value={activeSlide.durationSec ?? 5}
                  onChange={(e) => updateActiveField('durationSec', Math.max(2, Math.min(180, Number(e.target.value) || 5)))}
                  className="w-full px-3 py-1.5 rounded-xl border border-slate-200 text-xs text-slate-800 focus:outline-none focus:ring-2 focus:ring-teal-500/30"
                />
              </div>
            </div>

            <div>
              <label className="block text-[11px] font-bold text-slate-600 mb-1">Tiêu đề chính của tab</label>
              <input
                data-testid="admin-showcase-title-input"
                type="text"
                value={activeSlide.title}
                onChange={(e) => updateActiveField('title', e.target.value)}
                placeholder="Nhập tiêu đề tab..."
                className="w-full px-3 py-1.5 rounded-xl border border-slate-200 text-xs font-semibold text-slate-900 focus:outline-none focus:ring-2 focus:ring-teal-500/30"
              />
            </div>

            <div>
              <label className="block text-[11px] font-bold text-slate-600 mb-1">Mô tả chi tiết</label>
              <textarea
                data-testid="admin-showcase-description-textarea"
                rows={2}
                value={activeSlide.description}
                onChange={(e) => updateActiveField('description', e.target.value)}
                placeholder="Nhập đoạn mô tả..."
                className="w-full px-3 py-1.5 rounded-xl border border-slate-200 text-xs text-slate-800 focus:outline-none focus:ring-2 focus:ring-teal-500/30"
              />
            </div>

            <div>
              <label className="block text-[11px] font-bold text-slate-600 mb-1">
                Các ý nổi bật (mỗi dòng 1 ý theo dạng: <code className="text-[#008689]">Tiêu đề | Mô tả ngắn</code>)
              </label>
              <textarea
                data-testid="admin-showcase-highlights-textarea"
                rows={3}
                value={highlightsText}
                onChange={(e) => {
                  const val = e.target.value;
                  setHighlightsText(val);
                  updateActiveField('highlights', parseHighlights(val));
                }}
                placeholder="7 dạng câu hỏi chuẩn | Trắc nghiệm, Đúng/Sai, Điền khuyết..."
                className="w-full px-3 py-1.5 rounded-xl border border-slate-200 text-xs text-slate-800 font-mono focus:outline-none focus:ring-2 focus:ring-teal-500/30"
              />
            </div>

            <div>
              <label className="block text-[11px] font-bold text-slate-600 mb-1">Ghi chú chân thẻ (Footer note)</label>
              <input
                data-testid="admin-showcase-footer-input"
                type="text"
                value={activeSlide.footerNote}
                onChange={(e) => updateActiveField('footerNote', e.target.value)}
                placeholder="VD: Đồng bộ trực tiếp với ChromaDB Vector Search"
                className="w-full px-3 py-1.5 rounded-xl border border-slate-200 text-xs text-slate-800 focus:outline-none focus:ring-2 focus:ring-teal-500/30"
              />
            </div>
          </div>

          {/* Right: Image & Video Controls + Live Preview */}
          <div className="lg:col-span-5 space-y-3">
            <div className="rounded-xl border border-slate-200 bg-slate-900 overflow-hidden aspect-video relative flex items-center justify-center">
              {previewVideo ? (
                <video
                  key={previewVideo}
                  src={previewVideo}
                  poster={previewImage || undefined}
                  controls
                  muted
                  playsInline
                  className="w-full h-full object-cover"
                />
              ) : previewImage ? (
                <img src={previewImage} alt={activeSlide.title} className="w-full h-full object-cover" />
              ) : (
                <div className="text-xs text-slate-400">Chưa có ảnh/video minh họa</div>
              )}
              <span className="absolute top-2 left-2 px-2 py-0.5 rounded-md bg-white/90 text-slate-800 text-[10px] font-bold shadow-xs">
                {previewVideo ? 'Video Preview' : 'Image Preview'}
              </span>
            </div>

            <div className="space-y-2">
              <label className="block text-[11px] font-bold text-slate-600">
                Ảnh minh họa (URL hoặc tải ảnh lên)
              </label>
              <div className="flex items-center gap-1.5">
                <input
                  data-testid="admin-showcase-image-url-input"
                  type="text"
                  value={activeSlide.image}
                  onChange={(e) => updateActiveField('image', e.target.value)}
                  placeholder="/showcase/ai-quiz.jpg hoặc https://..."
                  className="flex-1 min-w-0 px-3 py-1.5 rounded-xl border border-slate-200 text-xs text-slate-800 focus:outline-none focus:ring-2 focus:ring-teal-500/30"
                />
                <input
                  ref={imageInputRef}
                  data-testid="admin-showcase-image-file-input"
                  type="file"
                  accept="image/png,image/jpeg,image/webp,image/svg+xml,image/gif"
                  className="hidden"
                  onChange={(e) => void handleMediaUpload('image', e)}
                />
                <button
                  data-testid="admin-showcase-image-upload-btn"
                  type="button"
                  disabled={uploadingKind === 'image'}
                  onClick={() => imageInputRef.current?.click()}
                  className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-700 text-xs font-semibold shrink-0 cursor-pointer disabled:opacity-50"
                >
                  {uploadingKind === 'image' ? (
                    <Loader2 className="w-3.5 h-3.5 animate-spin" />
                  ) : (
                    <ImageIcon className="w-3.5 h-3.5" />
                  )}
                  <span>Tải ảnh</span>
                </button>
              </div>
            </div>

            <div className="space-y-2">
              <label className="block text-[11px] font-bold text-slate-600">
                Video giới thiệu (tùy chọn — MP4/WebM hoặc để trống nếu chỉ dùng ảnh)
              </label>
              <div className="flex items-center gap-1.5">
                <input
                  data-testid="admin-showcase-video-url-input"
                  type="text"
                  value={activeSlide.video || ''}
                  onChange={(e) => updateActiveField('video', e.target.value)}
                  placeholder="/showcase/quizgen-intro-30s.mp4 hoặc để trống"
                  className="flex-1 min-w-0 px-3 py-1.5 rounded-xl border border-slate-200 text-xs text-slate-800 focus:outline-none focus:ring-2 focus:ring-teal-500/30"
                />
                <input
                  ref={videoInputRef}
                  data-testid="admin-showcase-video-file-input"
                  type="file"
                  accept="video/mp4,video/webm,video/ogg,video/quicktime"
                  className="hidden"
                  onChange={(e) => void handleMediaUpload('video', e)}
                />
                <button
                  data-testid="admin-showcase-video-upload-btn"
                  type="button"
                  disabled={uploadingKind === 'video'}
                  onClick={() => videoInputRef.current?.click()}
                  className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-700 text-xs font-semibold shrink-0 cursor-pointer disabled:opacity-50"
                >
                  {uploadingKind === 'video' ? (
                    <Loader2 className="w-3.5 h-3.5 animate-spin" />
                  ) : (
                    <Upload className="w-3.5 h-3.5" />
                  )}
                  <span>Tải video</span>
                </button>
                {activeSlide.video && (
                  <button
                    data-testid="admin-showcase-video-clear-btn"
                    type="button"
                    onClick={() => updateActiveField('video', '')}
                    className="inline-flex items-center gap-1 px-2 py-1.5 rounded-xl bg-rose-50 hover:bg-rose-100 text-rose-600 text-xs font-semibold shrink-0 cursor-pointer"
                    title="Gỡ video khỏi tab này"
                  >
                    <Film className="w-3.5 h-3.5" />
                    <span>Gỡ</span>
                  </button>
                )}
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
