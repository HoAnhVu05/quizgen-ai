import React, { useRef, useState } from 'react';
import { Bot, Image as ImageIcon, RotateCcw, Sparkles, Upload } from 'lucide-react';
import { useTheme } from '../../context/ThemeContext';

const MAX_LOGO_BYTES = 1_500_000;

export const AdminBrandingLogosCard: React.FC = () => {
  const { brandLogoUrl, quantaLogoUrl, quantaLogoSize, updateBrandingLogos, currentTheme } = useTheme();
  const brandInputRef = useRef<HTMLInputElement>(null);
  const quantaInputRef = useRef<HTMLInputElement>(null);
  const [savingTarget, setSavingTarget] = useState<'brand' | 'quanta' | null>(null);
  const [statusMsg, setStatusMsg] = useState<{ type: 'success' | 'error'; text: string } | null>(null);

  const handleFileChange = (target: 'brand' | 'quanta', e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = '';
    if (!file) return;

    if (!file.type.startsWith('image/')) {
      setStatusMsg({ type: 'error', text: 'Vui lòng chọn tệp hình ảnh hợp lệ (PNG, SVG, WebP, JPG).' });
      return;
    }
    if (file.size > MAX_LOGO_BYTES) {
      setStatusMsg({ type: 'error', text: 'Ảnh logo tối đa 1.5MB. Vui lòng nén nhẹ hoặc chọn ảnh nhỏ hơn.' });
      return;
    }

    const reader = new FileReader();
    reader.onload = async () => {
      const dataUrl = typeof reader.result === 'string' ? reader.result : '';
      if (!dataUrl) return;
      setSavingTarget(target);
      setStatusMsg(null);
      const ok = await updateBrandingLogos(
        target === 'brand'
          ? { brandLogoUrl: dataUrl }
          : { quantaLogoUrl: dataUrl, quantaLogoSize: quantaLogoSize <= 56 ? 72 : quantaLogoSize }
      );
      setSavingTarget(null);
      setStatusMsg(
        ok
          ? {
              type: 'success',
              text:
                target === 'brand'
                  ? 'Đã cập nhật Logo Web trên toàn bộ hệ thống (Đăng nhập, Đăng ký, Sidebar & Tab trình duyệt).'
                  : 'Đã cập nhật Logo Quanta AI trên toàn bộ hệ thống (nút nổi, tiêu đề & khung chat).',
            }
          : { type: 'error', text: 'Đã áp dụng tạm thời trên máy, nhưng không lưu được lên máy chủ.' }
      );
    };
    reader.readAsDataURL(file);
  };

  const handleReset = async (target: 'brand' | 'quanta') => {
    setSavingTarget(target);
    setStatusMsg(null);
    const ok = await updateBrandingLogos(
      target === 'brand' ? { brandLogoUrl: '' } : { quantaLogoUrl: '', quantaLogoSize: 72 }
    );
    setSavingTarget(null);
    setStatusMsg(
      ok
        ? {
            type: 'success',
            text:
              target === 'brand'
                ? 'Đã khôi phục Logo Web mặc định.'
                : 'Đã khôi phục biểu tượng Quanta AI mặc định.',
          }
        : { type: 'error', text: 'Không thể lưu thay đổi lên máy chủ.' }
    );
  };

  return (
    <div className="bg-white border border-slate-200 rounded-2xl p-5 sm:p-6 shadow-xs space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h4 className="text-sm font-bold text-slate-900 flex items-center gap-2">
            <ImageIcon className="w-4 h-4 text-[#008689]" />
            <span>Logo Thương Hiệu Web &amp; Trợ Lý Quanta AI</span>
          </h4>
          <p className="text-xs text-slate-500 mt-0.5">
            Hỗ trợ ảnh PNG/SVG/WebP đã xóa phông nền — giữ nguyên nền trong suốt và đồng bộ tức thì từ A–Z trên toàn hệ thống.
          </p>
        </div>
        {statusMsg && (
          <span
            className={`px-3 py-1 rounded-xl text-[11px] font-semibold border ${
              statusMsg.type === 'success'
                ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                : 'bg-rose-50 text-rose-700 border-rose-200'
            }`}
          >
            {statusMsg.text}
          </span>
        )}
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {/* 1. Web Brand Logo */}
        <div className="p-4 rounded-2xl border border-slate-200/90 bg-slate-50/50 flex items-center gap-4">
          <div className="w-20 h-20 rounded-2xl border border-slate-200 bg-[radial-gradient(#cbd5e1_1px,transparent_1px)] [background-size:10px_10px] bg-white flex items-center justify-center p-2 shrink-0 overflow-hidden">
            <img
              src={brandLogoUrl || '/logo.png'}
              alt="Logo Web hiện tại"
              className="w-full h-full object-contain"
            />
          </div>

          <div className="min-w-0 flex-1 space-y-2">
            <div>
              <div className="text-xs font-bold text-slate-800">Logo Website (QuizGen AI)</div>
              <p className="text-[11px] text-slate-500 leading-snug">
                Hiển thị ở Đăng nhập, Đăng ký, Sidebar &amp; Favicon tab trình duyệt.
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <input
                data-testid="admin-themes-brand-logo-input"
                ref={brandInputRef}
                type="file"
                accept="image/png,image/webp,image/svg+xml,image/jpeg"
                onChange={(e) => handleFileChange('brand', e)}
                className="hidden"
              />
              <button
                data-testid="admin-themes-brand-logo-upload-btn"
                type="button"
                disabled={savingTarget === 'brand'}
                onClick={() => brandInputRef.current?.click()}
                style={{ backgroundColor: currentTheme.colors.primary }}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-white text-xs font-bold hover:brightness-95 transition-all cursor-pointer disabled:opacity-50"
              >
                <Upload className="w-3.5 h-3.5" />
                <span>{savingTarget === 'brand' ? 'Đang lưu...' : 'Tải logo web'}</span>
              </button>
              <button
                data-testid="admin-themes-brand-logo-reset-btn"
                type="button"
                disabled={savingTarget === 'brand' || brandLogoUrl === '/logo.png'}
                onClick={() => void handleReset('brand')}
                className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-xl bg-white hover:bg-slate-100 text-slate-600 border border-slate-200 text-xs font-semibold transition-colors cursor-pointer disabled:opacity-45 disabled:cursor-not-allowed"
              >
                <RotateCcw className="w-3.5 h-3.5" />
                <span>Mặc định</span>
              </button>
            </div>
          </div>
        </div>

        {/* 2. Quanta AI Logo */}
        <div className="p-4 rounded-2xl border border-slate-200/90 bg-slate-50/50 flex items-center gap-4">
          <div className="w-20 h-20 rounded-2xl border border-slate-200 bg-[radial-gradient(#cbd5e1_1px,transparent_1px)] [background-size:10px_10px] bg-white flex items-center justify-center p-2 shrink-0 overflow-hidden">
            {quantaLogoUrl ? (
              <img
                src={quantaLogoUrl}
                alt="Logo Quanta AI hiện tại"
                className="w-full h-full object-contain"
              />
            ) : (
              <div className="w-11 h-11 rounded-full bg-gradient-to-tr from-[#008689] to-[#00b4b8] text-white flex items-center justify-center shadow-sm">
                <Sparkles className="w-5 h-5" />
              </div>
            )}
          </div>

          <div className="min-w-0 flex-1 space-y-2">
            <div>
              <div className="text-xs font-bold text-slate-800 flex items-center gap-1.5">
                <Bot className="w-3.5 h-3.5 text-[#008689]" />
                <span>Logo Trợ Lý Quanta AI</span>
              </div>
              <p className="text-[11px] text-slate-500 leading-snug">
                Hiển thị ở nút nổi Quanta, tiêu đề hộp thoại &amp; avatar tin nhắn AI.
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <input
                data-testid="admin-themes-quanta-logo-input"
                ref={quantaInputRef}
                type="file"
                accept="image/png,image/webp,image/svg+xml,image/jpeg"
                onChange={(e) => handleFileChange('quanta', e)}
                className="hidden"
              />
              <button
                data-testid="admin-themes-quanta-logo-upload-btn"
                type="button"
                disabled={savingTarget === 'quanta'}
                onClick={() => quantaInputRef.current?.click()}
                style={{ backgroundColor: currentTheme.colors.primary }}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-white text-xs font-bold hover:brightness-95 transition-all cursor-pointer disabled:opacity-50"
              >
                <Upload className="w-3.5 h-3.5" />
                <span>{savingTarget === 'quanta' ? 'Đang lưu...' : 'Tải logo Quanta'}</span>
              </button>
              <button
                data-testid="admin-themes-quanta-logo-reset-btn"
                type="button"
                disabled={savingTarget === 'quanta' || (!quantaLogoUrl && quantaLogoSize === 72)}
                onClick={() => void handleReset('quanta')}
                className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-xl bg-white hover:bg-slate-100 text-slate-600 border border-slate-200 text-xs font-semibold transition-colors cursor-pointer disabled:opacity-45 disabled:cursor-not-allowed"
              >
                <RotateCcw className="w-3.5 h-3.5" />
                <span>Mặc định</span>
              </button>
            </div>

            {quantaLogoUrl && (
              <div className="pt-2 border-t border-slate-200/70 space-y-1">
                <div className="flex items-center justify-between text-[11px]">
                  <span className="font-semibold text-slate-600">Kích cỡ biểu tượng Quanta</span>
                  <span className="font-mono font-bold text-[#008689]">{quantaLogoSize}px</span>
                </div>
                <input
                  data-testid="admin-themes-quanta-logo-size-range"
                  type="range"
                  min={40}
                  max={112}
                  step={2}
                  value={quantaLogoSize}
                  onChange={(e) => {
                    const nextSize = Number(e.target.value);
                    void updateBrandingLogos({ quantaLogoSize: nextSize });
                  }}
                  style={{ accentColor: currentTheme.colors.primary }}
                  className="w-full h-1.5 bg-slate-200 rounded-lg cursor-pointer"
                />
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
