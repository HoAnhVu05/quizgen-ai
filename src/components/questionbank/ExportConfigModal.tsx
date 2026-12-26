import React, { useEffect, useState } from 'react';
import { X, Printer, Download, FileSpreadsheet, Archive, Check, CheckSquare, Square, KeyRound, FileText, Layers } from 'lucide-react';

export type ExportActionType = 'docx' | 'pdf' | 'qti' | 'print';
export type ExportPartScope = 'all' | 'separate_sheets' | 'omr' | 'written';

export interface ExportConfirmConfig {
  action: ExportActionType;
  selectedCodes: string[];
  mergeMode: 'single' | 'zip';
  includeAnswerKey: boolean;
  includeExplanation: boolean;
  includeOmrSheet: boolean;
  omrMode?: 'single_shared' | 'per_variant';
  partScope: ExportPartScope;
}

interface ExportConfigModalProps {
  isOpen: boolean;
  initialAction: ExportActionType | null;
  availableCodes: string[];
  activeExamCode: string;
  hasOmrQuestions: boolean;
  omrCount?: number;
  writtenCount?: number;
  defaultPartScope?: ExportPartScope;
  defaultIncludeOmr: boolean;
  defaultIncludeAnswerKey?: boolean;
  defaultIncludeExplanation?: boolean;
  isExporting: boolean;
  onClose: () => void;
  onConfirm: (config: ExportConfirmConfig) => void;
}

const ACTION_META: Record<
  ExportActionType,
  { title: string; subtitle: string; confirmLabel: string; accent: string; icon: React.ReactNode }
> = {
  docx: {
    title: 'Tải Đề Thi Microsoft Word (.docx)',
    subtitle: 'Đầy đủ công thức toán OMML thật, hình ảnh, bài đọc và bố cục giống 100% bản xem trước.',
    confirmLabel: 'Tải File Word',
    accent: 'bg-[#008689] hover:bg-[#007073]',
    icon: <Download className="w-4 h-4" />,
  },
  pdf: {
    title: 'Tải Đề Thi PDF Vector & Phiếu OMR',
    subtitle: 'Xuất PDF sắc nét chuẩn A4 giống từng pixel bản xem trước, hỗ trợ gộp nhiều mã đề hoặc tách ZIP.',
    confirmLabel: 'Tải File PDF',
    accent: 'bg-emerald-600 hover:bg-emerald-700',
    icon: <FileSpreadsheet className="w-4 h-4" />,
  },
  qti: {
    title: 'Xuất Gói LMS Chuẩn IMS QTI 2.1 (.zip)',
    subtitle: 'Tương thích Canvas LMS, Moodle, Blackboard; giữ nguyên cấu trúc Phần I / II và đính kèm hình ảnh.',
    confirmLabel: 'Xuất Gói QTI 2.1',
    accent: 'bg-purple-600 hover:bg-purple-700',
    icon: <Archive className="w-4 h-4" />,
  },
  print: {
    title: 'In Trực Tiếp Tờ Đề A4',
    subtitle: 'Chọn 1 hoặc nhiều mã đề để in cùng lúc, tùy chọn in kèm bảng đáp án & lời giải.',
    confirmLabel: 'Mở Cửa Sổ In',
    accent: 'bg-slate-900 hover:bg-slate-800',
    icon: <Printer className="w-4 h-4" />,
  },
};

export const ExportConfigModal: React.FC<ExportConfigModalProps> = ({
  isOpen,
  initialAction,
  availableCodes,
  activeExamCode,
  hasOmrQuestions,
  omrCount = 0,
  writtenCount = 0,
  defaultPartScope = 'all',
  defaultIncludeOmr,
  defaultIncludeAnswerKey,
  defaultIncludeExplanation,
  isExporting,
  onClose,
  onConfirm,
}) => {
  const action: ExportActionType = initialAction || 'pdf';
  const [selectedCodes, setSelectedCodes] = useState<string[]>([]);
  const [mergeMode, setMergeMode] = useState<'single' | 'zip'>('single');
  const [includeAnswerKey, setIncludeAnswerKey] = useState<boolean>(false);
  const [includeExplanation, setIncludeExplanation] = useState<boolean>(false);
  const [includeOmrSheet, setIncludeOmrSheet] = useState<boolean>(defaultIncludeOmr);
  const [omrMode, setOmrMode] = useState<'single_shared' | 'per_variant'>('single_shared');
  const [partScope, setPartScope] = useState<ExportPartScope>(defaultPartScope);

  useEffect(() => {
    if (!isOpen) return;
    const codes = availableCodes.length > 0 ? availableCodes : [activeExamCode || '101'];
    if (action === 'print') {
      setSelectedCodes([activeExamCode || codes[0]]);
      setIncludeAnswerKey(false);
      setIncludeExplanation(false);
    } else if (action === 'qti') {
      setSelectedCodes([activeExamCode || codes[0]]);
      setIncludeAnswerKey(defaultIncludeAnswerKey !== undefined ? defaultIncludeAnswerKey : true);
      setIncludeExplanation(defaultIncludeExplanation !== undefined ? defaultIncludeExplanation : true);
    } else {
      setSelectedCodes(codes);
      setIncludeAnswerKey(defaultIncludeAnswerKey !== undefined ? defaultIncludeAnswerKey : true);
      setIncludeExplanation(defaultIncludeExplanation !== undefined ? defaultIncludeExplanation : true);
    }
    setMergeMode('single');
    setOmrMode('single_shared');
    setPartScope(defaultPartScope);
    setIncludeOmrSheet(defaultIncludeOmr && hasOmrQuestions && defaultPartScope !== 'written');
  }, [isOpen, action, availableCodes, activeExamCode, defaultIncludeOmr, defaultIncludeAnswerKey, defaultIncludeExplanation, hasOmrQuestions, defaultPartScope]);

  if (!isOpen || !initialAction) return null;

  const meta = ACTION_META[action];
  const allCodes = availableCodes.length > 0 ? availableCodes : [activeExamCode || '101'];

  const toggleCode = (code: string) => {
    setSelectedCodes((prev) => {
      if (prev.includes(code)) {
        if (prev.length === 1) return prev; // Luôn giữ ít nhất 1 mã đề
        return prev.filter((c) => c !== code);
      }
      const next = [...prev, code];
      return allCodes.filter((c) => next.includes(c));
    });
  };

  const applyPresetCount = (count: number) => {
    setSelectedCodes(allCodes.slice(0, Math.max(1, Math.min(allCodes.length, count))));
  };

  return (
    <div
      className="fixed inset-0 z-[135] bg-slate-900/60 backdrop-blur-xs flex items-center justify-center p-4"
      onClick={onClose}
    >
      <div
        role="dialog"
        data-testid="qbank-export-modal"
        className="w-full max-w-lg rounded-2xl bg-white border border-slate-200 shadow-2xl overflow-hidden animate-in fade-in zoom-in-95 duration-150"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="px-5 py-4 border-b border-slate-100 bg-slate-50/80 flex items-start justify-between gap-3">
          <div className="flex items-start gap-3">
            <div className={`w-9 h-9 rounded-xl text-white flex items-center justify-center shrink-0 ${meta.accent}`}>
              {meta.icon}
            </div>
            <div>
              <h3 className="text-sm font-bold text-slate-900">{meta.title}</h3>
              <p className="text-[11px] text-slate-500 mt-0.5 leading-relaxed">{meta.subtitle}</p>
            </div>
          </div>
          <button
            type="button"
            data-testid="qbank-export-modal-close-btn"
            onClick={onClose}
            className="p-1.5 rounded-lg text-slate-400 hover:text-slate-700 hover:bg-slate-200/70 transition-colors cursor-pointer"
            title="Đóng hộp thoại"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="p-5 space-y-4 text-xs">
          {/* 1. Chọn mã đề */}
          <div className="space-y-2">
            <div className="flex items-center justify-between gap-2">
              <span className="font-bold text-slate-800 flex items-center gap-1.5">
                <Layers className="w-3.5 h-3.5 text-[#008689]" />
                <span>Chọn mã đề cần {action === 'print' ? 'in' : 'xuất'} ({selectedCodes.length}/{allCodes.length})</span>
              </span>
              <div className="flex items-center gap-1">
                <button
                  type="button"
                  data-testid="qbank-export-modal-select-current-btn"
                  onClick={() => setSelectedCodes([activeExamCode || allCodes[0]])}
                  className={`px-2 py-0.5 rounded-md text-[11px] font-semibold border transition-colors cursor-pointer ${
                    selectedCodes.length === 1 && selectedCodes[0] === (activeExamCode || allCodes[0])
                      ? 'bg-teal-50 border-teal-300 text-[#006d70]'
                      : 'bg-white border-slate-200 text-slate-600 hover:bg-slate-50'
                  }`}
                >
                  Chỉ mã {activeExamCode || allCodes[0]}
                </button>
                {allCodes.length > 1 && (
                  <button
                    type="button"
                    data-testid="qbank-export-modal-select-all-btn"
                    onClick={() => applyPresetCount(allCodes.length)}
                    className={`px-2 py-0.5 rounded-md text-[11px] font-semibold border transition-colors cursor-pointer ${
                      selectedCodes.length === allCodes.length
                        ? 'bg-teal-50 border-teal-300 text-[#006d70]'
                        : 'bg-white border-slate-200 text-slate-600 hover:bg-slate-50'
                    }`}
                  >
                    Tất cả ({allCodes.length}/{allCodes.length})
                  </button>
                )}
              </div>
            </div>

            <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
              {allCodes.map((code) => {
                const active = selectedCodes.includes(code);
                return (
                  <button
                    key={code}
                    type="button"
                    data-testid={`qbank-export-modal-code-toggle-${code}`}
                    onClick={() => toggleCode(code)}
                    className={`px-2.5 py-2 rounded-xl border font-bold text-xs flex items-center justify-between transition-all cursor-pointer ${
                      active
                        ? 'bg-teal-50 border-[#008689] text-[#006d70] shadow-2xs'
                        : 'bg-slate-50 border-slate-200 text-slate-500 hover:bg-slate-100'
                    }`}
                  >
                    <span>Mã {code}</span>
                    {active ? <CheckSquare className="w-3.5 h-3.5 text-[#008689]" /> : <Square className="w-3.5 h-3.5 text-slate-400" />}
                  </button>
                );
              })}
            </div>
          </div>

          {/* 2. Chế độ gộp / tách file khi xuất nhiều mã đề hoặc tách 2 tờ riêng */}
          {(action === 'docx' || action === 'pdf') && (selectedCodes.length > 1 || partScope === 'separate_sheets') && (
            <div className="p-3 rounded-xl bg-slate-50 border border-slate-200 space-y-2">
              <span className="font-bold text-slate-800 block text-[11px]">
                {partScope === 'separate_sheets' && selectedCodes.length === 1
                  ? 'Cách đóng gói 2 phần (Trắc nghiệm & Tự luận):'
                  : 'Cách đóng gói nhiều mã đề:'}
              </span>
              <div className="grid grid-cols-2 gap-2">
                <button
                  type="button"
                  data-testid="qbank-export-modal-merge-single-btn"
                  onClick={() => setMergeMode('single')}
                  className={`p-2 rounded-lg border text-left transition-all cursor-pointer ${
                    mergeMode === 'single'
                      ? 'bg-white border-[#008689] text-[#006d70] ring-1 ring-[#008689]'
                      : 'bg-white/60 border-slate-200 text-slate-600'
                  }`}
                >
                  <div className="font-bold text-[11px] flex items-center gap-1">
                    <FileText className="w-3.5 h-3.5" /> Gộp thành 1 file
                  </div>
                  <div className="text-[10px] text-slate-500 mt-0.5">
                    {partScope === 'separate_sheets'
                      ? 'Tờ Phần I & Tờ Phần II tự ngắt trang sang tờ mới + có khung đề riêng'
                      : 'Mỗi mã đề tự sang trang mới'}
                  </div>
                </button>
                <button
                  type="button"
                  data-testid="qbank-export-modal-merge-zip-btn"
                  onClick={() => setMergeMode('zip')}
                  className={`p-2 rounded-lg border text-left transition-all cursor-pointer ${
                    mergeMode === 'zip'
                      ? 'bg-white border-[#008689] text-[#006d70] ring-1 ring-[#008689]'
                      : 'bg-white/60 border-slate-200 text-slate-600'
                  }`}
                >
                  <div className="font-bold text-[11px] flex items-center gap-1">
                    <Archive className="w-3.5 h-3.5" /> Tách từng file (.zip)
                  </div>
                  <div className="text-[10px] text-slate-500 mt-0.5">
                    {partScope === 'separate_sheets'
                      ? `${selectedCodes.length * 2} tệp (riêng Phần I & Phần II mỗi mã đề)`
                      : `${selectedCodes.length} tệp riêng trong 1 ZIP`}
                  </div>
                </button>
              </div>
            </div>
          )}

          {/* 2b. Tách xuất / in riêng Trắc nghiệm vs Tự luận khi đề hỗn hợp */}
          {omrCount > 0 && writtenCount > 0 && (
            <div className="p-3 rounded-xl bg-teal-50/50 border border-teal-200/80 space-y-2">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="font-bold text-slate-800 text-[11px]">
                  Phạm vi &amp; quy cách phát giấy khi {action === 'print' ? 'in' : 'xuất file'}:
                </span>
                <span className="text-[10px] text-[#006d70] font-semibold">
                  Hỗ trợ xuất cả 2 phần ra 2 tờ riêng biệt
                </span>
              </div>
              <div className="grid grid-cols-2 gap-1.5">
                <button
                  type="button"
                  data-testid="qbank-export-modal-scope-all-btn"
                  onClick={() => {
                    setPartScope('all');
                    setIncludeOmrSheet(defaultIncludeOmr && hasOmrQuestions);
                  }}
                  className={`px-2.5 py-2 rounded-lg border text-left transition-all cursor-pointer ${
                    partScope === 'all'
                      ? 'bg-white border-[#008689] text-[#006d70] shadow-2xs ring-1 ring-[#008689]'
                      : 'bg-white/70 border-slate-200 text-slate-600 hover:bg-white'
                  }`}
                >
                  <div className="text-[11px] font-bold">Chung 1 tờ ({omrCount + writtenCount} câu)</div>
                  <div className="text-[10px] text-slate-500 mt-0.5">In liền mạch Phần I rồi tới Phần II</div>
                </button>
                <button
                  type="button"
                  data-testid="qbank-export-modal-scope-separate-btn"
                  onClick={() => {
                    setPartScope('separate_sheets');
                    setIncludeOmrSheet(defaultIncludeOmr && hasOmrQuestions);
                  }}
                  className={`px-2.5 py-2 rounded-lg border text-left transition-all cursor-pointer ${
                    partScope === 'separate_sheets'
                      ? 'bg-teal-50 border-[#008689] text-[#006d70] shadow-2xs ring-1 ring-[#008689]'
                      : 'bg-white/70 border-slate-200 text-slate-600 hover:bg-white'
                  }`}
                >
                  <div className="text-[11px] font-bold">Tách 2 tờ riêng (I &amp; II)</div>
                  <div className="text-[10px] text-slate-500 mt-0.5">Đủ cả 2 phần, mỗi phần 1 tờ + khung đề riêng</div>
                </button>
                <button
                  type="button"
                  data-testid="qbank-export-modal-scope-omr-btn"
                  onClick={() => {
                    setPartScope('omr');
                    setIncludeOmrSheet(defaultIncludeOmr && hasOmrQuestions);
                  }}
                  className={`px-2.5 py-1.5 rounded-lg border text-[11px] font-bold transition-all cursor-pointer ${
                    partScope === 'omr'
                      ? 'bg-white border-blue-600 text-blue-700 shadow-2xs ring-1 ring-blue-600'
                      : 'bg-white/70 border-slate-200 text-slate-600 hover:bg-white'
                  }`}
                >
                  Chỉ Trắc nghiệm ({omrCount})
                </button>
                <button
                  type="button"
                  data-testid="qbank-export-modal-scope-written-btn"
                  onClick={() => {
                    setPartScope('written');
                    setIncludeOmrSheet(false);
                  }}
                  className={`px-2.5 py-1.5 rounded-lg border text-[11px] font-bold transition-all cursor-pointer ${
                    partScope === 'written'
                      ? 'bg-white border-amber-600 text-amber-800 shadow-2xs ring-1 ring-amber-600'
                      : 'bg-white/70 border-slate-200 text-slate-600 hover:bg-white'
                  }`}
                >
                  Chỉ Tự luận ({writtenCount})
                </button>
              </div>
            </div>
          )}

          {/* 3. Tùy chọn Đáp án, Giải thích & Phiếu OMR */}
          <div className="p-3.5 rounded-xl bg-slate-50 border border-slate-200 space-y-2.5">
            <span className="font-bold text-slate-800 flex items-center gap-1.5 text-[11px]">
              <KeyRound className="w-3.5 h-3.5 text-amber-600" />
              <span>Tùy chọn phụ lục kèm theo</span>
            </span>

            <label className="flex items-center justify-between gap-2 cursor-pointer">
              <div>
                <div className="font-semibold text-slate-800">Kèm Bảng Đáp Án Chuẩn</div>
                <div className="text-[10.5px] text-slate-500">Thêm trang bảng đáp án A-B-C-D ở cuối mỗi mã đề</div>
              </div>
              <input
                data-testid="qbank-export-modal-answerkey-checkbox"
                type="checkbox"
                checked={includeAnswerKey}
                onChange={(e) => {
                  const checked = e.target.checked;
                  setIncludeAnswerKey(checked);
                  if (!checked) setIncludeExplanation(false);
                }}
                className="w-4 h-4 accent-[#008689] cursor-pointer"
              />
            </label>

            {includeAnswerKey && (
              <label className="flex items-center justify-between gap-2 pl-4 border-l-2 border-amber-300 cursor-pointer">
                <div>
                  <div className="font-semibold text-slate-700">Kèm Lời Giải Chi Tiết &amp; Rubric</div>
                  <div className="text-[10.5px] text-slate-500">In/xuất thêm phần giải thích bên dưới bảng đáp án</div>
                </div>
                <input
                  data-testid="qbank-export-modal-explanation-checkbox"
                  type="checkbox"
                  checked={includeExplanation}
                  onChange={(e) => setIncludeExplanation(e.target.checked)}
                  className="w-4 h-4 accent-[#008689] cursor-pointer"
                />
              </label>
            )}

            {(action === 'pdf' || action === 'docx') && hasOmrQuestions && partScope !== 'written' && (
              <div className="space-y-2 pt-1 border-t border-slate-200/80">
                <label className="flex items-center justify-between gap-2 cursor-pointer">
                  <div>
                    <div className="font-semibold text-slate-800">Kèm Phiếu Tô Trắc Nghiệm OMR</div>
                    <div className="text-[10.5px] text-slate-500">Đính kèm phiếu trả lời OMR động chuẩn khổ A4 (dùng chung Word/PDF)</div>
                  </div>
                  <input
                    data-testid="qbank-export-modal-omr-checkbox"
                    type="checkbox"
                    checked={includeOmrSheet}
                    onChange={(e) => setIncludeOmrSheet(e.target.checked)}
                    className="w-4 h-4 accent-[#008689] cursor-pointer"
                  />
                </label>
                {includeOmrSheet && selectedCodes.length > 1 && (
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-1.5 pl-3 border-l-2 border-teal-300">
                    <button
                      type="button"
                      data-testid="qbank-export-modal-omr-mode-shared-btn"
                      onClick={() => setOmrMode('single_shared')}
                      className={`px-2.5 py-2 rounded-lg text-[11px] font-semibold border text-left transition-colors cursor-pointer ${
                        omrMode === 'single_shared'
                          ? 'bg-teal-50 border-[#008689] text-[#006d70]'
                          : 'bg-white border-slate-200 text-slate-600 hover:bg-slate-50'
                      }`}
                    >
                      1 phiếu chung (trống mã đề)
                    </button>
                    <button
                      type="button"
                      data-testid="qbank-export-modal-omr-mode-per-variant-btn"
                      onClick={() => setOmrMode('per_variant')}
                      className={`px-2.5 py-2 rounded-lg text-[11px] font-semibold border text-left transition-colors cursor-pointer ${
                        omrMode === 'per_variant'
                          ? 'bg-teal-50 border-[#008689] text-[#006d70]'
                          : 'bg-white border-slate-200 text-slate-600 hover:bg-slate-50'
                      }`}
                    >
                      Mỗi mã đề 1 phiếu riêng
                    </button>
                  </div>
                )}
              </div>
            )}
          </div>
        </div>

        <div className="px-5 py-3.5 border-t border-slate-100 bg-slate-50/70 flex items-center justify-end gap-2">
          <button
            type="button"
            data-testid="qbank-export-modal-cancel-btn"
            onClick={onClose}
            className="px-4 py-2 rounded-xl text-xs font-semibold text-slate-600 bg-slate-100 hover:bg-slate-200 transition-colors cursor-pointer"
          >
            Hủy
          </button>
          <button
            type="button"
            data-testid="qbank-export-modal-confirm-btn"
            disabled={isExporting || selectedCodes.length === 0}
            onClick={() =>
              onConfirm({
                action,
                selectedCodes,
                mergeMode,
                includeAnswerKey,
                includeExplanation,
                includeOmrSheet: partScope === 'written' ? false : includeOmrSheet,
                omrMode,
                partScope,
              })
            }
            className={`px-4 py-2 rounded-xl text-xs font-bold text-white flex items-center gap-1.5 shadow-sm transition-colors cursor-pointer disabled:opacity-50 ${meta.accent}`}
          >
            <Check className="w-3.5 h-3.5" />
            <span>{isExporting ? 'Đang xử lý...' : `${meta.confirmLabel} (${selectedCodes.length} mã)`}</span>
          </button>
        </div>
      </div>
    </div>
  );
};
