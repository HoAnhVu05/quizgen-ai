import React, { useState, useMemo, useRef } from 'react';
import { InlineMath, BlockMath } from 'react-katex';
import {
  LifeBuoy,
  PhoneCall,
  Mail,
  Send,
  CheckCircle2,
  FileQuestion,
  Layers,
  ArrowRight,
  BookOpen,
  Sparkles,
  ExternalLink,
  Sliders,
  Copy,
  Check,
  Compass,
  Paperclip,
  Image as ImageIcon,
  X,
  Wand2,
  CheckCheck,
  Printer,
  ChevronDown,
  ChevronUp,
  Download,
} from 'lucide-react';
import { ScreenId } from '../types';
import { downloadQuestionsAsDocx, quickPrintQuestions } from './copilot/copilotExportHelpers';
import { QuantaMetricCard, QuantaWorkflowStepCard } from './copilot/QuantaLiveCard';

export interface RawQuestionPayload {
  id?: string;
  question: string;
  options: (string | { id?: string; label?: string; text?: string })[];
  correctAnswerId?: string;
  correctAnswer?: string;
  explanation?: string;
  bloomLevel?: string;
  chapter?: string;
  textbookName?: string;
}

export interface ImportExamActionData {
  title?: string;
  targetScreen?: ScreenId;
  autoExecute?: boolean;
  questions: RawQuestionPayload[];
}

export interface PatchQuestionActionData {
  questionId: string;
  questionIndex?: number;
  autoExecute?: boolean;
  diffSummary?: string;
  patch: {
    question?: string;
    questionText?: string;
    questionType?: string;
    answerMode?: string;
    points?: number;
    sectionTitle?: string;
    options?: { id: string; label?: string; text: string }[];
    correctAnswerId?: string;
    shortAnswer?: string;
    sampleAnswer?: string;
    essayRubric?: any;
    statements?: any[];
    matchingPairs?: any[];
    answerLines?: number;
    explanation?: string;
    bloomLevel?: string;
    hasFormula?: boolean;
  };
}

export interface SupportTicketActionData {
  title: string;
  category?: 'payment' | 'system_bug' | 'academic' | 'other';
  description: string;
  autoSubmit?: boolean;
  phone?: string;
  files?: File[];
}

export interface ExamBlueprintActionData {
  documentName?: string;
  documentId?: string;
  chapter?: string;
  questionCount: number;
  bloomRatio?: {
    know?: number;
    understand?: number;
    apply?: number;
    analyze?: number;
  };
}

export interface NavigateActionData {
  targetScreen: ScreenId;
  label?: string;
}

export interface ExportDocxActionData {
  title?: string;
  fileName?: string;
  downloadUrl?: string;
  questionCount?: number;
  questions: RawQuestionPayload[];
  format?: 'docx' | 'pdf' | 'zip' | 'bundle' | string;
  source?: string;
}

export interface DisambiguationChoiceItem {
  id: string;
  label: string;
  subtitle?: string;
}

export interface DisambiguationChoicesActionData {
  sessionId?: string;
  session_id?: string;
  prompt?: string;
  choices?: DisambiguationChoiceItem[];
}

export interface QuantaAction {
  type: 'support_ticket' | 'exam_blueprint' | 'navigate' | 'patch_question' | 'import_exam' | 'export_docx' | 'virtual_hands' | 'confirmation_required' | 'disambiguation_choices' | 'DISPLAY_METRIC_CARD' | 'metric_card' | 'workflow_live' | string;
  data: any;
}

interface QuantaMarkdownRendererProps {
  content: string;
  actions?: QuantaAction[];
  onNavigate?: (screen: ScreenId) => void;
  onSubmitTicket?: (ticketData: SupportTicketActionData) => Promise<boolean> | void;
  onAutoGenerateExam?: (blueprint: ExamBlueprintActionData) => void;
  onPatchQuestion?: (patchData: PatchQuestionActionData) => Promise<boolean> | void;
  onImportExam?: (data: ImportExamActionData, targetScreen?: ScreenId) => Promise<boolean> | void;
  onSelectDisambiguation?: (sessionId: string, choiceId: string, label: string) => void;
}

/**
 * Phân tách các phần tử inline: KaTeX ($...$), Bold (**...**), Italic (*...*), Code (`...`), Link ([...](...))
 */
const renderInlineContent = (text: string): React.ReactNode[] => {
  if (!text) return [];

  // Regex nhận diện KaTeX inline ($...$), Inline Code (`...`), Bold (**...**), Italic (*...*), Link ([...](...))
  const regex = /(\$(?:\\\$|[^\$\n])+\$|`[^`\n]+`|\*\*[^*]+?\*\*|\*[^*]+?\*|\[[^\]]+\]\([^)]+\))/g;
  const parts: React.ReactNode[] = [];
  let lastIndex = 0;
  let match: RegExpExecArray | null;

  while ((match = regex.exec(text)) !== null) {
    if (match.index > lastIndex) {
      parts.push(text.substring(lastIndex, match.index));
    }

    const token = match[0];
    const key = `inline-${match.index}`;

    if (token.startsWith('$') && token.endsWith('$')) {
      const mathExp = token.slice(1, -1).trim();
      try {
        parts.push(
          <span key={key} className="inline-math-wrapper mx-0.5 text-teal-800 font-medium">
            <InlineMath math={mathExp} />
          </span>
        );
      } catch {
        parts.push(<span key={key} className="font-mono text-red-500">{token}</span>);
      }
    } else if (token.startsWith('`') && token.endsWith('`')) {
      const codeStr = token.slice(1, -1);
      parts.push(
        <code
          key={key}
          className="px-1.5 py-0.5 mx-0.5 bg-slate-100 text-slate-800 rounded text-[11px] font-mono border border-slate-200"
        >
          {codeStr}
        </code>
      );
    } else if (token.startsWith('**') && token.endsWith('**')) {
      const boldText = token.slice(2, -2);
      parts.push(
        <strong key={key} className="font-bold text-slate-900">
          {renderInlineContent(boldText)}
        </strong>
      );
    } else if (token.startsWith('*') && token.endsWith('*')) {
      const italicText = token.slice(1, -1);
      parts.push(
        <em key={key} className="italic text-slate-800">
          {renderInlineContent(italicText)}
        </em>
      );
    } else if (token.startsWith('[') && token.includes('](') && token.endsWith(')')) {
      const linkMatch = token.match(/\[([^\]]+)\]\(([^)]+)\)/);
      if (linkMatch) {
        const rawHref = (linkMatch[2] || '').trim();
        const isSafeHref = /^(https?:\/\/|mailto:|tel:|\/(?!\/))/i.test(rawHref);
        if (!isSafeHref) {
          parts.push(
            <span key={key} className="text-slate-700 font-medium">
              {linkMatch[1]}
            </span>
          );
        } else {
          parts.push(
            <a
              key={key}
              href={rawHref}
              target="_blank"
              rel="noopener noreferrer"
              className="text-teal-700 hover:text-teal-800 underline font-medium inline-flex items-center gap-0.5"
            >
              {linkMatch[1]}
              <ExternalLink className="w-2.5 h-2.5" />
            </a>
          );
        }
      } else {
        parts.push(token);
      }
    } else {
      parts.push(token);
    }

    lastIndex = match.index + token.length;
  }

  if (lastIndex < text.length) {
    parts.push(text.substring(lastIndex));
  }

  return parts;
};

// ── Interactive Support Ticket Card Component ───────────────────────────────
const SupportTicketCard: React.FC<{
  data: SupportTicketActionData;
  onSubmitTicket?: (data: SupportTicketActionData) => Promise<boolean> | void;
}> = ({ data, onSubmitTicket }) => {
  const [editableTitle, setEditableTitle] = useState(data.title || '');
  const [editableDesc, setEditableDesc] = useState(data.description || '');
  const [note, setNote] = useState('');
  const [files, setFiles] = useState<File[]>([]);
  const [previews, setPreviews] = useState<{ id: string; url: string; name: string; size: string }[]>([]);
  const [isSent, setIsSent] = useState<boolean>(Boolean(data.autoSubmit));
  const [isExpandedNote, setIsExpandedNote] = useState(false);
  const [sentFileCount, setSentFileCount] = useState(0);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const handleAddFiles = (newFiles: FileList | File[]) => {
    const validFiles: File[] = [];
    const newPreviews: { id: string; url: string; name: string; size: string }[] = [];

    Array.from(newFiles).forEach((f) => {
      if (f.type.startsWith('image/')) {
        if (f.size <= 10 * 1024 * 1024) {
          validFiles.push(f);
          newPreviews.push({
            id: `${Date.now()}-${Math.random().toString(36).substring(2, 7)}`,
            url: URL.createObjectURL(f),
            name: f.name,
            size: f.size > 1024 * 1024 ? `${(f.size / (1024 * 1024)).toFixed(1)} MB` : `${Math.round(f.size / 1024)} KB`,
          });
        }
      }
    });

    if (validFiles.length > 0) {
      setFiles((prev) => [...prev, ...validFiles]);
      setPreviews((prev) => [...prev, ...newPreviews]);
    }
  };

  const handleRemoveFile = (index: number) => {
    if (previews[index]?.url) {
      URL.revokeObjectURL(previews[index].url);
    }
    setFiles((prev) => prev.filter((_, i) => i !== index));
    setPreviews((prev) => prev.filter((_, i) => i !== index));
  };

  const handlePaste = (e: React.ClipboardEvent) => {
    if (e.clipboardData.files && e.clipboardData.files.length > 0) {
      e.preventDefault();
      handleAddFiles(e.clipboardData.files);
    }
  };

  const handleSend = async () => {
    setIsSubmitting(true);
    setSentFileCount(files.length);
    try {
      let ok = false;
      if (onSubmitTicket) {
        const res = await onSubmitTicket({
          ...data,
          title: editableTitle.trim() || data.title,
          description: `${editableDesc.trim() || data.description}${note.trim() ? ` (Ghi chú: ${note.trim()})` : ''}`,
          files,
        });
        ok = res !== false;
      }
      if (ok) {
        setIsSent(true);
      }
    } catch {
      // Giữ nguyên biểu mẫu chưa gửi để người dùng có thể thử lại.
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div
      className="my-3 p-3.5 bg-gradient-to-br from-amber-50 to-orange-50 border border-amber-200/90 rounded-2xl shadow-sm text-slate-800 space-y-2.5"
      onPaste={handlePaste}
    >
      <div className="flex items-center justify-between pb-2 border-b border-amber-200/60">
        <div className="flex items-center gap-2">
          <div className="w-6 h-6 rounded-lg bg-amber-500 text-white flex items-center justify-center shrink-0 shadow-sm">
            <LifeBuoy className="w-3.5 h-3.5" />
          </div>
          <div>
            <h4 className="text-xs font-bold text-slate-900 tracking-tight">Phiếu Hỗ Trợ Kỹ Thuật & Đối Soát</h4>
            <span className="text-[10px] text-amber-800 font-medium">Quanta Butler lập phiếu ưu tiên</span>
          </div>
        </div>
        <span className="px-2 py-0.5 bg-amber-200/70 text-amber-900 rounded-full text-[9px] font-bold uppercase tracking-wider">
          {data.category === 'payment' ? 'Thanh toán' : 'Sự cố'}
        </span>
      </div>

      <div className="space-y-2 text-xs">
        {!isSent ? (
          <div className="bg-white/95 p-2.5 rounded-xl border border-amber-200/80 space-y-2">
            <input
              data-testid="markdown-ticket-title-input"
              type="text"
              value={editableTitle}
              onChange={(e) => setEditableTitle(e.target.value)}
              placeholder="Tiêu đề sự cố / yêu cầu..."
              className="w-full px-2.5 py-1.5 bg-slate-50 border border-slate-200 rounded-lg text-[11px] font-semibold text-slate-900 focus:outline-none focus:ring-1 focus:ring-amber-500"
            />
            <textarea
              data-testid="markdown-ticket-desc-input"
              rows={4}
              value={editableDesc}
              onChange={(e) => setEditableDesc(e.target.value)}
              placeholder="Mô tả chi tiết lỗi hoặc nội dung cần hỗ trợ..."
              className="w-full min-h-[110px] p-2.5 bg-slate-50 border border-slate-200 rounded-lg text-xs leading-relaxed text-slate-700 focus:outline-none focus:ring-1 focus:ring-amber-500 break-words whitespace-pre-wrap resize-y custom-scrollbar"
            />
            <input
              data-testid="markdown-ticket-note-input"
              type="text"
              placeholder="Mã giao dịch / ghi chú thêm (không bắt buộc)..."
              value={note}
              onChange={(e) => setNote(e.target.value)}
              className="w-full px-2.5 py-1.5 bg-slate-50 border border-slate-200 rounded-lg text-[11px] placeholder:text-slate-400 focus:outline-none focus:ring-1 focus:ring-amber-500 text-slate-800"
            />
            <div>
              <input
                data-testid="markdown-ticket-file-input"
                ref={fileInputRef}
                type="file"
                accept="image/*"
                multiple
                className="hidden"
                onChange={(e) => {
                  if (e.target.files) handleAddFiles(e.target.files);
                  e.target.value = '';
                }}
              />
              {previews.length > 0 && (
                <div className="grid grid-cols-3 gap-2 mb-2">
                  {previews.map((item, idx) => (
                    <div key={item.id} className="relative group rounded-lg overflow-hidden border border-amber-300 bg-amber-50/50 aspect-video flex items-center justify-center">
                      <img src={item.url} alt={item.name} className="w-full h-full object-cover" />
                      <button
                        type="button"
                        data-testid={`markdown-ticket-remove-file-btn-${idx}`}
                        onClick={() => handleRemoveFile(idx)}
                        className="absolute top-1 right-1 w-4 h-4 bg-red-600/90 text-white rounded-full flex items-center justify-center opacity-80 hover:opacity-100"
                        title="Xóa ảnh này"
                      >
                        <X className="w-2.5 h-2.5" />
                      </button>
                    </div>
                  ))}
                </div>
              )}
              <button
                type="button"
                data-testid="markdown-ticket-attach-btn"
                onClick={() => fileInputRef.current?.click()}
                className="w-full py-1.5 px-2 bg-amber-50 hover:bg-amber-100 text-amber-900 border border-dashed border-amber-300 rounded-lg text-[11px] font-semibold flex items-center justify-center gap-1.5 transition-colors cursor-pointer"
              >
                <Paperclip className="w-3.5 h-3.5 text-amber-700" />
                <span>{previews.length > 0 ? `Đã chọn ${previews.length} ảnh (Bấm để thêm)` : 'Đính kèm ảnh chụp lỗi / biên lai (hoặc Ctrl+V)'}</span>
              </button>
            </div>

            <div className="flex items-center gap-2 pt-0.5">
              <button
                type="button"
                data-testid="markdown-ticket-submit-btn"
                onClick={handleSend}
                disabled={isSubmitting || (!editableTitle.trim() && !editableDesc.trim())}
                className="flex-1 py-2 px-3 bg-amber-600 hover:bg-amber-700 active:scale-[0.99] text-white font-bold text-xs rounded-xl shadow-sm transition-all flex items-center justify-center gap-1.5 cursor-pointer disabled:opacity-40"
              >
                <Send className="w-3.5 h-3.5" />
                <span>{isSubmitting ? 'Đang gửi...' : 'Gửi Ticket Đến Ban Quản Trị'}</span>
              </button>
              <a
                href="https://zalo.me/0364591363"
                target="_blank"
                rel="noopener noreferrer"
                className="px-2.5 py-2 bg-white hover:bg-slate-50 border border-amber-200 text-amber-900 rounded-xl text-[11px] font-bold flex items-center gap-1 shadow-2xs shrink-0"
              >
                <PhoneCall className="w-3.5 h-3.5 text-amber-600" />
                <span>Zalo</span>
              </a>
            </div>
          </div>
        ) : (
          <>
            <div className="bg-white/80 p-2.5 rounded-xl border border-amber-200/50 space-y-1">
              <p className="font-semibold text-slate-900 text-xs">{editableTitle || data.title}</p>
              <p className="text-xs text-slate-600 leading-relaxed break-words whitespace-pre-wrap">{editableDesc || data.description}</p>
            </div>

            {/* Trạng thái xác nhận đã gửi tới Ban Quản Trị */}
            <div className="p-2.5 bg-emerald-50 border border-emerald-300 rounded-xl text-emerald-900 space-y-1.5 text-xs">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-1.5">
                  <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" />
                  <span className="font-bold text-[11px]">Đã gửi phiếu tới Ban Quản Trị!</span>
                </div>
                <span className="px-1.5 py-0.5 bg-emerald-100 text-emerald-800 text-[9px] font-bold rounded">
                  ĐÃ TIẾP NHẬN
                </span>
              </div>
              <p className="text-[10px] text-emerald-700 leading-relaxed">
                {sentFileCount > 0
                  ? `Kèm ${sentFileCount} ảnh chụp sự cố đã được đồng bộ vào hệ thống Helpdesk.`
                  : 'Hệ thống Helpdesk đã tạo ticket và phân công kỹ thuật viên ưu tiên xử lý phản hồi của Thầy/Cô (SLA 15 phút).'}
              </p>

              <div className="flex items-center justify-between pt-1 border-t border-emerald-200/60">
                <button
                  type="button"
                  data-testid="markdown-ticket-toggle-note-btn"
                  onClick={() => setIsExpandedNote(!isExpandedNote)}
                  className="text-emerald-800 hover:text-emerald-950 font-semibold text-[10px] flex items-center gap-1 cursor-pointer"
                >
                  <Paperclip className="w-3 h-3 text-emerald-600" />
                  <span>{isExpandedNote ? 'Thu gọn bổ sung' : 'Đính kèm thêm ảnh chụp sự cố / Ghi chú'}</span>
                </button>
                <a
                  href="https://zalo.me/0364591363"
                  target="_blank"
                  rel="noopener noreferrer"
                  className="px-2 py-0.5 bg-white hover:bg-slate-50 border border-emerald-200 text-emerald-900 rounded-md text-[10px] font-bold flex items-center gap-1 shadow-2xs"
                >
                  <PhoneCall className="w-3 h-3 text-emerald-600" />
                  <span>Zalo 0364591363</span>
                </a>
              </div>
            </div>
          </>
        )}

        {/* Phần đính kèm mở rộng sau khi đã gửi nếu người dùng muốn bổ sung thêm ảnh hoặc note */}
        {isSent && isExpandedNote && (
          <div className="p-2.5 bg-white rounded-xl border border-amber-200 space-y-2 mt-2">
            <textarea
              data-testid="markdown-ticket-extra-note-input"
              rows={2}
              placeholder="Bổ sung ghi chú thêm cho Admin..."
              value={note}
              onChange={(e) => setNote(e.target.value)}
              className="w-full min-h-[50px] p-2.5 bg-slate-50 border border-slate-200 rounded-lg text-xs leading-relaxed placeholder:text-slate-400 focus:outline-none focus:ring-1 focus:ring-amber-500 text-slate-800 break-words whitespace-pre-wrap resize-y custom-scrollbar"
            />

            <div>
              <input
                data-testid="markdown-ticket-extra-file-input"
                ref={fileInputRef}
                type="file"
                accept="image/*"
                multiple
                className="hidden"
                onChange={(e) => {
                  if (e.target.files) handleAddFiles(e.target.files);
                  e.target.value = '';
                }}
              />

              {previews.length > 0 && (
                <div className="grid grid-cols-3 gap-2 mb-2">
                  {previews.map((item, idx) => (
                    <div key={item.id} className="relative group rounded-lg overflow-hidden border border-amber-300 bg-amber-50/50 aspect-video flex items-center justify-center">
                      <img src={item.url} alt={item.name} className="w-full h-full object-cover" />
                      <button
                        type="button"
                        data-testid={`markdown-ticket-add-remove-btn-${idx}`}
                        onClick={() => handleRemoveFile(idx)}
                        className="absolute top-1 right-1 w-4 h-4 bg-red-600/90 text-white rounded-full flex items-center justify-center opacity-80 hover:opacity-100 transition-opacity"
                        title="Xóa ảnh này"
                      >
                        <X className="w-2.5 h-2.5" />
                      </button>
                      <span className="absolute bottom-0 inset-x-0 bg-slate-900/70 text-white text-[8px] font-mono px-1 py-0.5 truncate text-center">
                        {item.size}
                      </span>
                    </div>
                  ))}
                </div>
              )}

              <button
                type="button"
                data-testid="markdown-ticket-add-attach-btn"
                onClick={() => fileInputRef.current?.click()}
                className="w-full py-1.5 px-2 bg-amber-50 hover:bg-amber-100 text-amber-900 border border-dashed border-amber-300 rounded-lg text-[11px] font-semibold flex items-center justify-center gap-1.5 transition-colors cursor-pointer"
              >
                <Paperclip className="w-3.5 h-3.5 text-amber-700" />
                <span>{previews.length > 0 ? `Đã chọn ${previews.length} ảnh (Bấm để thêm ảnh)` : 'Chọn ảnh chụp màn hình / biên lai (hoặc dán Ctrl+V)'}</span>
              </button>
            </div>

            <button
              type="button"
              data-testid="markdown-ticket-update-btn"
              onClick={handleSend}
              disabled={isSubmitting || (files.length === 0 && !note.trim())}
              className="w-full py-1.5 px-3 bg-amber-600 hover:bg-amber-700 active:scale-[0.99] text-white font-bold text-xs rounded-lg shadow-sm transition-all flex items-center justify-center gap-1.5 cursor-pointer disabled:opacity-40"
            >
              {isSubmitting ? <span>Đang cập nhật...</span> : <span>Cập nhật bổ sung vào Phiếu</span>}
            </button>
          </div>
        )}
      </div>

      <div className="pt-1.5 border-t border-amber-200/50 flex items-center justify-between text-[10px] text-slate-500">
        <span className="flex items-center gap-1">
          <PhoneCall className="w-2.5 h-2.5 text-slate-400" />
          Zalo Hotline: <strong className="text-slate-700 font-mono">0364591363</strong>
        </span>
        <span className="flex items-center gap-1">
          <Mail className="w-2.5 h-2.5 text-slate-400" />
          <span className="font-mono">quizgen.ai.team@gmail.com</span>
        </span>
      </div>
    </div>
  );
};

// ── Interactive Exam Blueprint Card Component ───────────────────────────────
const ExamBlueprintCard: React.FC<{
  data: ExamBlueprintActionData;
  onNavigate?: (screen: ScreenId) => void;
  onAutoGenerateExam?: (blueprint: ExamBlueprintActionData) => void;
}> = ({ data, onNavigate, onAutoGenerateExam }) => {
  const [isProcessing, setIsProcessing] = useState(false);
  const [isDone, setIsDone] = useState(false);
  const [isApplied, setIsApplied] = useState(false);

  const ratio = data.bloomRatio || { know: 30, understand: 40, apply: 20, analyze: 10 };

  const handleStartExamFlow = async () => {
    setIsProcessing(true);
    try {
      if (onAutoGenerateExam) {
        await onAutoGenerateExam(data);
      }
    } finally {
      setIsProcessing(false);
      setIsDone(true);
    }
  };

  const handleSelfCustomize = () => {
    setIsApplied(true);
    try {
      localStorage.setItem(
        'quizgen_pending_exam_blueprint',
        JSON.stringify({
          ...data,
          createdAt: Date.now(),
        })
      );
      // Phát sự kiện để màn hình Bước 2 lập tức cập nhật cấu hình ma trận theo thời gian thực
      window.dispatchEvent(new CustomEvent('quizgen_apply_blueprint', { detail: data }));
    } catch {}
    if (onNavigate) {
      onNavigate('generate');
    }
  };

  return (
    <div className="my-3 p-3.5 bg-gradient-to-br from-teal-50/80 via-emerald-50/40 to-cyan-50/70 border border-teal-200 rounded-2xl shadow-sm text-slate-800 space-y-2.5">
      <div className="flex items-center justify-between pb-2 border-b border-teal-200/60">
        <div className="flex items-center gap-2">
          <div className="w-6 h-6 rounded-lg bg-[#008689] text-white flex items-center justify-center shrink-0 shadow-sm">
            <Sparkles className="w-3.5 h-3.5" />
          </div>
          <div>
            <h4 className="text-xs font-bold text-slate-900 tracking-tight">Kế Hoạch Sinh Đề Thi 4 Bước</h4>
            <span className="text-[10px] text-teal-700 font-medium">Quanta đề xuất ma trận tối ưu</span>
          </div>
        </div>
        <span className="px-2 py-0.5 bg-teal-100 text-teal-800 rounded-full text-[9px] font-bold">
          {data.questionCount || 20} câu
        </span>
      </div>

      <div className="space-y-2 text-xs">
        <div className="bg-white/80 p-2.5 rounded-xl border border-teal-200/50 space-y-1.5">
          <div className="flex items-center gap-1.5 text-slate-700">
            <BookOpen className="w-3 h-3 text-[#008689] shrink-0" />
            <span className="font-semibold truncate">
              {data.documentName || 'Giáo trình hiện tại'}
            </span>
          </div>
          {data.chapter && (
            <p className="text-[11px] text-slate-500 pl-4.5">
              Phạm vi: <strong className="text-slate-700">{data.chapter}</strong>
            </p>
          )}

          {/* Bloom Bars */}
          <div className="pt-1.5 space-y-1">
            <div className="flex justify-between text-[10px] font-semibold text-slate-600">
              <span>Phân bổ Bloom đề xuất:</span>
              <span>{data.questionCount} câu hỏi</span>
            </div>
            <div className="h-2 rounded-full bg-slate-200 flex overflow-hidden">
              <div style={{ width: `${ratio.know || 25}%` }} className="bg-sky-400" title={`Nhận biết: ${ratio.know || 25}%`} />
              <div style={{ width: `${ratio.understand || 25}%` }} className="bg-emerald-400" title={`Thông hiểu: ${ratio.understand || 25}%`} />
              <div style={{ width: `${ratio.apply || 25}%` }} className="bg-amber-400" title={`Vận dụng: ${ratio.apply || 25}%`} />
              <div style={{ width: `${ratio.analyze || 25}%` }} className="bg-rose-400" title={`Vận dụng cao: ${ratio.analyze || 25}%`} />
            </div>
            <div className="flex justify-between text-[9px] text-slate-500 pt-0.5">
              <span className="flex items-center gap-1"><span className="w-1.5 h-1.5 rounded-full bg-sky-400" />NB: {ratio.know || 25}%</span>
              <span className="flex items-center gap-1"><span className="w-1.5 h-1.5 rounded-full bg-emerald-400" />TH: {ratio.understand || 25}%</span>
              <span className="flex items-center gap-1"><span className="w-1.5 h-1.5 rounded-full bg-amber-400" />VD: {ratio.apply || 25}%</span>
              <span className="flex items-center gap-1"><span className="w-1.5 h-1.5 rounded-full bg-rose-400" />VDC: {ratio.analyze || 25}%</span>
            </div>
          </div>
        </div>

        {!isDone ? (
          <div className="flex items-center gap-2 pt-1">
            <button
              type="button"
              data-testid="markdown-blueprint-start-btn"
              onClick={handleStartExamFlow}
              disabled={isProcessing}
              className="flex-1 py-1.5 px-3 bg-[#008689] hover:bg-[#007073] active:scale-[0.99] text-white font-bold text-xs rounded-xl shadow-sm transition-all flex items-center justify-center gap-1.5 cursor-pointer disabled:opacity-50"
            >
              {isProcessing ? (
                <span>Quanta đang cấu hình & chuẩn bị...</span>
              ) : (
                <>
                  <Sparkles className="w-3.5 h-3.5" />
                  <span>Xác Nhận & Bắt Đầu Sinh Đề Ngay</span>
                </>
              )}
            </button>
            <button
              type="button"
              data-testid="markdown-blueprint-customize-btn"
              onClick={handleSelfCustomize}
              className={`px-2.5 py-1.5 border rounded-xl text-xs font-semibold flex items-center gap-1 shadow-2xs transition-all cursor-pointer ${
                isApplied
                  ? 'bg-emerald-50 border-emerald-300 text-emerald-800 font-bold'
                  : 'bg-white hover:bg-slate-50 border-slate-200 text-slate-700'
              }`}
            >
              {isApplied ? (
                <>
                  <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600" />
                  <span>Đã nạp vào Bước 2</span>
                </>
              ) : (
                <>
                  <Sliders className="w-3 h-3 text-slate-500" />
                  <span>Tự chỉnh</span>
                </>
              )}
            </button>
          </div>
        ) : (
          <div className="p-2.5 bg-emerald-50 border border-emerald-200 rounded-xl text-emerald-800 flex items-center justify-between text-xs">
            <div className="flex items-center gap-2">
              <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" />
              <span className="font-bold text-[11px]">Đã chuyển tiếp tới Không gian Thẩm định!</span>
            </div>
            <button
              type="button"
              data-testid="markdown-blueprint-view-review-btn"
              onClick={() => onNavigate?.('review')}
              className="text-[11px] font-bold text-teal-800 underline flex items-center gap-0.5"
            >
              Xem ngay <ArrowRight className="w-3 h-3" />
            </button>
          </div>
        )}
      </div>
    </div>
  );
};

// ── Interactive Question Patch Card Component ─────────────────────────────
const QuestionPatchCard: React.FC<{
  data: PatchQuestionActionData;
  onPatchQuestion?: (data: PatchQuestionActionData) => Promise<boolean> | void;
}> = ({ data, onPatchQuestion }) => {
  const [isApplying, setIsApplying] = useState(false);
  const [isApplied, setIsApplied] = useState(Boolean(data?.autoExecute));

  const handleApply = async () => {
    setIsApplying(true);
    try {
      if (onPatchQuestion) {
        await onPatchQuestion(data);
      }
      setIsApplied(true);
    } catch (err) {
      console.error('Lỗi khi áp dụng bản vá câu hỏi:', err);
    } finally {
      setIsApplying(false);
    }
  };

  const patch = data.patch || {};

  return (
    <div className="my-3 p-3.5 bg-gradient-to-br from-emerald-50 via-teal-50/40 to-cyan-50/60 border border-emerald-300/80 rounded-2xl shadow-sm text-slate-800 space-y-2.5">
      <div className="flex items-center justify-between pb-2 border-b border-emerald-200/60">
        <div className="flex items-center gap-2">
          <div className="w-6 h-6 rounded-lg bg-emerald-600 text-white flex items-center justify-center shrink-0 shadow-sm">
            <Wand2 className="w-3.5 h-3.5" />
          </div>
          <div>
            <h4 className="text-xs font-bold text-slate-900 tracking-tight">Đề Xuất Tinh Chỉnh Câu Hỏi</h4>
            <span className="text-[10px] text-emerald-800 font-medium">Quanta Butler điều phối sửa trực tiếp</span>
          </div>
        </div>
        <span className="px-2 py-0.5 bg-emerald-100 text-emerald-800 rounded-full text-[9px] font-mono font-bold">
          {data.questionId || 'Active Question'}
        </span>
      </div>

      <div className="space-y-2 text-xs">
        {data.diffSummary && (
          <div className="bg-white/90 p-2.5 rounded-xl border border-emerald-200 text-emerald-950 text-[11px] font-medium leading-relaxed flex items-start gap-1.5">
            <Sparkles className="w-3.5 h-3.5 text-emerald-600 shrink-0 mt-0.5" />
            <span>{data.diffSummary}</span>
          </div>
        )}

        <div className="bg-white/80 p-2.5 rounded-xl border border-slate-200/80 space-y-2 text-[11px]">
          {patch.question && (
            <div>
              <span className="text-[10px] font-bold text-slate-500 uppercase tracking-wider block mb-0.5">Nội dung câu hỏi mới:</span>
              <p className="text-slate-800 font-semibold">{patch.question}</p>
            </div>
          )}

          {patch.correctAnswerId && (
            <div className="flex items-center gap-2">
              <span className="text-[10px] font-bold text-slate-500 uppercase tracking-wider">Đáp án đúng mới:</span>
              <span className="px-2 py-0.5 bg-emerald-500 text-white font-bold rounded-md text-[10px]">
                Phương án {patch.correctAnswerId}
              </span>
            </div>
          )}

          {patch.bloomLevel && (
            <div className="flex items-center gap-2">
              <span className="text-[10px] font-bold text-slate-500 uppercase tracking-wider">Cấp độ Bloom:</span>
              <span className="px-2 py-0.5 bg-sky-100 text-sky-800 font-semibold rounded-md text-[10px]">
                {patch.bloomLevel}
              </span>
            </div>
          )}

          {patch.explanation && (
            <div>
              <span className="text-[10px] font-bold text-slate-500 uppercase tracking-wider block mb-0.5">Lời giải thích mới:</span>
              <p className="text-slate-600 italic bg-slate-50 p-2 rounded-lg border border-slate-200/60 leading-relaxed text-[10px]">
                {patch.explanation}
              </p>
            </div>
          )}
        </div>

        {!isApplied ? (
          <button
            type="button"
            data-testid="markdown-patch-apply-btn"
            onClick={handleApply}
            disabled={isApplying}
            className="w-full py-2 px-3 bg-emerald-600 hover:bg-emerald-700 active:scale-[0.99] text-white font-bold text-xs rounded-xl shadow-sm transition-all flex items-center justify-center gap-1.5 cursor-pointer disabled:opacity-50"
          >
            {isApplying ? (
              <span>Đang cập nhật câu hỏi...</span>
            ) : (
              <>
                <CheckCheck className="w-3.5 h-3.5" />
                <span>Xác Nhận Áp Dụng Thay Đổi (1-Chạm)</span>
              </>
            )}
          </button>
        ) : (
          <div className="p-2.5 bg-emerald-100/80 border border-emerald-300 rounded-xl text-emerald-900 flex items-center justify-between text-xs font-semibold">
            <div className="flex items-center gap-1.5">
              <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" />
              <span>Đã cập nhật câu hỏi thành công trên Bước 3!</span>
            </div>
            <span className="text-[10px] text-emerald-700 bg-white px-2 py-0.5 rounded-full border border-emerald-200">
              Đã đồng bộ
            </span>
          </div>
        )}
      </div>
    </div>
  );
};

// ── Smart Exam Import Action Card Component (Nạp câu hỏi thật vào Bước 4 / Bước 3) ──
const ExamImportCard: React.FC<{
  data: ImportExamActionData;
  onImportExam?: (data: ImportExamActionData, targetScreen?: ScreenId) => Promise<boolean> | void;
  onNavigate?: (screen: ScreenId) => void;
}> = ({ data, onImportExam, onNavigate }) => {
  const [isImporting, setIsImporting] = useState<string | null>(null);
  const [isImported, setIsImported] = useState(false);
  const [isExpanded, setIsExpanded] = useState(false);

  const questions = data.questions || [];
  const title = data.title || 'Bộ Đề Khảo Thí Quanta AI Khởi Tạo';

  const handleImport = async (targetScreen: ScreenId) => {
    setIsImporting(targetScreen);
    try {
      if (onImportExam) {
        await onImportExam(data, targetScreen);
      } else if (onNavigate) {
        onNavigate(targetScreen);
      }
      setIsImported(true);
    } catch (e) {
      console.error('Lỗi khi nạp đề thi từ Quanta:', e);
    } finally {
      setIsImporting(null);
    }
  };

  return (
    <div className="my-3 p-3.5 bg-gradient-to-br from-indigo-50 via-purple-50/50 to-pink-50/40 border border-indigo-200/90 rounded-2xl shadow-sm text-slate-800 space-y-3">
      {/* Header */}
      <div className="flex items-center justify-between pb-2 border-b border-indigo-200/60">
        <div className="flex items-center gap-2">
          <div className="w-7 h-7 rounded-lg bg-indigo-600 text-white flex items-center justify-center shrink-0 shadow-sm">
            <BookOpen className="w-4 h-4" />
          </div>
          <div>
            <h4 className="text-xs font-bold text-slate-900 tracking-tight">{title}</h4>
            <span className="text-[10px] text-indigo-700 font-medium">
              Quanta đã biên soạn {questions.length} câu hỏi chuẩn cấu trúc
            </span>
          </div>
        </div>
        <span className="px-2 py-0.5 bg-indigo-100 text-indigo-800 rounded-full text-[10px] font-bold">
          {questions.length} câu
        </span>
      </div>

      {/* Preview questions */}
      <div className="space-y-2">
        <div className="flex items-center justify-between text-[11px] text-slate-600 font-medium">
          <span>Xem trước danh sách câu hỏi:</span>
          <button
            type="button"
            data-testid="markdown-import-toggle-expand-btn"
            onClick={() => setIsExpanded(!isExpanded)}
            className="text-indigo-600 hover:text-indigo-800 font-semibold text-[10px] flex items-center gap-1 cursor-pointer"
          >
            {isExpanded ? (
              <>
                <ChevronUp className="w-3 h-3" /> Thu gọn
              </>
            ) : (
              <>
                <ChevronDown className="w-3 h-3" /> Xem chi tiết ({questions.length} câu)
              </>
            )}
          </button>
        </div>

        <div className="space-y-1.5 max-h-56 overflow-y-auto pr-1">
          {(isExpanded ? questions : questions.slice(0, 2)).map((q, idx) => (
            <div key={idx} className="bg-white/90 p-2.5 rounded-xl border border-indigo-100/80 text-[11px] space-y-1">
              <div className="flex items-center justify-between gap-1">
                <span className="font-bold text-indigo-950">Câu {idx + 1}:</span>
                <span className="px-1.5 py-0.2 bg-slate-100 text-slate-700 rounded text-[9px] font-semibold">
                  {q.bloomLevel || 'Thông hiểu'}
                </span>
              </div>
              <p className="text-slate-800 font-medium">{q.question}</p>
              {q.correctAnswerId && (
                <div className="text-[10px] text-emerald-700 font-semibold flex items-center gap-1 mt-0.5">
                  <Check className="w-3 h-3" />
                  <span>Đáp án đúng: Phương án {q.correctAnswerId}</span>
                </div>
              )}
            </div>
          ))}
          {!isExpanded && questions.length > 2 && (
            <div className="text-center py-1 text-[10px] text-slate-500 italic">
              ...và còn {questions.length - 2} câu hỏi nữa trong bộ đề.
            </div>
          )}
        </div>
      </div>

      {/* Actions */}
      {!isImported ? (
        <div className="space-y-2 pt-1">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
            <button
              type="button"
              data-testid="markdown-import-bank-btn"
              onClick={() => handleImport('bank')}
              disabled={Boolean(isImporting)}
              className="w-full py-2 px-3 bg-gradient-to-r from-indigo-600 to-purple-600 hover:from-indigo-700 hover:to-purple-700 active:scale-[0.99] text-white font-bold text-xs rounded-xl shadow-sm transition-all flex items-center justify-center gap-1.5 cursor-pointer disabled:opacity-50"
            >
              <Printer className="w-3.5 h-3.5" />
              <span>{isImporting === 'bank' ? 'Đang nạp...' : '🚀 Nạp Vào Bước 4 (In Đề)'}</span>
            </button>
            <button
              type="button"
              data-testid="markdown-import-review-btn"
              onClick={() => handleImport('review')}
              disabled={Boolean(isImporting)}
              className="w-full py-2 px-3 bg-white hover:bg-slate-50 active:scale-[0.99] border border-indigo-200 text-indigo-700 font-semibold text-xs rounded-xl shadow-sm transition-all flex items-center justify-center gap-1.5 cursor-pointer disabled:opacity-50"
            >
              <FileQuestion className="w-3.5 h-3.5" />
              <span>{isImporting === 'review' ? 'Đang nạp...' : '📝 Nạp Vào Bước 3 (Duyệt)'}</span>
            </button>
          </div>
          <div className="grid grid-cols-2 gap-2">
            <button
              type="button"
              data-testid="markdown-import-docx-btn"
              onClick={() => void downloadQuestionsAsDocx(title, questions)}
              className="w-full py-1.5 px-2.5 bg-emerald-50 hover:bg-emerald-100 border border-emerald-200 text-emerald-800 font-semibold text-[11px] rounded-xl transition-all flex items-center justify-center gap-1.5 cursor-pointer"
            >
              <Download className="w-3.5 h-3.5" />
              <span>📄 Xuất Word (.docx)</span>
            </button>
            <button
              type="button"
              data-testid="markdown-import-print-btn"
              onClick={() => quickPrintQuestions(title, questions)}
              className="w-full py-1.5 px-2.5 bg-slate-50 hover:bg-slate-100 border border-slate-200 text-slate-700 font-semibold text-[11px] rounded-xl transition-all flex items-center justify-center gap-1.5 cursor-pointer"
            >
              <Printer className="w-3.5 h-3.5" />
              <span>🖨️ In nhanh</span>
            </button>
          </div>
        </div>
      ) : (
        <div className="py-2.5 px-3 bg-emerald-500 text-white font-semibold text-xs rounded-xl flex items-center justify-center gap-1.5 shadow-sm">
          <CheckCircle2 className="w-4 h-4" />
          <span>✅ Đã nạp thành công bộ đề vào hệ thống! Đang chuyển hướng...</span>
        </div>
      )}
    </div>
  );
};

// ── Direct Word (.docx) Export Action Card Component ────────────────────────
const DocxExportCard: React.FC<{ data: ExportDocxActionData }> = ({ data }) => {
  const [isDownloading, setIsDownloading] = useState(false);
  const title = data.title || 'Đề Thi Quanta Copilot';
  const questions = data.questions || [];
  const count = data.questionCount || questions.length;
  const isPdf = data.format === 'pdf' || data.fileName?.toLowerCase().endsWith('.pdf');
  const isBundle = data.format === 'zip' || data.format === 'bundle' || data.fileName?.toLowerCase().endsWith('.zip');

  const handleDownload = async () => {
    setIsDownloading(true);
    try {
      await downloadQuestionsAsDocx(title, questions, data.downloadUrl, data.fileName);
    } finally {
      setIsDownloading(false);
    }
  };

  const fileLabel = isPdf ? 'Tệp PDF (.pdf)' : isBundle ? 'Gói đề thi (.zip)' : 'File Word (.docx)';
  const subtitleLabel = isPdf
    ? `Tệp PDF (.pdf) chuẩn A4 kèm Đáp án & Phiếu OMR (${count} câu)`
    : isBundle
    ? `Gói khảo thí (.zip) đầy đủ đề thi, đáp án & phiếu OMR (${count} câu)`
    : `File Word (.docx) chuẩn A4 kèm Đáp án & Giải thích (${count} câu)`;

  return (
    <div className="my-3 p-3.5 bg-gradient-to-br from-emerald-50 to-teal-50/70 border border-emerald-200 rounded-2xl shadow-sm text-slate-800 space-y-2.5">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <div className="w-7 h-7 rounded-lg bg-emerald-600 text-white flex items-center justify-center shrink-0">
            <Download className="w-4 h-4" />
          </div>
          <div>
            <h4 className="text-xs font-bold text-slate-900">{title}</h4>
            <p className="text-[10px] text-emerald-700 font-medium">
              {subtitleLabel}
            </p>
          </div>
        </div>
      </div>
      <div className="grid grid-cols-2 gap-2">
        <button
          type="button"
          data-testid="markdown-export-download-btn"
          onClick={() => void handleDownload()}
          disabled={isDownloading}
          className="py-2 px-3 bg-emerald-600 hover:bg-emerald-700 text-white font-bold text-xs rounded-xl flex items-center justify-center gap-1.5 cursor-pointer disabled:opacity-50"
        >
          <Download className="w-3.5 h-3.5" />
          <span>{isDownloading ? 'Đang tải...' : `Tải ${fileLabel}`}</span>
        </button>
        <button
          type="button"
          data-testid="markdown-export-print-btn"
          onClick={() => quickPrintQuestions(title, questions)}
          className="py-2 px-3 bg-white hover:bg-slate-50 border border-emerald-200 text-emerald-800 font-semibold text-xs rounded-xl flex items-center justify-center gap-1.5 cursor-pointer"
        >
          <Printer className="w-3.5 h-3.5" />
          <span>In nhanh</span>
        </button>
      </div>
    </div>
  );
};

// ── Smart Navigation Action Card Component ──────────────────────────────────
const QuickNavCard: React.FC<{
  data: NavigateActionData;
  onNavigate?: (screen: ScreenId) => void;
}> = ({ data, onNavigate }) => {
  const SCREEN_TITLES: Record<string, string> = {
    upload: 'Bước 1: Kho Giáo Trình & Tài Liệu',
    generate: 'Bước 2: Cấu Hình & Sinh Đề AI',
    review: 'Bước 3: Không Gian Đối Soát & Biên Tập',
    bank: 'Bước 4: Ngân Hàng Đề & Xuất Word/PDF',
    qgroup: 'Hội Nhóm Chuyên Môn Q-Group',
    forum: 'Diễn Đàn Khảo Thí',
    support: 'Trung Tâm Hỗ Trợ & FAQ',
    dashboard: 'Bảng Điều Khiển Học Thuật',
  };

  const label = data.label || SCREEN_TITLES[data.targetScreen] || `Chuyển tới ${data.targetScreen}`;

  return (
    <div className="my-2">
      <button
        type="button"
        data-testid="markdown-quicknav-btn"
        onClick={() => onNavigate?.(data.targetScreen)}
        className="w-full group p-2.5 bg-gradient-to-r from-teal-50 to-cyan-50 hover:from-teal-100 hover:to-cyan-100 border border-teal-200 rounded-xl flex items-center justify-between text-xs transition-all shadow-2xs cursor-pointer"
      >
        <div className="flex items-center gap-2">
          <div className="w-5 h-5 rounded-md bg-[#008689] text-white flex items-center justify-center shrink-0">
            <Compass className="w-3 h-3" />
          </div>
          <span className="font-semibold text-slate-800 group-hover:text-teal-900 transition-colors">
            {label}
          </span>
        </div>
        <ArrowRight className="w-3.5 h-3.5 text-teal-700 group-hover:translate-x-1 transition-transform" />
      </button>
    </div>
  );
};

// ── Code Block with Copy Button ─────────────────────────────────────────────
const CodeBlock: React.FC<{ code: string; language?: string }> = ({ code, language }) => {
  const [copied, setCopied] = useState(false);

  const handleCopy = () => {
    void navigator.clipboard?.writeText(code);
    setCopied(true);
    setTimeout(() => setCopied(false), 1800);
  };

  return (
    <div className="my-2.5 rounded-xl overflow-hidden border border-slate-700 bg-slate-900 shadow-sm text-slate-200">
      <div className="px-3 py-1.5 bg-slate-800 flex items-center justify-between text-[10px] text-slate-400 font-mono border-b border-slate-700">
        <span>{language || 'code'}</span>
        <button
          type="button"
          data-testid="markdown-codeblock-copy-btn"
          onClick={handleCopy}
          className="flex items-center gap-1 px-1.5 py-0.5 rounded hover:bg-slate-700 text-slate-300 transition-colors cursor-pointer"
        >
          {copied ? <Check className="w-3 h-3 text-emerald-400" /> : <Copy className="w-3 h-3" />}
          <span>{copied ? 'Đã sao chép' : 'Sao chép'}</span>
        </button>
      </div>
      <pre className="p-3 text-[11px] font-mono overflow-x-auto leading-relaxed text-slate-200">
        <code>{code}</code>
      </pre>
    </div>
  );
};

const DisambiguationChoicesCard: React.FC<{
  data: DisambiguationChoicesActionData;
  onSelectDisambiguation?: (sessionId: string, choiceId: string, label: string) => void;
}> = ({ data, onSelectDisambiguation }) => {
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const choices = Array.isArray(data?.choices) ? data.choices : [];
  const sessionId = String(data?.sessionId || data?.session_id || '').trim();
  if (choices.length === 0) return null;

  return (
    <div className="my-2.5 p-3 rounded-xl bg-teal-50/70 border border-teal-200/80 space-y-2">
      <div className="text-[11px] font-bold text-teal-900">
        {data?.prompt || 'Vui lòng chọn mục chính xác để Quanta tiếp tục:'}
      </div>
      <div className="flex flex-col gap-1.5">
        {choices.map((choice, idx) => {
          const isChosen = selectedId === choice.id;
          return (
            <button
              key={choice.id || idx}
              type="button"
              data-testid={`markdown-disambiguation-choice-btn-${idx}`}
              disabled={Boolean(selectedId)}
              onClick={() => {
                setSelectedId(choice.id);
                onSelectDisambiguation?.(sessionId, choice.id, choice.label);
              }}
              className={`w-full text-left px-3 py-2 rounded-lg border text-xs transition-all cursor-pointer disabled:cursor-default ${
                isChosen
                  ? 'bg-teal-600 text-white border-teal-600 font-semibold'
                  : 'bg-white hover:bg-teal-50 text-slate-800 border-slate-200 hover:border-teal-400 disabled:opacity-60'
              }`}
            >
              <div className="font-semibold">{choice.label}</div>
              {choice.subtitle && (
                <div className={`text-[10px] mt-0.5 ${isChosen ? 'text-teal-100' : 'text-slate-500'}`}>
                  {choice.subtitle}
                </div>
              )}
            </button>
          );
        })}
      </div>
    </div>
  );
};

// ── Main Quanta Markdown Renderer ───────────────────────────────────────────
export const QuantaMarkdownRenderer: React.FC<QuantaMarkdownRendererProps> = ({
  content,
  actions: structuredActions,
  onNavigate,
  onSubmitTicket,
  onAutoGenerateExam,
  onPatchQuestion,
  onImportExam,
  onSelectDisambiguation,
}) => {
  const renderActionCard = (actionType: string, parsedData: any, key: string) => {
    if (actionType === 'support_ticket') {
      return (
        <SupportTicketCard
          key={key}
          data={parsedData}
          onSubmitTicket={onSubmitTicket}
        />
      );
    }
    if (actionType === 'exam_blueprint') {
      return (
        <ExamBlueprintCard
          key={key}
          data={parsedData}
          onNavigate={onNavigate}
          onAutoGenerateExam={onAutoGenerateExam}
        />
      );
    }
    if (actionType === 'navigate') {
      return (
        <QuickNavCard
          key={key}
          data={parsedData}
          onNavigate={onNavigate}
        />
      );
    }
    if (actionType === 'patch_question') {
      return (
        <QuestionPatchCard
          key={key}
          data={parsedData}
          onPatchQuestion={onPatchQuestion}
        />
      );
    }
    if (actionType === 'import_exam') {
      return (
        <ExamImportCard
          key={key}
          data={parsedData}
          onImportExam={onImportExam}
          onNavigate={onNavigate}
        />
      );
    }
    if (actionType === 'export_docx') {
      return <DocxExportCard key={key} data={parsedData} />;
    }
    if (actionType === 'DISPLAY_METRIC_CARD' || actionType === 'metric_card') {
      return <QuantaMetricCard key={key} data={parsedData} />;
    }
    if (actionType === 'workflow_live' || actionType === 'WORKFLOW_STEP') {
      return <QuantaWorkflowStepCard key={key} data={parsedData} />;
    }
    if (actionType === 'disambiguation_choices') {
      return (
        <DisambiguationChoicesCard
          key={key}
          data={parsedData}
          onSelectDisambiguation={onSelectDisambiguation}
        />
      );
    }
    return null;
  };

  // Tách Action Blocks từ structuredActions (chuẩn JSON có cấu trúc từ API)
  const { actionElements, markdownText } = useMemo(() => {
    const actions: React.ReactNode[] = [];
    if (Array.isArray(structuredActions) && structuredActions.length > 0) {
      structuredActions.forEach((act, idx) => {
        const el = renderActionCard(act.type, act.data || {}, `structured-action-${idx}`);
        if (el) actions.push(el);
      });
      const hasWorkflowCard = structuredActions.some(
        (a) => a.type === 'workflow_live' || a.type === 'WORKFLOW_STEP'
      );
      const vhActs = structuredActions.filter((a) => a.type === 'virtual_hands');
      if (vhActs.length > 0 && !hasWorkflowCard) {
        const summaryLabels = vhActs
          .slice(0, 3)
          .map((a) => {
            const d = a?.data || {};
            const p = d.payload || {};
            const friendlyActionNames: Record<string, string> = {
              open_profile: 'Hồ sơ cá nhân',
              open_pricing: 'Bảng giá gói',
              open_billing: 'Lịch sử thanh toán',
              toggle_particles: 'Hiệu ứng hạt nền',
            };
            return String(
              p.targetName ||
                d.targetName ||
                friendlyActionNames[d.actionType] ||
                d.targetScreen ||
                d.actionType ||
                'thao tác'
            ).trim();
          })
          .filter(Boolean);
        actions.push(
          <div
            key="structured-vh-pill"
            className="my-2 inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-teal-50/90 border border-teal-200/80 text-teal-800 text-[11px] font-medium"
          >
            <Sparkles className="w-3 h-3 text-teal-600 shrink-0" />
            <span>
              Bàn tay ảo đã lên lịch {vhActs.length} bước thao tác
              {summaryLabels.length > 0
                ? ` (${summaryLabels.join(' → ')}${vhActs.length > 3 ? '…' : ''})`
                : ''}
            </span>
          </div>
        );

        const externalLinks = vhActs
          .map((a) => {
            const d = a?.data || {};
            const p = d.payload || {};
            const rawUrl = String(p.href || d.href || '').trim();
            if (!rawUrl) return null;
            try {
              const parsed = new URL(rawUrl);
              if (parsed.protocol !== 'https:' && parsed.protocol !== 'http:') return null;
              return {
                href: parsed.toString(),
                label: String(d.intentSummary || p.targetName || d.targetName || parsed.hostname).trim(),
              };
            } catch {
              return null;
            }
          })
          .filter((item): item is { href: string; label: string } => Boolean(item));

        if (externalLinks.length > 0) {
          actions.push(
            <div key="structured-vh-links" className="my-1.5 flex flex-wrap gap-1.5">
              {externalLinks.map((lnk, lIdx) => (
                <a
                  key={`vh-ext-${lIdx}-${lnk.href}`}
                  data-testid="markdown-vh-external-link"
                  href={lnk.href}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-white hover:bg-teal-50 border border-teal-200 text-teal-700 text-[11px] font-semibold shadow-sm transition-colors"
                >
                  <ExternalLink className="w-3 h-3 shrink-0" />
                  <span>Mở trực tiếp: {lnk.label}</span>
                </a>
              ))}
            </div>
          );
        }
      }
    }

    if (!content) return { actionElements: actions, markdownText: '' };

    // Chuẩn hóa \[...\] -> $$...$$ và \(...\) -> $...$
    const normalizedContent = content
      .replace(/\\\[([\s\S]*?)\\\]/g, (_, m) => `$$${m}$$`)
      .replace(/\\\(([\s\S]*?)\\\)/g, (_, m) => `$${m}$`);

    return { actionElements: actions, markdownText: normalizedContent.trim() };
  }, [content, structuredActions, onNavigate, onSubmitTicket, onAutoGenerateExam, onPatchQuestion, onImportExam, onSelectDisambiguation]);

  // Render các khối dòng của Markdown
  const renderedBlocks = useMemo(() => {
    if (!markdownText) return [];

    const lines = markdownText.split('\n');
    const blocks: React.ReactNode[] = [];
    let currentList: { type: 'ul' | 'ol'; items: string[] } | null = null;
    let currentCodeBlock: { lang: string; lines: string[] } | null = null;
    let currentBlockquote: string[] = [];
    let currentTable: string[][] = [];

    const flushTable = (key: string) => {
      if (currentTable.length === 0) return;
      const rows = currentTable.filter(
        (r) => !r.every((cell) => /^:?-+:?$/.test(cell.trim()))
      );
      if (rows.length > 0) {
        const header = rows[0];
        const bodyRows = rows.slice(1);
        blocks.push(
          <div key={key} className="my-2.5 overflow-x-auto rounded-xl border border-slate-200 shadow-2xs">
            <table className="w-full text-left border-collapse text-[11px]">
              <thead>
                <tr className="bg-teal-50/80 border-b border-slate-200">
                  {header.map((cell, cIdx) => (
                    <th key={`th-${cIdx}`} className="px-2.5 py-1.5 font-bold text-slate-800 whitespace-nowrap">
                      {renderInlineContent(cell.trim())}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 bg-white">
                {bodyRows.map((row, rIdx) => (
                  <tr key={`tr-${rIdx}`} className="hover:bg-slate-50/70">
                    {header.map((_, cIdx) => (
                      <td key={`td-${rIdx}-${cIdx}`} className="px-2.5 py-1.5 text-slate-700 leading-snug">
                        {renderInlineContent((row[cIdx] || '').trim())}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        );
      }
      currentTable = [];
    };

    const flushList = (key: string) => {
      if (!currentList) return;
      if (currentList.type === 'ul') {
        blocks.push(
          <ul key={key} className="space-y-1 my-2 pl-4 list-disc list-outside text-slate-700">
            {currentList.items.map((item, idx) => (
              <li key={`ul-item-${idx}`} className="leading-relaxed">
                {renderInlineContent(item)}
              </li>
            ))}
          </ul>
        );
      } else {
        blocks.push(
          <ol key={key} className="space-y-1 my-2 pl-4 list-decimal list-outside text-slate-700 font-medium">
            {currentList.items.map((item, idx) => (
              <li key={`ol-item-${idx}`} className="leading-relaxed">
                <span className="font-normal text-slate-700">{renderInlineContent(item)}</span>
              </li>
            ))}
          </ol>
        );
      }
      currentList = null;
    };

    const flushBlockquote = (key: string) => {
      if (currentBlockquote.length === 0) return;
      blocks.push(
        <blockquote
          key={key}
          className="my-2 pl-3 py-1 border-l-2 border-[#008689] bg-teal-50/40 text-slate-700 text-xs italic rounded-r-lg"
        >
          {currentBlockquote.map((q, idx) => (
            <p key={`quote-${idx}`} className="leading-relaxed">
              {renderInlineContent(q)}
            </p>
          ))}
        </blockquote>
      );
      currentBlockquote = [];
    };

    for (let i = 0; i < lines.length; i++) {
      const line = lines[i];
      const trimmed = line.trim();

      // Xử lý Code Block kết thúc / bắt đầu
      if (trimmed.startsWith('```')) {
        if (currentCodeBlock) {
          blocks.push(
            <CodeBlock
              key={`code-${i}`}
              code={currentCodeBlock.lines.join('\n')}
              language={currentCodeBlock.lang}
            />
          );
          currentCodeBlock = null;
        } else {
          flushList(`flush-list-${i}`);
          flushBlockquote(`flush-quote-${i}`);
          flushTable(`flush-table-${i}`);
          currentCodeBlock = {
            lang: trimmed.slice(3).trim(),
            lines: [],
          };
        }
        continue;
      }

      if (currentCodeBlock) {
        currentCodeBlock.lines.push(line);
        continue;
      }

      // Xử lý Block Math ($$...$$)
      if (trimmed.startsWith('$$') && trimmed.endsWith('$$') && trimmed.length > 2) {
        flushList(`flush-list-${i}`);
        flushBlockquote(`flush-quote-${i}`);
        flushTable(`flush-table-${i}`);
        const math = trimmed.slice(2, -2).trim();
        try {
          blocks.push(
            <div key={`blockmath-${i}`} className="my-2.5 overflow-x-auto text-center py-1 bg-slate-50 rounded-lg">
              <BlockMath math={math} />
            </div>
          );
        } catch {
          blocks.push(<div key={`blockmath-err-${i}`} className="font-mono text-red-500 my-1">{trimmed}</div>);
        }
        continue;
      }

      // Xử lý Blockquote (> ...)
      if (trimmed.startsWith('>')) {
        flushList(`flush-list-${i}`);
        flushTable(`flush-table-${i}`);
        currentBlockquote.push(trimmed.slice(1).trim());
        continue;
      } else {
        flushBlockquote(`flush-quote-${i}`);
      }

      // Xử lý Markdown Table (| col1 | col2 |)
      if (trimmed.startsWith('|') && trimmed.endsWith('|') && trimmed.length > 2) {
        flushList(`flush-list-${i}`);
        flushBlockquote(`flush-quote-${i}`);
        const cells = trimmed.slice(1, -1).split('|');
        currentTable.push(cells);
        continue;
      } else {
        flushTable(`flush-table-${i}`);
      }

      // Xử lý Lists (- ..., * ..., 1. ...)
      const unorderedMatch = line.match(/^(\s*)[-*]\s+(.+)/);
      const orderedMatch = line.match(/^(\s*)\d+\.\s+(.+)/);

      if (unorderedMatch) {
        if (!currentList || currentList.type !== 'ul') {
          flushList(`flush-list-${i}`);
          currentList = { type: 'ul', items: [unorderedMatch[2]] };
        } else {
          currentList.items.push(unorderedMatch[2]);
        }
        continue;
      } else if (orderedMatch) {
        if (!currentList || currentList.type !== 'ol') {
          flushList(`flush-list-${i}`);
          currentList = { type: 'ol', items: [orderedMatch[2]] };
        } else {
          currentList.items.push(orderedMatch[2]);
        }
        continue;
      } else {
        flushList(`flush-list-${i}`);
      }

      // Xử lý Dòng trống
      if (!trimmed) {
        continue;
      }

      // Xử lý Headings (#, ##, ###)
      if (trimmed.startsWith('### ')) {
        blocks.push(
          <h3 key={`h3-${i}`} className="text-xs font-bold text-slate-900 mt-2.5 mb-1 tracking-tight flex items-center gap-1.5">
            <span className="w-1.5 h-1.5 rounded-full bg-[#008689]" />
            {renderInlineContent(trimmed.slice(4))}
          </h3>
        );
        continue;
      }
      if (trimmed.startsWith('## ')) {
        blocks.push(
          <h2 key={`h2-${i}`} className="text-sm font-extrabold text-slate-900 mt-3 mb-1 tracking-tight border-b border-slate-200/60 pb-1">
            {renderInlineContent(trimmed.slice(3))}
          </h2>
        );
        continue;
      }
      if (trimmed.startsWith('# ')) {
        blocks.push(
          <h1 key={`h1-${i}`} className="text-base font-black text-slate-900 mt-3 mb-1 tracking-tight">
            {renderInlineContent(trimmed.slice(2))}
          </h1>
        );
        continue;
      }

      // Xử lý Đoạn văn thường
      blocks.push(
        <p key={`p-${i}`} className="leading-relaxed my-1.5 text-slate-700">
          {renderInlineContent(line)}
        </p>
      );
    }

    flushList('flush-list-end');
    flushBlockquote('flush-quote-end');
    flushTable('flush-table-end');
    if (currentCodeBlock) {
      blocks.push(
        <CodeBlock
          key="code-end"
          code={(currentCodeBlock as any).lines.join('\n')}
          language={(currentCodeBlock as any).lang}
        />
      );
    }

    return blocks;
  }, [markdownText]);

  return (
    <div className="space-y-1 text-xs">
      {renderedBlocks}
      {actionElements}
    </div>
  );
};
