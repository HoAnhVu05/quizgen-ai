import React from 'react';
import {
  EXTENDED_MODERATION_DEFAULTS,
  ExtendedUploadPolicy,
  NumericModerationField,
} from './useUploadPolicy';

export interface AdminPolicyOcrAndAiSectionProps {
  moderation: ExtendedUploadPolicy['moderation'];
  getDraftValue: (field: NumericModerationField, committedVal: number) => string;
  onDraftChange: (field: NumericModerationField, value: string) => void;
  onCommitField: (field: NumericModerationField, min: number, max: number) => void;
  onToggleFlag: (field: 'nsfw_guard_enabled' | 'ai_moderation_enabled', checked: boolean) => void;
}

export const AdminPolicyOcrAndAiSection: React.FC<AdminPolicyOcrAndAiSectionProps> = ({
  moderation,
  getDraftValue,
  onDraftChange,
  onCommitField,
  onToggleFlag,
}) => (
  <>
    <div className="p-4 rounded-2xl bg-sky-50/50 border border-sky-200/80 space-y-3">
      <div>
        <div className="text-xs font-extrabold text-sky-950">
          Hạn mức OCR &amp; Hộp thoại Xác nhận Scan
        </div>
        <p className="text-[11px] text-slate-600 mt-0.5">
          Giới hạn tài nguyên OCR trên server và ngưỡng trang scan để hỏi xác nhận trước khi xử lý tài liệu ảnh nặng.
        </p>
      </div>
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
        <div>
          <label htmlFor="admin-policy-max-ocr-pages-input" className="block text-[11px] text-slate-700 font-bold mb-1">
            Trang phải OCR tối đa / giáo trình
          </label>
          <input
            id="admin-policy-max-ocr-pages-input"
            type="number"
            min={10}
            max={2000}
            data-testid="admin-policy-max-ocr-pages-input"
            value={getDraftValue(
              'max_ocr_pages_per_doc',
              moderation.max_ocr_pages_per_doc ?? EXTENDED_MODERATION_DEFAULTS.max_ocr_pages_per_doc
            )}
            onChange={(e) => onDraftChange('max_ocr_pages_per_doc', e.target.value)}
            onBlur={() => onCommitField('max_ocr_pages_per_doc', 10, 2000)}
            className="w-full px-2.5 py-1.5 rounded-lg border border-sky-200 bg-white text-xs font-bold text-slate-900"
          />
          <span className="text-[10px] text-slate-500 mt-0.5 block">Giới hạn 10 – 2000 trang (mặc định 300)</span>
        </div>
        <div>
          <label htmlFor="admin-policy-confirm-ocr-threshold-input" className="block text-[11px] text-slate-700 font-bold mb-1">
            Ngưỡng trang scan hỏi xác nhận
          </label>
          <input
            id="admin-policy-confirm-ocr-threshold-input"
            type="number"
            min={1}
            max={200}
            data-testid="admin-policy-confirm-ocr-threshold-input"
            value={getDraftValue(
              'confirm_ocr_threshold_pages',
              moderation.confirm_ocr_threshold_pages ?? EXTENDED_MODERATION_DEFAULTS.confirm_ocr_threshold_pages
            )}
            onChange={(e) => onDraftChange('confirm_ocr_threshold_pages', e.target.value)}
            onBlur={() => onCommitField('confirm_ocr_threshold_pages', 1, 200)}
            className="w-full px-2.5 py-1.5 rounded-lg border border-sky-200 bg-white text-xs font-bold text-slate-900"
          />
          <span className="text-[10px] text-slate-500 mt-0.5 block">Giới hạn 1 – 200 trang (mặc định 10)</span>
        </div>
        <div>
          <label htmlFor="admin-policy-ocr-max-seconds-input" className="block text-[11px] text-slate-700 font-bold mb-1">
            Thời gian OCR tối đa (giây)
          </label>
          <input
            id="admin-policy-ocr-max-seconds-input"
            type="number"
            min={120}
            max={7200}
            data-testid="admin-policy-ocr-max-seconds-input"
            value={getDraftValue(
              'ocr_max_seconds_per_doc',
              moderation.ocr_max_seconds_per_doc ?? EXTENDED_MODERATION_DEFAULTS.ocr_max_seconds_per_doc
            )}
            onChange={(e) => onDraftChange('ocr_max_seconds_per_doc', e.target.value)}
            onBlur={() => onCommitField('ocr_max_seconds_per_doc', 120, 7200)}
            className="w-full px-2.5 py-1.5 rounded-lg border border-sky-200 bg-white text-xs font-bold text-slate-900"
          />
          <span className="text-[10px] text-slate-500 mt-0.5 block">120 – 7200 giây (mặc định 1800s)</span>
        </div>
        <div>
          <label htmlFor="admin-policy-pending-ocr-limit-input" className="block text-[11px] text-slate-700 font-bold mb-1">
            Số file chờ xác nhận OCR tối đa
          </label>
          <input
            id="admin-policy-pending-ocr-limit-input"
            type="number"
            min={1}
            max={20}
            data-testid="admin-policy-pending-ocr-limit-input"
            value={getDraftValue(
              'pending_ocr_confirm_limit',
              moderation.pending_ocr_confirm_limit ?? EXTENDED_MODERATION_DEFAULTS.pending_ocr_confirm_limit
            )}
            onChange={(e) => onDraftChange('pending_ocr_confirm_limit', e.target.value)}
            onBlur={() => onCommitField('pending_ocr_confirm_limit', 1, 20)}
            className="w-full px-2.5 py-1.5 rounded-lg border border-sky-200 bg-white text-xs font-bold text-slate-900"
          />
          <span className="text-[10px] text-slate-500 mt-0.5 block">1 – 20 file / người dùng (mặc định 3)</span>
        </div>
      </div>
    </div>

    <div className="p-4 rounded-2xl bg-rose-50/40 border border-rose-200/80 space-y-3">
      <div>
        <div className="text-xs font-extrabold text-rose-950">
          Kiểm duyệt Ảnh 18+ &amp; AI Ngữ cảnh
        </div>
        <p className="text-[11px] text-slate-600 mt-0.5">
          Cấu hình bộ lọc ảnh nhúng nhạy cảm (NudeNet ONNX kết hợp Gemini Vision) và hậu kiểm ngữ cảnh văn bản AI.
        </p>
      </div>
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 items-start">
        <label className="flex items-start gap-2.5 p-3 rounded-xl bg-white border border-rose-200/80 cursor-pointer">
          <input
            type="checkbox"
            data-testid="admin-policy-nsfw-guard-checkbox"
            checked={moderation.nsfw_guard_enabled !== false}
            onChange={(e) => onToggleFlag('nsfw_guard_enabled', e.target.checked)}
            className="mt-0.5 w-4 h-4 rounded border-slate-300 text-[#008689] focus:ring-[#008689]"
          />
          <span className="text-xs leading-snug">
            <strong className="block text-slate-800">Bật quét ảnh nhúng 18+ (NudeNet ONNX + Gemini Vision)</strong>
            <span className="text-[10px] text-slate-500">Chặn ảnh đồi trụy nhúng trong PDF/DOCX trước khi lập chỉ mục RAG</span>
          </span>
        </label>

        <div className="p-3 rounded-xl bg-white border border-rose-200/80">
          <label htmlFor="admin-policy-nsfw-onnx-threshold-input" className="block text-[11px] text-slate-700 font-bold mb-1">
            Ngưỡng nghi ngờ ONNX (%) gửi Gemini
          </label>
          <input
            id="admin-policy-nsfw-onnx-threshold-input"
            type="number"
            min={15}
            max={90}
            data-testid="admin-policy-nsfw-onnx-threshold-input"
            disabled={moderation.nsfw_guard_enabled === false}
            value={getDraftValue(
              'nsfw_onnx_threshold_pct',
              moderation.nsfw_onnx_threshold_pct ?? EXTENDED_MODERATION_DEFAULTS.nsfw_onnx_threshold_pct
            )}
            onChange={(e) => onDraftChange('nsfw_onnx_threshold_pct', e.target.value)}
            onBlur={() => onCommitField('nsfw_onnx_threshold_pct', 15, 90)}
            className="w-full px-2.5 py-1.5 rounded-lg border border-slate-200 bg-slate-50 text-xs font-bold text-slate-900 disabled:opacity-50"
          />
          <span className="text-[10px] text-slate-500 mt-0.5 block">15% – 90% (mặc định 35%)</span>
        </div>

        <label className="flex items-start gap-2.5 p-3 rounded-xl bg-white border border-rose-200/80 cursor-pointer">
          <input
            type="checkbox"
            data-testid="admin-policy-ai-moderation-checkbox"
            checked={moderation.ai_moderation_enabled !== false}
            onChange={(e) => onToggleFlag('ai_moderation_enabled', e.target.checked)}
            className="mt-0.5 w-4 h-4 rounded border-slate-300 text-[#008689] focus:ring-[#008689]"
          />
          <span className="text-xs leading-snug">
            <strong className="block text-slate-800">Bật hậu kiểm ngữ cảnh AI (Gemini)</strong>
            <span className="text-[10px] text-slate-500">Phân biệt ảnh y khoa/giải phẫu hợp lệ với nội dung vi phạm thực sự</span>
          </span>
        </label>
      </div>
    </div>
  </>
);
