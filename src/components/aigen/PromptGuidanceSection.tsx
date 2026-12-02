import React from 'react';
import {
  MessageSquareText,
  X,
  Lightbulb,
  Cpu,
  Sigma,
  BarChart3,
  Scale,
  Globe,
  FlaskConical,
  Target,
  Ban,
  Calculator,
  Truck,
  Code2,
  AlertTriangle,
  CheckCircle2,
  Image as ImageIcon,
} from 'lucide-react';

export interface PreflightStats {
  totalChunks: number;
  totalChars: number;
  totalImages: number;
  estimatedMaxQuestions: number;
  status?: 'ok' | 'low_context' | 'empty';
  loading?: boolean;
}

export interface PromptGuidanceSectionProps {
  value: string;
  onChange: (value: string) => void;
  domain?: string;
  onDomainChange?: (domain: string) => void;
  preflightStats?: PreflightStats | null;
  requestedTotalQuestions?: number;
}

export const PromptGuidanceSection: React.FC<PromptGuidanceSectionProps> = ({
  value,
  onChange,
  domain = 'auto',
  onDomainChange,
  preflightStats,
  requestedTotalQuestions = 0,
}) => {
  const [selectedDomain, setSelectedDomain] = React.useState<string>(domain);

  React.useEffect(() => {
    setSelectedDomain(domain || 'auto');
  }, [domain]);

  const DOMAIN_OPTIONS = [
    { id: 'auto', label: 'Tự động nhận diện', icon: Cpu, hint: 'AI tự động phân tích giáo trình để chọn chuyên gia phù hợp' },
    { id: 'stem', label: 'STEM & Kỹ thuật', icon: Sigma, hint: 'Toán, Lý, Tin học, Mạch điện, Cơ khí, Thuật toán, chuẩn LaTeX' },
    { id: 'economics', label: 'Kinh tế & QTKD', icon: BarChart3, hint: 'Kinh tế học, Quản trị, Tài chính, Kế toán, Chuỗi cung ứng, Case study' },
    { id: 'law_humanities', label: 'Pháp luật & KHXH', icon: Scale, hint: 'Luật, Triết học, Lịch sử, Tình huống pháp lý thực tiễn' },
    { id: 'languages', label: 'Ngoại ngữ', icon: Globe, hint: 'Reading Comprehension, Grammar, Cloze Test theo chuẩn CEFR' },
    { id: 'chem_env', label: 'Hóa & Môi trường', icon: FlaskConical, hint: 'Phương trình hóa học, nồng độ dung dịch, cân bằng, hóa nghiệm' },
  ];

  const handleSelectDomain = (domId: string) => {
    setSelectedDomain(domId);
    if (onDomainChange) {
      onDomainChange(domId);
    }
  };
  const presetSuggestions = [
    {
      label: 'Tình huống thực tế',
      icon: Target,
      text: 'Tập trung vào các bài toán tình huống thực tiễn, yêu cầu sinh viên phân tích và ra quyết định thay vì hỏi định nghĩa.',
    },
    {
      label: 'Tránh lý thuyết suông',
      icon: Ban,
      text: 'Tránh các câu hỏi học vẹt hoặc trích dẫn nguyên văn lý thuyết suông; câu hỏi cần kiểm tra năng lực tư duy logic.',
    },
    {
      label: 'Tính toán số liệu',
      icon: Calculator,
      text: 'Bổ sung các bài tập tính toán định lượng có số liệu cụ thể, yêu cầu áp dụng đúng công thức và đơn vị đo.',
    },
    {
      label: 'Vận tải & Logistics',
      icon: Truck,
      text: 'Lấy bối cảnh thực tế ngành Giao thông vận tải, cảng biển, chuỗi cung ứng và điều hành logistics tại Việt Nam.',
    },
    {
      label: 'Thuật toán & O(n)',
      icon: Code2,
      text: 'Ưu tiên câu hỏi về lựa chọn cấu trúc dữ liệu tối ưu, phân tích độ phức tạp thời gian/không gian của thuật toán.',
    },
  ];

  const asksForImages = /(?:hình|sơ\s*đồ|đồ\s*thị|biểu\s*đồ|ảnh\s*minh\s*họa|figure|diagram)/i.test(value || '');
  const noImagesWarning =
    Boolean(preflightStats && !preflightStats.loading && asksForImages && preflightStats.totalImages === 0);
  const lowContextWarning =
    Boolean(
      preflightStats &&
        !preflightStats.loading &&
        preflightStats.totalChunks > 0 &&
        requestedTotalQuestions > preflightStats.estimatedMaxQuestions
    );

  const handleApplyPreset = (presetText: string) => {
    if (!value.trim()) {
      onChange(presetText);
    } else if (!value.includes(presetText)) {
      onChange(`${value.trim()}\n- ${presetText}`);
    }
  };

  return (
    <div className="bg-white border border-slate-200 p-5 rounded-2xl space-y-3.5 shadow-2xs">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <div className="w-7 h-7 rounded-lg bg-teal-50 text-[#008689] flex items-center justify-center border border-teal-200">
            <MessageSquareText className="w-4 h-4" />
          </div>
          <div>
            <h2 className="text-xs font-bold text-slate-800 uppercase tracking-wider">
              3. Định Hướng &amp; Yêu Cầu Sư Phạm Bổ Sung Cho AI
            </h2>
          </div>
        </div>

        {value && (
          <button
            data-testid="aigen-prompt-clear-btn"
            type="button"
            onClick={() => onChange('')}
            className="text-[11px] font-semibold text-slate-400 hover:text-rose-600 flex items-center gap-1 transition-colors"
          >
            <X className="w-3.5 h-3.5" />
            <span>Xóa ghi chú</span>
          </button>
        )}
      </div>

      <p className="text-xs text-slate-500 leading-relaxed">
        Thầy/Cô có thể gõ chỉ đạo riêng (ví dụ: trọng tâm vào chương 2, thêm bài tập tính chi phí, tránh câu hỏi khái niệm cơ bản...). AI sẽ tích hợp chỉ đạo này trực tiếp vào đề bài.
      </p>

      {/* Domain Expert Selector */}
      <div className="space-y-1.5 pt-1">
        <label className="block text-[11px] font-bold text-slate-700">
          Chuyên gia Khảo thí AI Chuyên ngành:
        </label>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
          {DOMAIN_OPTIONS.map((opt) => {
            const isSelected = selectedDomain === opt.id;
            const IconComp = opt.icon;
            return (
              <button
                data-testid={`aigen-prompt-domain-${opt.id}-btn`}
                key={opt.id}
                type="button"
                onClick={() => handleSelectDomain(opt.id)}
                title={opt.hint}
                className={`px-2.5 py-2 rounded-xl text-left border text-xs transition-all cursor-pointer min-w-0 ${
                  isSelected
                    ? 'border-[#008689] bg-teal-50/80 text-[#006d70] font-bold shadow-2xs ring-1 ring-[#008689]/30'
                    : 'border-slate-200 hover:border-slate-300 bg-slate-50/60 text-slate-700 hover:bg-slate-100'
                }`}
              >
                <div className="flex items-center justify-between gap-2 min-w-0">
                  <span className="inline-flex items-center gap-1.5 min-w-0">
                    <IconComp className={`w-3.5 h-3.5 shrink-0 ${isSelected ? 'text-[#008689]' : 'text-slate-500'}`} />
                    <span className="leading-snug break-words">{opt.label}</span>
                  </span>
                  {isSelected && <span className="w-1.5 h-1.5 rounded-full bg-[#008689] shrink-0" />}
                </div>
              </button>
            );
          })}
        </div>
      </div>

      {/* Textarea */}
      <div className="relative">
        <textarea
          data-testid="aigen-prompt-textarea"
          rows={3}
          value={value}
          onChange={(e) => onChange(e.target.value)}
          placeholder="Nhập yêu cầu sư phạm tại đây... (VD: Ra đề thi nhấn mạnh vào ứng dụng thuật toán Dijkstra tìm đường đi ngắn nhất, có bảng trọng số, 4 phương án rõ ràng...)"
          className="w-full bg-slate-50/80 border border-slate-200 rounded-xl p-3.5 text-xs text-slate-800 placeholder-slate-400 outline-none focus:border-[#008689] focus:bg-white transition-all resize-y"
        />
        <div className="absolute right-3 bottom-3 text-[10px] text-slate-400 font-mono pointer-events-none">
          {value.length} ký tự
        </div>
      </div>

      {/* 0-Token Pre-flight Học liệu & Hình ảnh */}
      {preflightStats && !preflightStats.loading && preflightStats.totalChunks > 0 && (
        <div className="space-y-1.5">
          <div className="flex flex-wrap items-center justify-between gap-2 px-3 py-2 rounded-xl bg-slate-50 border border-slate-200 text-[11px] text-slate-600">
            <span className="inline-flex items-center gap-1.5 font-semibold text-slate-700">
              <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600" />
              Kiểm tra nhanh phạm vi đã chọn: <strong>{preflightStats.totalChunks}</strong> đoạn học liệu
            </span>
            <span className="inline-flex items-center gap-1.5 font-semibold">
              <ImageIcon className="w-3.5 h-3.5 text-[#008689]" />
              <span>
                <strong>{preflightStats.totalImages}</strong> hình ảnh trích xuất
              </span>
            </span>
          </div>
          {noImagesWarning && (
            <div className="p-2.5 rounded-xl bg-amber-50 border border-amber-200 text-[11px] text-amber-900 flex items-start gap-2">
              <AlertTriangle className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
              <span>
                <strong>Cảnh báo đầu vào:</strong> Thầy/Cô đang yêu cầu sinh câu hỏi có hình ảnh/sơ đồ, nhưng các chương đang chọn hiện có <strong>0 hình bóc tách</strong> từ giáo trình gốc. Hãy chọn thêm chương khác hoặc vẽ/chèn hình ở Bước 3.
              </span>
            </div>
          )}
          {lowContextWarning && (
            <div className="p-2.5 rounded-xl bg-amber-50 border border-amber-200 text-[11px] text-amber-900 flex items-start gap-2">
              <AlertTriangle className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
              <span>
                <strong>Phạm vi nội dung hẹp:</strong> Chương đang chọn có {preflightStats.totalChunks} đoạn (khuyến nghị tối đa ~{preflightStats.estimatedMaxQuestions} câu để tránh trùng ý khi sinh {requestedTotalQuestions} câu).
              </span>
            </div>
          )}
        </div>
      )}

      {/* Preset Chips */}
      <div className="space-y-1.5 pt-1">
        <div className="flex items-center gap-1.5 text-[11px] font-semibold text-slate-600">
          <Lightbulb className="w-3.5 h-3.5 text-amber-500" />
          <span>Gợi ý mẫu chỉ đạo nhanh (Bấm để chèn):</span>
        </div>
        <div className="flex flex-wrap gap-1.5">
          {presetSuggestions.map((p, idx) => {
            const ChipIcon = p.icon;
            return (
              <button
                data-testid={`aigen-prompt-preset-${idx}-btn`}
                key={idx}
                type="button"
                onClick={() => handleApplyPreset(p.text)}
                className="inline-flex items-center gap-1.5 text-[11px] font-medium px-2.5 py-1 rounded-xl bg-slate-100 hover:bg-teal-50 hover:text-[#008689] hover:border-teal-200 border border-slate-200/90 text-slate-700 transition-all cursor-pointer shadow-2xs active:scale-95 text-left"
              >
                <ChipIcon className="w-3 h-3 text-slate-500 shrink-0" />
                <span>{p.label}</span>
              </button>
            );
          })}
        </div>
      </div>
    </div>
  );
};
