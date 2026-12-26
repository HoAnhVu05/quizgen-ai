import React, { useState, useEffect, useCallback, useRef } from 'react';
import {
  X,
  Edit3,
  BookOpen,
  CheckCircle2,
  XCircle,
  Clock,
  FileText,
  Save,
  CheckSquare,
  Sparkles,
  ArrowRight,
  Check,
  Zap,
  GraduationCap,
  Layers,
  ShieldCheck,
  AlertTriangle,
  BookMarked,
  HelpCircle,
  RotateCcw,
  UploadCloud,
  ChevronRight,
  Lightbulb,
  FileCheck,
  Image as ImageIcon,
  Upload,
  Link2,
  Trash2,
  PenTool,
  Plus,
  Scissors,
  ExternalLink,
  Columns2,
  Maximize2,
  Minimize2,
} from 'lucide-react';
import { InlineSourceDocReader } from './review/InlineSourceDocReader';
import { Question, BloomLevel, ScreenId, UserProfile, QuestionStatus } from '../types';
import { AnswerMode, QuestionType } from '../types/examBlueprint';
import {
  formatTrueFalseOptionForLang,
  getAnswerModeMeta,
  getQuestionTypeDisplayLabel,
  isOmrScannableQuestion,
  isQuestionVietnamese,
  partitionExamQuestions,
  resolveEssayLineConfig,
  resolveQuestionAnswerMode,
} from '../utils/examPartitionUtils';
import {
  convertQuestionType,
  getAnswerModeShortLabel,
  getAvailableAnswerModesForType,
  QUESTION_TYPE_OPTIONS,
} from '../utils/questionConversionUtils';
import { EssayLinesControl } from './common/EssayLinesControl';
import { applyNormalizedQuestionPatch, normalizeQuestionPatch } from '../utils/questionPatchNormalizer';
import { InteractiveExamImage } from './common/InteractiveExamImage';
import { MultiTypeReviewEditor, PassageReviewBanner } from './review/MultiTypeReviewEditor';
import MathRenderer from './MathRenderer';
import apiClient, { API_BASE, resolveImageUrl } from '../services/apiClient';
import { runCommand } from '../services/quantaCommandRegistry';
import { cleanExtractedChunkPreview, normalizeVietnameseLegacyFont } from '../utils/vietnameseFontUtils';
import { normalizeGeneratedQuestion } from '../utils/questionNormalizer';
import { LatexFormulaToolbar } from './LatexFormulaToolbar';
import { ImageLightboxModal } from './ImageLightboxModal';
import { DiagramStudioModal } from './DiagramStudioModal';
import { TextbookSnipperModal } from './TextbookSnipperModal';
import { DocumentPreviewModal } from './DocumentPreviewModal';
import { useQuantaAction, useQuantaStateObserver } from '../hooks/useQuantaAction';

interface ReviewWorkspaceScreenProps {
  questions: Question[];
  onUpdateQuestion: (updated: Question) => void;
  onBatchApprove: () => void;
  onNavigate: (screen: ScreenId) => void;
  onShowToast: (
    type: 'success' | 'info' | 'warning' | 'error',
    title: string,
    message: string
  ) => void;
  currentUser?: UserProfile | null;
  onLoadQuestions?: (questions: Question[]) => void;
  onSelectQuestion?: (question: Question) => void;
}

const SAMPLE_REVIEW_QUESTIONS: Question[] = [
  {
    id: 'sample-q1',
    sourceChunkId: 'chunk-nlp-215',
    textbookName: 'GiaoTrinh_TriTueNhanTao_2026.pdf',
    chapter: 'Chương 4: Xử lý ngôn ngữ tự nhiên (NLP) & Kiến trúc Transformer',
    bloomLevel: 'Nhận biết',
    question: 'Thành phần cốt lõi tạo nên khả năng xử lý ngữ cảnh song song vượt trội của mô hình Transformer trong NLP là gì?',
    options: [
      { id: 'opt-a', label: 'A', text: 'Cơ chế tự chú ý đa đầu (Multi-Head Self-Attention Mechanism)' },
      { id: 'opt-b', label: 'B', text: 'Mạng nơ-ron hồi quy LSTM xử lý tuần tự từng bước thời gian' },
      { id: 'opt-c', label: 'C', text: 'Tầng tích chập 1 chiều (1D-CNN) với kích thước cửa sổ cố định' },
      { id: 'opt-d', label: 'D', text: 'Mô hình phân loại Naive Bayes kết hợp Bag-of-Words' },
    ],
    correctAnswerId: 'opt-a',
    explanation: 'Self-Attention tính toán mối tương quan giữa tất cả các từ trong câu đồng thời, loại bỏ điểm nghẽn tuần tự của RNN/LSTM.',
    confidenceScore: 0.98,
    status: 'pending',
    createdAt: '2026-11-16T10:00:00Z',
    hasFormula: false,
  },
  {
    id: 'sample-q2',
    sourceChunkId: 'chunk-micro-42',
    textbookName: 'GiaoTrinh_KinhTeViMo_2025.pdf',
    chapter: 'Chương 2: Lý thuyết Chi phí sản xuất & Cân bằng thị trường',
    bloomLevel: 'Vận dụng',
    question: 'Trong kinh tế vi mô, khi hàm tổng chi phí là $TC = 2Q^2 + 10Q + 50$, chi phí biên ($MC$) tại mức sản lượng $Q = 5$ bằng bao nhiêu?',
    options: [
      { id: 'opt-a', label: 'A', text: '$MC = 30$' },
      { id: 'opt-b', label: 'B', text: '$MC = 20$' },
      { id: 'opt-c', label: 'C', text: '$MC = 50$' },
      { id: 'opt-d', label: 'D', text: '$MC = 15$' },
    ],
    correctAnswerId: 'opt-a',
    explanation: 'Chi phí biên là đạo hàm bậc nhất của tổng chi phí: $MC = \\frac{d(TC)}{dQ} = 4Q + 10$. Với $Q = 5$, ta có $MC = 4(5) + 10 = 30$.',
    confidenceScore: 0.96,
    status: 'pending',
    createdAt: '2026-11-16T10:05:00Z',
    hasFormula: true,
  },
  {
    id: 'sample-q3',
    sourceChunkId: 'chunk-rag-218',
    textbookName: 'GiaoTrinh_TriTueNhanTao_2026.pdf',
    chapter: 'Chương 4: Xử lý ngôn ngữ tự nhiên (NLP) & Kiến trúc Transformer/RAG',
    bloomLevel: 'Thông hiểu',
    question: 'Kiến trúc RAG (Retrieval-Augmented Generation) giải quyết trực tiếp thách thức cốt tử nào của các mô hình ngôn ngữ lớn (LLM) trong giáo dục?',
    options: [
      { id: 'opt-a', label: 'A', text: 'Triệt tiêu hiện tượng ảo giác (Hallucination) và cung cấp minh chứng đối soát trích dẫn số trang chính xác từ giáo trình' },
      { id: 'opt-b', label: 'B', text: 'Cho phép mô hình chạy mà không cần bộ nhớ GPU' },
      { id: 'opt-c', label: 'C', text: 'Thay thế hoàn toàn quá trình tiền huấn luyện (Pre-training)' },
      { id: 'opt-d', label: 'D', text: 'Tự động dịch đề thi sang 50 ngôn ngữ khác nhau' },
    ],
    correctAnswerId: 'opt-a',
    explanation: 'RAG truy xuất các đoạn văn bản thực tế từ giáo trình làm căn cứ ngữ cảnh (Grounding), đảm bảo mỗi câu hỏi sinh ra đều có bằng chứng trang sách rõ ràng.',
    confidenceScore: 0.99,
    status: 'pending',
    createdAt: '2026-11-16T10:10:00Z',
    hasFormula: false,
  },
  {
    id: 'sample-q4',
    sourceChunkId: 'chunk-cobb-78',
    textbookName: 'GiaoTrinh_KinhTeViMo_2025.pdf',
    chapter: 'Chương 3: Lý thuyết Hành vi Doanh nghiệp & Sản xuất',
    bloomLevel: 'Phân tích',
    question: 'Khi phân tích hàm sản xuất Cobb-Douglas $Y = A \\cdot K^\\alpha \\cdot L^\\beta$, điều kiện nào sau đây thể hiện hiệu quả kinh tế tăng theo quy mô (Increasing Returns to Scale)?',
    options: [
      { id: 'opt-a', label: 'A', text: '$\\alpha + \\beta > 1$' },
      { id: 'opt-b', label: 'B', text: '$\\alpha + \\beta = 1$' },
      { id: 'opt-c', label: 'C', text: '$\\alpha + \\beta < 1$' },
      { id: 'opt-d', label: 'D', text: '$\\alpha = \\beta = 0$' },
    ],
    correctAnswerId: 'opt-a',
    explanation: 'Nếu $\\alpha + \\beta > 1$, khi tăng tất cả các yếu tố đầu vào lên $t$ lần ($t > 1$), sản lượng đầu ra sẽ tăng hơn $t$ lần, biểu thị hiệu quả tăng theo quy mô.',
    confidenceScore: 0.95,
    status: 'pending',
    createdAt: '2026-11-16T10:15:00Z',
    hasFormula: true,
  },
  {
    id: 'sample-q5',
    sourceChunkId: 'chunk-opt-94',
    textbookName: 'GiaoTrinh_TriTueNhanTao_2026.pdf',
    chapter: 'Chương 2: Học có giám sát & Thuật toán Tối ưu hóa',
    bloomLevel: 'Thông hiểu',
    question: 'Trong thuật toán Gradient Descent tối ưu hóa hàm mất mát, công thức cập nhật trọng số nào sau đây là chuẩn xác nhất?',
    options: [
      { id: 'opt-a', label: 'A', text: '$\\theta_{t+1} = \\theta_t - \\eta \\nabla J(\\theta_t)$ với $\\eta$ là tốc độ học (learning rate)' },
      { id: 'opt-b', label: 'B', text: '$\\theta_{t+1} = \\theta_t + \\eta \\nabla J(\\theta_t)$' },
      { id: 'opt-c', label: 'C', text: '$\\theta_{t+1} = \\frac{\\theta_t}{\\nabla J(\\theta_t)}$' },
      { id: 'opt-d', label: 'D', text: '$\\theta_{t+1} = \\theta_t \\cdot \\eta$' },
    ],
    correctAnswerId: 'opt-a',
    explanation: 'Gradient Descent di chuyển ngược hướng với vector đạo hàm riêng (gradient) để tìm điểm cực tiểu của hàm mất mát: $\\theta_{t+1} = \\theta_t - \\eta \\nabla J(\\theta_t)$.',
    confidenceScore: 0.97,
    status: 'pending',
    createdAt: '2026-11-16T10:20:00Z',
    hasFormula: true,
  },
];

const BLOOM_ORDER: BloomLevel[] = ['Nhận biết', 'Thông hiểu', 'Vận dụng', 'Phân tích'];

const BLOOM_STYLE: Record<
  BloomLevel,
  { label: string; en: string; bg: string; color: string; border: string }
> = {
  'Nhận biết': {
    label: 'Nhận biết',
    en: 'Remember',
    bg: 'bg-sky-50',
    color: 'text-sky-700',
    border: 'border-sky-200',
  },
  'Thông hiểu': {
    label: 'Thông hiểu',
    en: 'Understand',
    bg: 'bg-[#e6f4f4]',
    color: 'text-[#008689]',
    border: 'border-[#b2d8d8]',
  },
  'Vận dụng': {
    label: 'Vận dụng',
    en: 'Apply',
    bg: 'bg-amber-50',
    color: 'text-amber-700',
    border: 'border-amber-200',
  },
  'Phân tích': {
    label: 'Phân tích',
    en: 'Analyze',
    bg: 'bg-rose-50',
    color: 'text-rose-700',
    border: 'border-rose-200',
  },
};

export const ReviewWorkspaceScreen: React.FC<ReviewWorkspaceScreenProps> = ({
  questions,
  onUpdateQuestion,
  onBatchApprove,
  onNavigate,
  onShowToast,
  currentUser,
  onLoadQuestions,
  onSelectQuestion,
}) => {
  const [selectedId, setSelectedId] = useState<string>(questions[0]?.id || '');
  const [filterStatus, setFilterStatus] = useState<'all' | 'flagged' | QuestionStatus>('all');
  const [filterPart, setFilterPart] = useState<'all' | 'omr' | 'written'>('all');
  const [filterBloom, setFilterBloom] = useState<'all' | BloomLevel>('all');
  const [isEditing, setIsEditing] = useState(false);
  const [isDocSplitExpanded, setIsDocSplitExpanded] = useState(false);
  const [isFullscreenSplit, setIsFullscreenSplit] = useState(false);
  const [resolvedDocIdsByName, setResolvedDocIdsByName] = useState<Record<string, string>>({});
  const [isGeneratingMissing, setIsGeneratingMissing] = useState(false);

  // Tự động khôi phục câu hỏi từ localStorage nếu state rỗng khi F5 / tải lại trang
  useEffect(() => {
    if ((!questions || questions.length === 0) && onLoadQuestions && currentUser?.id) {
      try {
        const uid = currentUser.id;
        const pendingKey = `quizgen_pending_review_questions_${uid}`;
        const questionsKey = `quizgen_questions_${uid}`;
        const pendingStr =
          localStorage.getItem(pendingKey) ||
          sessionStorage.getItem(pendingKey) ||
          localStorage.getItem(questionsKey);
        if (pendingStr) {
          const loaded = JSON.parse(pendingStr);
          if (Array.isArray(loaded) && loaded.length > 0) {
            onLoadQuestions(loaded);
          }
        }
      } catch {}
    }
  }, [questions?.length, onLoadQuestions, currentUser?.id]);

  // Edit Buffer
  const [editStem, setEditStem] = useState('');
  const [editOptions, setEditOptions] = useState<Question['options']>([]);
  const [editCorrectId, setEditCorrectId] = useState('');
  const [editExplanation, setEditExplanation] = useState('');
  const [editBloom, setEditBloom] = useState<BloomLevel>('Thông hiểu');
  const [editHasImage, setEditHasImage] = useState(false);
  const [editImageUrl, setEditImageUrl] = useState('');
  const [editImageCaption, setEditImageCaption] = useState('');
  const [editStatements, setEditStatements] = useState<NonNullable<Question['statements']>>([]);
  const [editShortAnswer, setEditShortAnswer] = useState('');
  const [editCorrectIds, setEditCorrectIds] = useState<string[]>([]);
  const [editPassageTitle, setEditPassageTitle] = useState('');
  const [editPassageContent, setEditPassageContent] = useState('');
  const [editMatchingPairs, setEditMatchingPairs] = useState<NonNullable<Question['matchingPairs']>>([]);
  const [editSampleAnswer, setEditSampleAnswer] = useState('');
  const [editEssayRubric, setEditEssayRubric] = useState<NonNullable<Question['essayRubric']>>([]);
  const [editQuestionType, setEditQuestionType] = useState<QuestionType>('SINGLE_CHOICE');
  const [editAnswerMode, setEditAnswerMode] = useState<AnswerMode>('MCQ_OMR');
  const [editSectionTitle, setEditSectionTitle] = useState('');
  const [editPoints, setEditPoints] = useState('');
  const [activeFocusedField, setActiveFocusedField] = useState<'stem' | 'explanation' | string>('stem');
  const [genAudit, setGenAudit] = useState<{
    requestedCount: number;
    generatedCount: number;
    domainRequested?: string;
    effectiveDomain?: string;
    pedagogicalPromptProvided?: boolean;
    pedagogicalPromptSnippet?: string;
    availableImagesCount?: number;
    imagesUsedCount?: number;
    samplingMode?: string;
    sampledChaptersCount?: number;
    sampledChunksCount?: number;
    criticEnabled?: boolean;
    criticPassedCount?: number;
    criticFlaggedCount?: number;
    fallbackCount?: number;
    notices?: string[];
  } | null>(() => {
    try {
      const raw = sessionStorage.getItem('quizgen_last_gen_audit');
      return raw ? JSON.parse(raw) : null;
    } catch {
      return null;
    }
  });

  // Lightbox modal state
  const [lightboxData, setLightboxData] = useState<{
    isOpen: boolean;
    url: string;
    caption?: string;
  }>({
    isOpen: false,
    url: '',
    caption: '',
  });
  const [imgErrorMap, setImgErrorMap] = useState<Record<string, boolean>>({});
  const [isDiagramStudioOpen, setIsDiagramStudioOpen] = useState(false);
  const [isSnipperOpen, setIsSnipperOpen] = useState(false);
  const [isAttachPopoverOpen, setIsAttachPopoverOpen] = useState(false);
  const [showUrlInput, setShowUrlInput] = useState(false);
  const [showApproveAllModal, setShowApproveAllModal] = useState(false);
  const attachPopoverRef = useRef<HTMLDivElement>(null);
  const [evidenceCache, setEvidenceCache] = useState<
    Record<string, { text: string; pageNumber?: number | string; documentId?: string; chapter?: string }>
  >({});
  const [evidenceLoading, setEvidenceLoading] = useState(false);
  const [docPreviewModal, setDocPreviewModal] = useState<{
    isOpen: boolean;
    fileUrl: string;
    fileName: string;
    initialPage?: number;
  }>({ isOpen: false, fileUrl: '', fileName: '' });

  useEffect(() => {
    function handleClickOutside(event: MouseEvent) {
      if (attachPopoverRef.current && !attachPopoverRef.current.contains(event.target as Node)) {
        setIsAttachPopoverOpen(false);
      }
    }
    if (isAttachPopoverOpen) {
      document.addEventListener('mousedown', handleClickOutside);
      return () => document.removeEventListener('mousedown', handleClickOutside);
    }
  }, [isAttachPopoverOpen]);

  const partitionedAll = partitionExamQuestions(questions);
  const filteredQuestions = partitionedAll.orderedQuestions.filter((q) => {
    const matchStatus =
      filterStatus === 'all'
        ? true
        : filterStatus === 'flagged'
        ? Boolean(q.isFallback || q.needsReview || q.criticStatus === 'warning' || q.criticStatus === 'fallback_warning')
        : q.status === filterStatus;
    const matchBloom = filterBloom === 'all' || q.bloomLevel === filterBloom;
    const isOmr = isOmrScannableQuestion(q);
    const matchPart =
      filterPart === 'all' ? true : filterPart === 'omr' ? isOmr : !isOmr;
    return matchStatus && matchBloom && matchPart;
  });

  const activeQuestion =
    filteredQuestions.find((q) => q.id === selectedId) ||
    filteredQuestions[0] ||
    questions.find((q) => q.id === selectedId) ||
    questions[0];

  // Truy xuất minh chứng nguyên văn từ RAG / Document Service nếu câu hỏi chưa đính kèm sẵn sourceEvidence
  useEffect(() => {
    const cid = activeQuestion?.sourceChunkId?.trim();
    const cidLower = (cid || '').toLowerCase();
    const isSyntheticChunk =
      !cid ||
      ['none', 'null', 'undefined', 'manual-studio', 'manual', 'local', 'chunk-1', 'chunk-2', 'chunk-3'].includes(cidLower) ||
      cidLower.startsWith('chunk-quanta-') ||
      ['chunk-nlp-215', 'chunk-micro-42', 'chunk-rag-218', 'chunk-cobb-78', 'chunk-opt-94'].includes(cidLower);
    const needsChunkDocCheck = Boolean(activeQuestion && cid && !isSyntheticChunk && !evidenceCache[cid]?.documentId);
    if (
      !activeQuestion ||
      isSyntheticChunk ||
      (!needsChunkDocCheck && (activeQuestion.sourceEvidence || evidenceCache[cid]))
    ) {
      return;
    }

    let cancelled = false;
    setEvidenceLoading(true);
    void (async () => {
      try {
        let res = await apiClient.fetch(`${API_BASE}/rag/chunks/${encodeURIComponent(cid)}`, {
          headers: { 'X-Quanta-Silent': '1' },
        });
        if (!res.ok) {
          res = await apiClient.fetch(`${API_BASE}/chunks/${encodeURIComponent(cid)}`, {
            headers: { 'X-Quanta-Silent': '1' },
          });
        }
        if (res.ok) {
          const data = await res.json();
          const txt = data?.text || data?.textSnippet || data?.text_snippet || '';
          if (!cancelled && txt) {
            setEvidenceCache((prev) => ({
              ...prev,
              [cid]: {
                text: String(txt),
                pageNumber: data?.pageNumber ?? data?.page_number,
                documentId: data?.documentId ?? data?.document_id,
                chapter: data?.chapter,
              },
            }));
          }
        }
      } catch {
      } finally {
        if (!cancelled) setEvidenceLoading(false);
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [activeQuestion?.id, activeQuestion?.sourceChunkId, activeQuestion?.sourceEvidence, evidenceCache]);

  const handleOpenSourceDocument = async () => {
    if (!activeQuestion) return;
    const cached = evidenceCache[activeQuestion.sourceChunkId];
    let targetDocId = cached?.documentId || activeQuestion.documentId || '';
    const targetPage = Number(cached?.pageNumber || activeQuestion.pageNumber || 1) || 1;

    if (!targetDocId) {
      try {
        const res = await apiClient.fetch(`${API_BASE}/documents/documents`);
        if (res.ok) {
          const list = await res.json();
          const docs = Array.isArray(list) ? list : list?.documents || [];
          const tName = normalizeVietnameseLegacyFont(activeQuestion.textbookName || '').toLowerCase().trim();
          const found = docs.find((d: any) => {
            const dn = normalizeVietnameseLegacyFont(String(d?.name || d?.fileName || '')).toLowerCase().trim();
            return dn === tName || (tName && (dn.includes(tName) || tName.includes(dn)));
          });
          if (found?.id) {
            targetDocId = String(found.id);
          }
        }
      } catch {}
    }

    if (!targetDocId) {
      onShowToast(
        'warning',
        'Chưa liên kết được tệp gốc',
        `Không tìm thấy ID giáo trình "${activeQuestion.textbookName}" trong kho tài liệu để mở tự động.`
      );
      return;
    }

    setDocPreviewModal({
      isOpen: true,
      fileUrl: `${API_BASE}/documents/documents/${encodeURIComponent(targetDocId)}/stream`,
      fileName: activeQuestion.textbookName || 'Giaotrinh.pdf',
      initialPage: targetPage,
    });
  };

  // Hỗ trợ phím Esc thoát nhanh chế độ Đọc Song Song Toàn Màn Hình (100vw x 100vh)
  useEffect(() => {
    if (!isFullscreenSplit) return;
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    const onKeyDown = (ev: KeyboardEvent) => {
      if (ev.key === 'Escape') {
        setIsFullscreenSplit(false);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => {
      document.body.style.overflow = prevOverflow;
      window.removeEventListener('keydown', onKeyDown);
    };
  }, [isFullscreenSplit]);

  // Tự động ánh xạ documentId từ kho tài liệu khi bật chế độ Đọc Giáo Trình Song Song 50/50
  useEffect(() => {
    if ((!isDocSplitExpanded && !isFullscreenSplit) || !activeQuestion) return;
    const cachedDocId = activeQuestion.documentId || evidenceCache[activeQuestion.sourceChunkId]?.documentId;
    const tName = normalizeVietnameseLegacyFont(activeQuestion.textbookName || '').toLowerCase().trim();
    if (cachedDocId || !tName || resolvedDocIdsByName[tName]) return;
    let cancelled = false;
    apiClient
      .fetch(`${API_BASE}/documents/documents`)
      .then((res) => (res.ok ? res.json() : null))
      .then((list) => {
        if (cancelled || !list) return;
        const docs = Array.isArray(list) ? list : list?.documents || [];
        const found = docs.find((d: any) => {
          const dn = normalizeVietnameseLegacyFont(String(d?.name || d?.fileName || '')).toLowerCase().trim();
          return dn === tName || (tName && (dn.includes(tName) || tName.includes(dn)));
        });
        if (found?.id) {
          setResolvedDocIdsByName((prev) => ({ ...prev, [tName]: String(found.id) }));
        }
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, [isDocSplitExpanded, isFullscreenSplit, activeQuestion, evidenceCache, resolvedDocIdsByName]);

  useEffect(() => {
    if (activeQuestion) {
      let stem = activeQuestion.question;
      let opts = activeQuestion.options.map((o) => ({ ...o }));
      let correctId = activeQuestion.correctAnswerId;
      let expl = activeQuestion.explanation;
      let bloom = activeQuestion.bloomLevel;
      let hasImg = !!activeQuestion.hasImage;
      let imgUrl = activeQuestion.imageUrl || '';
      let imgCap = activeQuestion.imageCaption || '';
      let qType: QuestionType = (activeQuestion.questionType as QuestionType) || 'SINGLE_CHOICE';
      let aMode: AnswerMode = resolveQuestionAnswerMode(activeQuestion);
      let secTitle = activeQuestion.sectionTitle || '';
      let ptsStr =
        activeQuestion.points !== undefined && Number(activeQuestion.points) > 0
          ? String(activeQuestion.points)
          : '';
      let statements = (activeQuestion.statements || []).map((s) => ({ ...s }));
      let shortAns = activeQuestion.shortAnswer !== undefined ? String(activeQuestion.shortAnswer) : '';
      let correctIds =
        activeQuestion.correctAnswerIds && activeQuestion.correctAnswerIds.length > 0
          ? [...activeQuestion.correctAnswerIds]
          : activeQuestion.correctAnswerId
          ? [activeQuestion.correctAnswerId]
          : [];
      let passageTitle = activeQuestion.passageData?.title || '';
      let passageContent = activeQuestion.passageData?.content || '';
      let matchingPairs = (activeQuestion.matchingPairs || []).map((p) => ({ ...p }));
      let sampleAns = activeQuestion.sampleAnswer || '';
      let essayRubric = (activeQuestion.essayRubric || []).map((r) => ({ ...r }));
      let restoredDraft = false;

      // Kiểm tra và tự động khôi phục bản nháp chưa lưu (đủ 7 dạng câu hỏi)
      try {
        const savedDraftStr = localStorage.getItem(`quizgen_draft_q_${activeQuestion.id}`);
        if (savedDraftStr) {
          const draft = JSON.parse(savedDraftStr);
          const hasChanges = Boolean(
            draft &&
              ((draft.stem !== undefined && draft.stem !== activeQuestion.question) ||
                (draft.correctId !== undefined && draft.correctId !== activeQuestion.correctAnswerId) ||
                (draft.explanation !== undefined && draft.explanation !== activeQuestion.explanation) ||
                (draft.shortAnswer !== undefined && draft.shortAnswer !== (activeQuestion.shortAnswer !== undefined ? String(activeQuestion.shortAnswer) : '')) ||
                (draft.sampleAnswer !== undefined && draft.sampleAnswer !== (activeQuestion.sampleAnswer || '')) ||
                (Array.isArray(draft.statements) && JSON.stringify(draft.statements) !== JSON.stringify(activeQuestion.statements || [])) ||
                (Array.isArray(draft.matchingPairs) && JSON.stringify(draft.matchingPairs) !== JSON.stringify(activeQuestion.matchingPairs || [])) ||
                (Array.isArray(draft.essayRubric) && JSON.stringify(draft.essayRubric) !== JSON.stringify(activeQuestion.essayRubric || [])) ||
                (Array.isArray(draft.correctIds) && JSON.stringify(draft.correctIds) !== JSON.stringify(correctIds)) ||
                (draft.questionType && draft.questionType !== qType) ||
                (draft.sectionTitle !== undefined && draft.sectionTitle !== secTitle) ||
                (draft.points !== undefined && draft.points !== ptsStr) ||
                (draft.passageTitle !== undefined && draft.passageTitle !== passageTitle) ||
                (draft.passageContent !== undefined && draft.passageContent !== passageContent))
          );
          if (hasChanges) {
            if (draft.stem !== undefined) stem = draft.stem;
            if (Array.isArray(draft.options)) opts = draft.options;
            if (draft.correctId !== undefined) correctId = draft.correctId;
            if (draft.explanation !== undefined) expl = draft.explanation;
            if (draft.bloom) bloom = draft.bloom;
            if (draft.hasImage !== undefined) hasImg = draft.hasImage;
            if (draft.imageUrl !== undefined) imgUrl = draft.imageUrl;
            if (draft.imageCaption !== undefined) imgCap = draft.imageCaption;
            if (draft.questionType) qType = draft.questionType as QuestionType;
            if (draft.answerMode) aMode = draft.answerMode as AnswerMode;
            if (draft.sectionTitle !== undefined) secTitle = draft.sectionTitle;
            if (draft.points !== undefined) ptsStr = String(draft.points);
            if (Array.isArray(draft.statements)) statements = draft.statements;
            if (draft.shortAnswer !== undefined) shortAns = String(draft.shortAnswer);
            if (Array.isArray(draft.correctIds)) correctIds = draft.correctIds;
            if (draft.passageTitle !== undefined) passageTitle = draft.passageTitle;
            if (draft.passageContent !== undefined) passageContent = draft.passageContent;
            if (Array.isArray(draft.matchingPairs)) matchingPairs = draft.matchingPairs;
            if (draft.sampleAnswer !== undefined) sampleAns = draft.sampleAnswer;
            if (Array.isArray(draft.essayRubric)) essayRubric = draft.essayRubric;
            restoredDraft = true;
          }
        }
      } catch (err) {
        console.warn('Không đọc được bản nháp câu hỏi:', err);
      }

      setEditStem(stem);
      setEditOptions(opts);
      setEditCorrectId(correctId);
      setEditExplanation(expl);
      setEditBloom(bloom);
      setEditHasImage(hasImg);
      setEditImageUrl(imgUrl);
      setEditImageCaption(imgCap);
      setEditStatements(statements);
      setEditShortAnswer(shortAns);
      setEditCorrectIds(correctIds);
      setEditPassageTitle(passageTitle);
      setEditPassageContent(passageContent);
      setEditMatchingPairs(matchingPairs);
      setEditSampleAnswer(sampleAns);
      setEditEssayRubric(essayRubric);
      setEditQuestionType(qType);
      setEditAnswerMode(aMode);
      setEditSectionTitle(secTitle);
      setEditPoints(ptsStr);
      setIsEditing(restoredDraft);
      if (restoredDraft) {
        onShowToast?.(
          'info',
          'Khôi phục bản nháp tự động',
          'Đã tự động khôi phục nội dung câu hỏi Thầy/Cô đang chỉnh sửa dở dang trước đó.'
        );
      }
      onSelectQuestion?.(activeQuestion);
    }
  }, [activeQuestion?.id, onSelectQuestion]);

  // Tự động lưu nháp khi đang gõ chỉnh sửa câu hỏi (Auto-save in-progress edit draft)
  useEffect(() => {
    if (isEditing && activeQuestion?.id) {
      const timer = setTimeout(() => {
        try {
          const draft = {
            stem: editStem,
            options: editOptions,
            correctId: editCorrectId,
            correctIds: editCorrectIds,
            explanation: editExplanation,
            bloom: editBloom,
            hasImage: editHasImage,
            imageUrl: editImageUrl,
            imageCaption: editImageCaption,
            questionType: editQuestionType,
            answerMode: editAnswerMode,
            sectionTitle: editSectionTitle,
            points: editPoints,
            statements: editStatements,
            shortAnswer: editShortAnswer,
            matchingPairs: editMatchingPairs,
            sampleAnswer: editSampleAnswer,
            essayRubric: editEssayRubric,
            passageTitle: editPassageTitle,
            passageContent: editPassageContent,
            updatedAt: Date.now(),
          };
          localStorage.setItem(`quizgen_draft_q_${activeQuestion.id}`, JSON.stringify(draft));
        } catch (err) {
          console.warn('Không lưu được bản nháp câu hỏi:', err);
        }
      }, 500);
      return () => clearTimeout(timer);
    }
  }, [
    isEditing,
    activeQuestion?.id,
    editStem,
    editOptions,
    editCorrectId,
    editCorrectIds,
    editExplanation,
    editBloom,
    editHasImage,
    editImageUrl,
    editImageCaption,
    editQuestionType,
    editAnswerMode,
    editSectionTitle,
    editPoints,
    editStatements,
    editShortAnswer,
    editMatchingPairs,
    editSampleAnswer,
    editEssayRubric,
    editPassageTitle,
    editPassageContent,
  ]);

  const handleStatusChange = useCallback(
    (status: QuestionStatus) => {
      if (!activeQuestion) return;
      const isLastPending =
        status === 'approved' &&
        activeQuestion.status === 'pending' &&
        questions.filter((q) => q.id !== activeQuestion.id && q.status === 'pending').length === 0;

      onUpdateQuestion({
        ...activeQuestion,
        status,
      });

      if (isLastPending) {
        onShowToast(
          'success',
          'Hoàn tất kiểm duyệt câu cuối cùng',
          'Toàn bộ câu hỏi đã được chốt. Nhấn "Duyệt nhanh & Sang Bước 4" khi sẵn sàng xuất đề.'
        );
        return;
      }

      if (status === 'approved') {
        onShowToast(
          'success',
          'Đã chốt câu hỏi vào Ngân hàng Đề',
          `Câu hỏi thuộc "${activeQuestion.chapter}" đã sẵn sàng để đóng gói đề thi.`
        );
      } else if (status === 'rejected') {
        onShowToast(
          'warning',
          'Đã đánh dấu loại bỏ câu hỏi',
          `Câu hỏi thuộc "${activeQuestion.chapter}" đã được loại khỏi bộ đề.`
        );
      }

      const currentIndex = filteredQuestions.findIndex((q) => q.id === activeQuestion.id);
      if (currentIndex >= 0 && currentIndex < filteredQuestions.length - 1) {
        setSelectedId(filteredQuestions[currentIndex + 1].id);
      } else {
        const nextPending = filteredQuestions.find((q) => q.id !== activeQuestion.id && q.status === 'pending');
        if (nextPending) {
          setSelectedId(nextPending.id);
        }
      }
    },
    [activeQuestion, filteredQuestions, questions, onUpdateQuestion, onShowToast, onNavigate]
  );

  // Keyboard shortcuts for fast teacher review (A = Approve, R = Reject, E = Edit)
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.ctrlKey || e.metaKey || e.altKey) return;
      const targetEl = e.target as HTMLElement | null;
      const tag = targetEl?.tagName;
      if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT' || targetEl?.isContentEditable || isEditing) return;

      if (e.key === 'a' || e.key === 'A') {
        e.preventDefault();
        handleStatusChange('approved');
      } else if (e.key === 'r' || e.key === 'R') {
        e.preventDefault();
        handleStatusChange('rejected');
      } else if (e.key === 'e' || e.key === 'E') {
        e.preventDefault();
        setIsEditing(true);
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [handleStatusChange, isEditing]);

  // Bàn tay ảo Quanta: Lọc câu hỏi, chọn câu hỏi, cập nhật câu hỏi trực tiếp trên màn hình
  useQuantaAction(
    'FILTER_QUESTIONS',
    (payload) => {
      if (!payload) return;
      if (payload.status) {
        setFilterStatus(payload.status);
      }
      if (payload.bloomLevel) {
        setFilterBloom(payload.bloomLevel);
      }
      onShowToast('info', 'Quanta Bàn tay ảo', `Đã lọc danh sách câu hỏi: Bloom ${payload.bloomLevel || 'Tất cả'}, Trạng thái ${payload.status || 'Tất cả'}`);
    },
    [onShowToast]
  );

  useQuantaAction(
    'SELECT_QUESTION',
    (payload) => {
      const qId = typeof payload === 'string' ? payload : payload?.id || payload?.questionId;
      if (qId && questions.some((q) => q.id === qId)) {
        setSelectedId(qId);
        onShowToast('info', 'Quanta Bàn tay ảo', `Đã chuyển vùng chọn sang câu hỏi [${qId}].`);
      }
    },
    [questions, onShowToast]
  );

  useQuantaAction(
    'UPDATE_QUESTION',
    (payload) => {
      if (!payload) return;
      const targetId = payload.id || payload.questionId || activeQuestion?.id;
      const current = questions.find((q) => q.id === targetId);
      if (current) {
        const updated: Question = applyNormalizedQuestionPatch(current, payload);
        onUpdateQuestion(updated);
        onShowToast('success', 'Quanta Bàn tay ảo', `Đã cập nhật nội dung câu hỏi [${targetId}] trên giao diện.`);
      }
    },
    [questions, activeQuestion, onUpdateQuestion, onShowToast]
  );

  useQuantaStateObserver(
    'step3_review',
    () => ({
      totalQuestions: questions.length,
      filteredCount: filteredQuestions.length,
      activeQuestionId: activeQuestion?.id || null,
      filterStatus,
      filterBloom,
    }),
    [questions.length, filteredQuestions.length, activeQuestion?.id, filterStatus, filterBloom]
  );

  const handleInsertFormula = (snippet: string) => {
    if (activeFocusedField === 'stem') {
      setEditStem((prev) => (prev ? `${prev} ${snippet}` : snippet));
    } else if (activeFocusedField === 'explanation') {
      setEditExplanation((prev) => (prev ? `${prev} ${snippet}` : snippet));
    } else {
      setEditOptions((prev) =>
        prev.map((opt) =>
          opt.id === activeFocusedField ? { ...opt, text: opt.text ? `${opt.text} ${snippet}` : snippet } : opt
        )
      );
    }
  };

  const handleSwitchReviewTypeOrMode = (nextType: QuestionType, nextMode?: AnswerMode) => {
    if (!activeQuestion) return;
    const converted = convertQuestionType(
      {
        ...activeQuestion,
        question: editStem,
        explanation: editExplanation,
        options: editOptions,
        correctAnswerId: editCorrectId,
        correctAnswerIds: editCorrectIds,
        statements: editStatements,
        shortAnswer: editShortAnswer,
        matchingPairs: editMatchingPairs,
        sampleAnswer: editSampleAnswer,
        essayRubric: editEssayRubric,
        questionType: editQuestionType,
        answerMode: editAnswerMode,
      },
      nextType,
      nextMode
    );
    setEditQuestionType(converted.questionType || nextType);
    setEditAnswerMode(converted.answerMode || resolveQuestionAnswerMode(converted));
    if (Array.isArray(converted.options)) {
      setEditOptions(converted.options);
      setEditCorrectId(converted.correctAnswerId || converted.options[0]?.id || '');
      setEditCorrectIds(converted.correctAnswerIds || (converted.correctAnswerId ? [converted.correctAnswerId] : []));
    }
    if (Array.isArray(converted.statements)) setEditStatements(converted.statements);
    if (converted.shortAnswer !== undefined) setEditShortAnswer(String(converted.shortAnswer));
    if (Array.isArray(converted.matchingPairs)) setEditMatchingPairs(converted.matchingPairs);
    if (converted.sampleAnswer !== undefined) setEditSampleAnswer(converted.sampleAnswer);
    if (Array.isArray(converted.essayRubric)) setEditEssayRubric(converted.essayRubric);
  };

  const handleSaveEdit = () => {
    if (!activeQuestion) return;
    if (!editStem.trim()) {
      onShowToast('warning', 'Nội dung câu hỏi trống', 'Vui lòng nhập nội dung câu hỏi trước khi lưu.');
      return;
    }
    const hasFormula =
      editStem.includes('$') ||
      editExplanation.includes('$') ||
      editOptions.some((o) => o.text.includes('$')) ||
      !!activeQuestion.hasFormula;

    const qType = editQuestionType || activeQuestion.questionType || 'SINGLE_CHOICE';
    const parsedPts = editPoints.trim() ? Number.parseFloat(editPoints) : NaN;
    const rawPatch: Record<string, any> = {
      questionType: qType,
      answerMode: editAnswerMode,
      sectionTitle: editSectionTitle.trim() || activeQuestion.sectionTitle,
      points: Number.isFinite(parsedPts) && parsedPts >= 0 ? Math.round(parsedPts * 100) / 100 : undefined,
      question: editStem.trim(),
      options: editOptions,
      correctAnswerId: qType === 'MULTIPLE_RESPONSE' ? (editCorrectIds[0] || editCorrectId) : editCorrectId,
      correctAnswerIds: qType === 'MULTIPLE_RESPONSE' ? editCorrectIds : undefined,
      statements: qType === 'TRUE_FALSE_GROUP' ? editStatements : undefined,
      shortAnswer: qType === 'SHORT_ANSWER' ? editShortAnswer : undefined,
      matchingPairs: qType === 'MATCHING' ? editMatchingPairs : undefined,
      sampleAnswer: qType === 'ESSAY' ? editSampleAnswer : undefined,
      essayRubric: qType === 'ESSAY' ? editEssayRubric : undefined,
      passageData: activeQuestion.passageData
        ? {
            ...activeQuestion.passageData,
            title: editPassageTitle,
            content: editPassageContent,
          }
        : activeQuestion.passageData,
      explanation: editExplanation,
      bloomLevel: editBloom,
      imageUrl: editHasImage ? editImageUrl : undefined,
      imageCaption: editHasImage ? editImageCaption : undefined,
      hasFormula,
    };
    const normalizedPatch = normalizeQuestionPatch(rawPatch, activeQuestion.questionType);
    onUpdateQuestion({
      ...activeQuestion,
      ...normalizedPatch,
      hasImage: editHasImage && !!editImageUrl,
      imageUrl: editHasImage ? editImageUrl : undefined,
      imageCaption: editHasImage ? editImageCaption : undefined,
      isFallback: false,
      needsReview: false,
      criticStatus: 'pass',
      criticNote: undefined,
    });
    try {
      localStorage.removeItem(`quizgen_draft_q_${activeQuestion.id}`);
    } catch (err) {
      console.warn('Không xóa được bản nháp câu hỏi:', err);
    }
    setIsEditing(false);
    onShowToast('info', 'Đã lưu chỉnh sửa', 'Nội dung câu hỏi, công thức và hình ảnh minh họa đã được cập nhật.');
  };

  const handleQuickBloomCycle = () => {
    if (!activeQuestion) return;
    const idx = BLOOM_ORDER.indexOf(activeQuestion.bloomLevel);
    const nextBloom = BLOOM_ORDER[(idx + 1) % BLOOM_ORDER.length];
    onUpdateQuestion({
      ...activeQuestion,
      bloomLevel: nextBloom,
    });
    onShowToast(
      'info',
      'Đã đổi mức độ Bloom',
      `Đã chuyển câu hỏi sang mức "${BLOOM_STYLE[nextBloom].label}" (${BLOOM_STYLE[nextBloom].en}).`
    );
  };

  const handleOptionTextChange = (optId: string, newText: string) => {
    setEditOptions((prev) =>
      prev.map((o) => (o.id === optId ? { ...o, text: newText } : o))
    );
  };

  const handleGenerateMissingQuestions = async () => {
    if (!genAudit || isGeneratingMissing || !onLoadQuestions) return;
    const missing = Math.max(0, (genAudit.requestedCount || 0) - questions.length);
    if (missing <= 0) return;

    let lastReq: any = null;
    try {
      const rawReq = sessionStorage.getItem('quizgen_last_gen_request');
      if (rawReq) lastReq = JSON.parse(rawReq);
    } catch {}

    const refBookName = lastReq?.documentName || questions[0]?.textbookName || '';
    const refDocId =
      lastReq?.documentId ||
      questions.find((q) => q.documentId)?.documentId ||
      (refBookName ? resolvedDocIdsByName[refBookName] : '') ||
      '';

    if (!refDocId) {
      onShowToast('warning', 'Thiếu thông tin giáo trình', 'Đang chuyển về Bước 2 để Thầy/Cô chọn lại giáo trình sinh bổ sung.');
      onNavigate('generate');
      return;
    }

    setIsGeneratingMissing(true);
    try {
      const half = Math.floor(missing / 2);
      const bloomMatrix = {
        nhanBiet: half,
        thongHieu: missing - half,
        vanDung: 0,
        phanTich: 0,
      };
      const chapters =
        Array.isArray(lastReq?.chapters) && lastReq.chapters.length > 0
          ? lastReq.chapters
          : Array.from(new Set(questions.map((q) => q.chapter).filter(Boolean)));
      const genRes = await runCommand('exam.generate', {
        mode: 'api',
        action: 'regenerate_question',
        payload: {
          documentId: refDocId,
          document_id: refDocId,
          documentIds: Array.isArray(lastReq?.documentIds) && lastReq.documentIds.length > 0 ? lastReq.documentIds : [refDocId],
          document_name: refBookName,
          documentName: refBookName,
          chapters,
          bloomMatrix,
          bloom_matrix: bloomMatrix,
          domain: lastReq?.domain || genAudit.effectiveDomain || 'auto',
          pedagogicalPrompt: lastReq?.pedagogicalPrompt || `Sinh bổ sung ${missing} câu mới không trùng các câu đã có.`,
        },
        skipVisual: true,
        skipNavigate: true,
        silentSync: true,
      });
      if (!genRes.ok) {
        throw new Error(genRes.data?.errorText || genRes.error || `HTTP ${genRes.data?.httpStatus || 500}`);
      }
      const data = genRes.data?.payload;
      const rawNew: any[] = Array.isArray(data) ? data : Array.isArray(data?.questions) ? data.questions : [];
      if (rawNew.length === 0) {
        throw new Error('Không sinh thêm được câu hỏi mới từ ngữ cảnh này.');
      }
      const mappedExtra = rawNew
        .slice(0, missing)
        .map((item, idx) =>
          normalizeGeneratedQuestion(item, refBookName, lastReq?.defaultChapter || chapters[0] || 'Chương tổng hợp', questions.length + idx)
        );
      const merged = [...questions, ...mappedExtra];
      onLoadQuestions(merged);
      const nextAudit = {
        ...genAudit,
        generatedCount: merged.length,
      };
      setGenAudit(nextAudit);
      try {
        sessionStorage.setItem('quizgen_last_gen_audit', JSON.stringify(nextAudit));
      } catch {}
      onShowToast('success', 'Đã sinh bổ sung câu hỏi', `Đã thêm ${mappedExtra.length} câu mới (Tổng: ${merged.length}/${genAudit.requestedCount} câu).`);
    } catch (err: any) {
      onShowToast('error', 'Sinh bổ sung thất bại', err?.message || 'Không thể gọi AI sinh thêm câu hỏi.');
    } finally {
      setIsGeneratingMissing(false);
    }
  };

  const executeApproveAllAndProceed = async () => {
    setShowApproveAllModal(false);
    await Promise.resolve(onBatchApprove());
    onNavigate('bank');
  };

  const handleApproveAllAndProceedToExport = () => {
    if (flaggedCount > 0) {
      setShowApproveAllModal(true);
      return;
    }
    void executeApproveAllAndProceed();
  };

  const pendingCount = questions.filter((q) => q.status === 'pending').length;
  const isLastPendingQuestion = Boolean(
    activeQuestion &&
    activeQuestion.status === 'pending' &&
    questions.filter((q) => q.id !== activeQuestion.id && q.status === 'pending').length === 0
  );
  const flaggedCount = questions.filter(
    (q) => q.isFallback || q.needsReview || q.criticStatus === 'warning' || q.criticStatus === 'fallback_warning'
  ).length;
  const approvedCount = questions.filter(
    (q) => q.status === 'approved' || q.status === 'locked_for_exam'
  ).length;
  const rejectedCount = questions.filter((q) => q.status === 'rejected').length;

  const getStatusBadge = (status: QuestionStatus) => {
    switch (status) {
      case 'approved':
      case 'locked_for_exam':
        return {
          label: 'Đã chốt vào Đề thi',
          className: 'bg-emerald-50 text-emerald-700 border-emerald-200',
          icon: <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600 shrink-0" />,
        };
      case 'rejected':
        return {
          label: 'Đã loại bỏ',
          className: 'bg-rose-50 text-rose-700 border-rose-200',
          icon: <XCircle className="w-3.5 h-3.5 text-rose-500 shrink-0" />,
        };
      default:
        return {
          label: 'Chờ kiểm tra',
          className: 'bg-amber-50 text-amber-700 border-amber-200',
          icon: <Clock className="w-3.5 h-3.5 text-amber-500 shrink-0" />,
        };
    }
  };

  if (questions.length === 0) {
    return (
      <div className="flex-1 overflow-y-auto p-6 flex items-center justify-center">
        <div className="bg-white rounded-2xl border border-slate-200 p-8 sm:p-10 text-center shadow-xs max-w-lg w-full space-y-5">
          <div className="w-14 h-14 rounded-2xl bg-amber-50 border border-amber-200 text-amber-600 flex items-center justify-center mx-auto shadow-2xs">
            <CheckSquare className="w-7 h-7 text-amber-600" />
          </div>

          <div className="space-y-2">
            <div className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-bold bg-amber-50 text-amber-800 border border-amber-200">
              Bước 3/4 • Đối soát &amp; Biên tập Đề
            </div>
            <h3 className="text-base sm:text-lg font-bold text-slate-900">
              Chưa có câu hỏi nào trong phiên làm việc
            </h3>
            <p className="text-xs sm:text-sm text-slate-500 max-w-md mx-auto leading-relaxed">
              Hãy sinh câu hỏi từ giáo trình ở Bước 2, hoặc nạp nhanh bộ câu hỏi mẫu để trải nghiệm giao diện đối soát 2 cột song song.
            </p>
          </div>

          {/* 2 Clean Action Buttons */}
          <div className="flex flex-col sm:flex-row items-center justify-center gap-2.5 pt-1">
            <button
              data-testid="review-empty-generate-btn"
              onClick={() => onNavigate('generate')}
              className="w-full sm:w-auto px-5 py-2.5 bg-[#008689] hover:bg-[#006f72] text-white font-bold text-xs rounded-xl shadow-xs flex items-center justify-center gap-2 transition-colors cursor-pointer"
            >
              <Sparkles className="w-4 h-4" />
              <span>Sinh câu hỏi ở Bước 2</span>
            </button>

            <button
              data-testid="review-empty-load-sample-btn"
              onClick={() => {
                if (onLoadQuestions) {
                  onLoadQuestions(SAMPLE_REVIEW_QUESTIONS);
                  onShowToast(
                    'success',
                    'Đã nạp 5 câu hỏi mẫu',
                    'Bộ câu hỏi đối soát kèm trích dẫn giáo trình và công thức KaTeX đã sẵn sàng.'
                  );
                }
              }}
              className="w-full sm:w-auto px-4 py-2.5 bg-amber-50 hover:bg-amber-100 text-amber-900 font-bold text-xs rounded-xl border border-amber-200 flex items-center justify-center gap-1.5 transition-colors cursor-pointer"
            >
              <Zap className="w-3.5 h-3.5 text-amber-600 fill-amber-600" />
              <span>Nạp 5 câu hỏi mẫu</span>
            </button>
          </div>

          {/* Minimal Capabilities Summary */}
          <div className="pt-4 border-t border-slate-100 flex items-center justify-center gap-3 text-[11px] text-slate-400 flex-wrap">
            <span className="flex items-center gap-1">
              <BookOpen className="w-3 h-3 text-slate-400" />
              Trích dẫn giáo trình
            </span>
            <span>•</span>
            <span className="flex items-center gap-1">
              <Layers className="w-3 h-3 text-slate-400" />
              Chuẩn 4 mức Bloom
            </span>
            <span>•</span>
            <span className="flex items-center gap-1">
              <FileCheck className="w-3 h-3 text-slate-400" />
              Công thức KaTeX
            </span>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div data-testid="review-main-workspace" className="flex-1 overflow-y-auto p-3.5 sm:p-5 md:p-6 space-y-3.5 sm:space-y-4">
      {/* Top Connected Workflow Bar */}
      <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm space-y-3">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 pb-3 border-b border-slate-100">
          <div className="flex items-center gap-2">
            <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-lg text-[11px] font-extrabold uppercase tracking-wider bg-amber-50 text-amber-800 border border-amber-200 shadow-2xs">
              <CheckSquare className="w-3.5 h-3.5 text-amber-600" />
              Bước 3/4 • Đối Soát Minh Chứng & Biên Tập Đề (Amber)
            </span>
            <span className="text-xs text-slate-500 font-semibold bg-slate-100 px-2 py-0.5 rounded-md hidden md:inline-block">
              Đối chiếu song song giáo trình gốc
            </span>
          </div>
          <span className="text-xs text-slate-500 font-medium">
            Tổng cộng: <strong className="text-slate-800 font-bold">{questions.length}</strong> câu hỏi
          </span>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-2">
            <div className="flex flex-wrap items-center bg-slate-100 p-1 rounded-lg border border-slate-200">
              {[
                { id: 'all', label: `Tất cả (${questions.length})` },
                ...(flaggedCount > 0 ? [{ id: 'flagged', label: `Cần rà soát (${flaggedCount})` }] : []),
                { id: 'pending', label: `Chờ kiểm tra (${pendingCount})` },
                { id: 'approved', label: `Đã chốt (${approvedCount})` },
                { id: 'rejected', label: `Đã loại (${rejectedCount})` },
              ].map((tab) => (
                <button
                  data-testid={`review-filter-status-${tab.id}-btn`}
                  key={tab.id}
                  onClick={() => setFilterStatus(tab.id as typeof filterStatus)}
                  className={`px-2.5 py-1.5 rounded-md text-xs font-semibold transition-all ${
                    filterStatus === tab.id
                      ? 'bg-white text-slate-800 shadow-sm'
                      : 'text-slate-600 hover:text-slate-900'
                  }`}
                >
                  {tab.label}
                </button>
              ))}
            </div>

            <select
              data-testid="review-filter-bloom-select"
              value={filterBloom}
              onChange={(e) => setFilterBloom(e.target.value as typeof filterBloom)}
              className="px-3 py-1.5 rounded-lg border border-slate-200 text-xs font-semibold text-slate-700 bg-white focus:outline-none focus:border-amber-500"
            >
              <option value="all">Tất cả mức Bloom</option>
              {BLOOM_ORDER.map((lvl) => (
                <option key={lvl} value={lvl}>
                  {BLOOM_STYLE[lvl].label} ({BLOOM_STYLE[lvl].en})
                </option>
              ))}
            </select>

            {partitionedAll.hasMixedParts && (
              <div className="flex flex-wrap items-center bg-teal-50/70 p-1 rounded-lg border border-teal-200">
                {[
                  { id: 'all', label: `Cả 2 phần (${questions.length})` },
                  { id: 'omr', label: `Phần I: OMR (${partitionedAll.omrQuestions.length})` },
                  { id: 'written', label: `Phần II: Tự luận/Giấy (${partitionedAll.writtenQuestions.length})` },
                ].map((pt) => (
                  <button
                    data-testid={`review-filter-part-${pt.id}-btn`}
                    key={pt.id}
                    type="button"
                    onClick={() => setFilterPart(pt.id as 'all' | 'omr' | 'written')}
                    className={`px-2.5 py-1 rounded-md text-xs font-bold transition-all cursor-pointer ${
                      filterPart === pt.id
                        ? 'bg-white text-[#006d70] shadow-xs'
                        : 'text-slate-600 hover:text-slate-900'
                    }`}
                  >
                    {pt.label}
                  </button>
                ))}
              </div>
            )}
          </div>

          {/* Action Buttons connecting Step 3 -> Step 4 */}
          <div className="flex flex-wrap items-center gap-2">
            {flaggedCount === 0 ? (
              <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-[11px] font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200">
                <ShieldCheck className="w-3.5 h-3.5 text-emerald-600" />
                0 cảnh báo — Có thể sang Bước 4 ngay
              </span>
            ) : (
              <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-[11px] font-semibold bg-amber-50 text-amber-800 border border-amber-200">
                <AlertTriangle className="w-3.5 h-3.5 text-amber-600" />
                {flaggedCount} câu cần rà soát trước khi xuất
              </span>
            )}

            {pendingCount > 0 && (
              <button
                data-testid="review-batch-approve-btn"
                onClick={onBatchApprove}
                className="flex items-center gap-1.5 px-3.5 py-2 bg-emerald-50 hover:bg-emerald-100 text-emerald-800 border border-emerald-200 font-semibold text-xs rounded-lg transition-colors"
              >
                <CheckSquare className="w-3.5 h-3.5 text-emerald-600" />
                Chốt nhanh tất cả ({pendingCount} câu)
              </button>
            )}

            <button
              data-testid="review-proceed-export-btn"
              onClick={handleApproveAllAndProceedToExport}
              className="flex items-center gap-1.5 px-4 py-2 bg-purple-600 hover:bg-purple-700 text-white font-bold text-xs rounded-lg transition-all shadow-sm shadow-purple-600/20"
            >
              <span>Duyệt nhanh &amp; Sang Bước 4 ({approvedCount + pendingCount} câu)</span>
              <ArrowRight className="w-3.5 h-3.5" />
            </button>
          </div>
        </div>
      </div>

      {/* Generation Audit Feedback Banner (Phản hồi tình trạng áp dụng chuyên gia, chỉ đạo, lấy mẫu & AI Critic) */}
      {genAudit && (
        <div
          className={`rounded-xl px-4 py-3 flex flex-wrap items-start justify-between gap-3 text-xs text-slate-700 border ${
            (genAudit.fallbackCount ?? 0) > 0
              ? 'bg-rose-50/80 border-rose-300'
              : (genAudit.criticFlaggedCount ?? 0) > 0
              ? 'bg-amber-50/80 border-amber-200'
              : 'bg-teal-50/70 border-teal-200'
          }`}
        >
          <div className="space-y-1 flex-1 min-w-[240px]">
            <div className="flex flex-wrap items-center gap-2 font-bold text-[#006d70]">
              <Sparkles className="w-4 h-4 text-[#008689] shrink-0" />
              <span>Đối soát kết quả AI:</span>
              <span className="px-2 py-0.5 rounded bg-white border border-teal-200 text-[11px] font-semibold">
                {genAudit.generatedCount}/{genAudit.requestedCount} câu
              </span>
              <span className="px-2 py-0.5 rounded bg-white border border-teal-200 text-[11px] font-semibold">
                Chuyên gia: {genAudit.effectiveDomain || genAudit.domainRequested || 'auto'}
              </span>
              {typeof genAudit.sampledChunksCount === 'number' && genAudit.sampledChunksCount > 0 && (
                <span className="px-2 py-0.5 rounded bg-white border border-slate-200 text-[11px] text-slate-700">
                  {genAudit.samplingMode === 'stratified_uniform' ? 'Phủ đều chương' : 'RAG trọng tâm'}:{' '}
                  {genAudit.sampledChunksCount} đoạn/{genAudit.sampledChaptersCount || 1} chương
                </span>
              )}
              {typeof genAudit.criticPassedCount === 'number' && (
                <span
                  className={`px-2 py-0.5 rounded border text-[11px] font-semibold ${
                    (genAudit.criticFlaggedCount ?? 0) > 0
                      ? 'bg-amber-100 text-amber-800 border-amber-300'
                      : 'bg-emerald-50 text-emerald-700 border-emerald-200'
                  }`}
                >
                  {genAudit.criticEnabled ? 'AI Critic' : 'Kiểm tra công thức'}: {genAudit.criticPassedCount} đạt
                  {(genAudit.criticFlaggedCount ?? 0) > 0 ? ` • ${genAudit.criticFlaggedCount} cần xem` : ''}
                </span>
              )}
              {(genAudit.fallbackCount ?? 0) > 0 && (
                <span className="px-2 py-0.5 rounded bg-rose-600 text-white text-[11px] font-bold">
                  {genAudit.fallbackCount} câu mẫu Fallback
                </span>
              )}
              {genAudit.pedagogicalPromptProvided && (
                <span className="px-2 py-0.5 rounded bg-emerald-50 text-emerald-700 border border-emerald-200 text-[11px] font-semibold">
                  Đã áp dụng chỉ đạo sư phạm riêng
                </span>
              )}
              <span className="px-2 py-0.5 rounded bg-white border border-slate-200 text-[11px] text-slate-600">
                Hình gắn kèm: {genAudit.imagesUsedCount ?? 0}/{genAudit.availableImagesCount ?? 0} hình
              </span>
            </div>
            {genAudit.notices && genAudit.notices.length > 0 && (
              <ul className="text-[11px] text-rose-800 list-disc pl-5 space-y-0.5 font-medium">
                {genAudit.notices.map((n, i) => (
                  <li key={i}>{n}</li>
                ))}
              </ul>
            )}
            {genAudit.requestedCount > questions.length && onLoadQuestions && (
              <div className="pt-1">
                <button
                  data-testid="review-generate-missing-btn"
                  type="button"
                  disabled={isGeneratingMissing}
                  onClick={handleGenerateMissingQuestions}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#008689] hover:bg-[#006f72] disabled:opacity-60 text-white text-[11px] font-bold shadow-xs cursor-pointer transition-colors"
                >
                  <Sparkles className="w-3.5 h-3.5" />
                  {isGeneratingMissing
                    ? `Đang sinh bổ sung ${genAudit.requestedCount - questions.length} câu...`
                    : `Sinh bổ sung ${genAudit.requestedCount - questions.length} câu còn thiếu`}
                </button>
              </div>
            )}
          </div>
          <button
            data-testid="review-audit-dismiss-btn"
            type="button"
            onClick={() => {
              setGenAudit(null);
              try {
                sessionStorage.removeItem('quizgen_last_gen_audit');
              } catch {}
            }}
            className="p-1 text-slate-400 hover:text-slate-700 rounded-lg hover:bg-white/70 cursor-pointer"
            title="Ẩn báo cáo đối soát"
          >
            <X className="w-4 h-4" />
          </button>
        </div>
      )}

      {/* Main Split-View Workspace (Hỗ trợ phóng rộng 2 nửa Fullscreen 100vw × 100vh đè hoàn toàn Topbar & Sidebar) */}
      <div
        className={
          isFullscreenSplit
            ? 'fixed inset-0 z-[48] w-screen h-screen bg-slate-100 p-2.5 sm:p-3 grid grid-cols-1 lg:grid-cols-12 gap-3 items-stretch overflow-hidden'
            : 'grid grid-cols-1 lg:grid-cols-12 gap-5 items-start'
        }
      >
        {/* Left List (Ẩn bớt trên màn hình lớn khi bật chế độ đọc song song 50/50 để rộng chỗ đọc giáo trình) */}
        <div
          className={`${
            isFullscreenSplit
              ? 'hidden'
              : isDocSplitExpanded
              ? 'lg:hidden'
              : 'lg:col-span-3'
          } bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden`}
        >
          <div className="p-3.5 border-b border-slate-200 bg-slate-50 flex items-center justify-between">
            <span className="text-xs font-bold text-slate-600 uppercase tracking-wider">
              Danh sách câu hỏi ({filteredQuestions.length})
            </span>
          </div>
          <div className="divide-y divide-slate-100 max-h-56 sm:max-h-72 lg:max-h-[600px] overflow-y-auto">
            {filteredQuestions.map((q, idx) => {
              const isSelected = activeQuestion?.id === q.id;
              const bloomCfg = BLOOM_STYLE[q.bloomLevel];
              const badge = getStatusBadge(q.status);
              const qMode = resolveQuestionAnswerMode(q);
              const modeMeta = getAnswerModeMeta(qMode);
              return (
                <button
                  data-testid={`review-list-item-${q.id}-btn`}
                  data-question-id={q.id}
                  key={q.id}
                  onClick={() => setSelectedId(q.id)}
                  className={`w-full text-left p-3.5 transition-colors flex items-start gap-2.5 ${
                    isSelected
                      ? 'bg-[#e6f4f4]/60 border-l-4 border-l-[#008689]'
                      : 'hover:bg-slate-50'
                  }`}
                >
                  <div className="mt-0.5">{badge.icon}</div>
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center justify-between gap-1 flex-wrap">
                      <div className="flex items-center gap-1.5">
                        <span className="text-xs font-bold text-slate-700">Câu {idx + 1}</span>
                        <span className={`text-[9px] font-bold px-1.5 py-0.2 rounded border ${modeMeta.badgeClass}`}>
                          {modeMeta.badgeLabel}
                        </span>
                        {(q.isFallback || q.criticStatus === 'fallback_warning') ? (
                          <span className="text-[9px] font-bold px-1.5 py-0.5 rounded bg-rose-600 text-white">
                            FALLBACK
                          </span>
                        ) : q.needsReview ? (
                          <span className="text-[9px] font-bold px-1.5 py-0.5 rounded bg-amber-100 text-amber-800 border border-amber-300">
                            Cần xem
                          </span>
                        ) : null}
                      </div>
                      <span
                        className={`text-[10px] font-semibold px-1.5 py-0.5 rounded border ${bloomCfg.bg} ${bloomCfg.color} ${bloomCfg.border}`}
                      >
                        {q.bloomLevel}
                      </span>
                    </div>
                    <div className="text-xs text-slate-600 line-clamp-2 mt-1">
                      <MathRenderer content={q.question} inline />
                    </div>
                  </div>
                </button>
              );
            })}
          </div>
        </div>

        {/* Center Question Inspector & Editor */}
        {activeQuestion && (
          <div
            className={`${
              isFullscreenSplit
                ? 'lg:col-span-6 h-full max-h-full overflow-y-auto'
                : isDocSplitExpanded
                ? 'lg:col-span-5 lg:sticky lg:top-4 lg:max-h-[calc(100vh-115px)] lg:overflow-y-auto'
                : 'lg:col-span-5'
            } bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-5`}
          >
            {(isDocSplitExpanded || isFullscreenSplit) && filteredQuestions.length > 0 && (() => {
              const curIdx = Math.max(0, filteredQuestions.findIndex((q) => q.id === activeQuestion.id));
              return (
                <div className="flex items-center justify-between gap-2 px-3 py-2 rounded-xl bg-teal-50/70 border border-teal-200 text-xs">
                  <button
                    data-testid="review-split-prev-q-btn"
                    type="button"
                    disabled={curIdx <= 0}
                    onClick={() => setSelectedId(filteredQuestions[Math.max(0, curIdx - 1)].id)}
                    className="px-2.5 py-1 rounded-lg bg-white border border-slate-200 font-bold text-slate-700 hover:bg-slate-50 disabled:opacity-40 cursor-pointer shrink-0"
                  >
                    ← Câu trước
                  </button>
                  <select
                    data-testid="review-split-jump-q-select"
                    value={activeQuestion.id}
                    onChange={(e) => setSelectedId(e.target.value)}
                    className="px-2.5 py-1 rounded-lg bg-white border border-teal-200 font-bold text-[#008689] text-xs focus:outline-none focus:border-[#008689] cursor-pointer max-w-[210px] truncate"
                    title="Chọn câu hỏi cần đối chiếu"
                  >
                    {filteredQuestions.map((fq, fIdx) => (
                      <option key={fq.id} value={fq.id}>
                        Câu {fIdx + 1} / {filteredQuestions.length} ({fq.bloomLevel})
                      </option>
                    ))}
                  </select>
                  <button
                    data-testid="review-split-next-q-btn"
                    type="button"
                    disabled={curIdx >= filteredQuestions.length - 1}
                    onClick={() => setSelectedId(filteredQuestions[Math.min(filteredQuestions.length - 1, curIdx + 1)].id)}
                    className="px-2.5 py-1 rounded-lg bg-white border border-slate-200 font-bold text-slate-700 hover:bg-slate-50 disabled:opacity-40 cursor-pointer shrink-0"
                  >
                    Câu sau →
                  </button>
                </div>
              );
            })()}
            <div className="flex items-center justify-between border-b border-slate-100 pb-3.5 gap-2 flex-wrap">
              <div className="flex items-center gap-2 flex-wrap">
                <span
                  className={`text-xs font-semibold px-2.5 py-0.5 rounded border ${
                    BLOOM_STYLE[activeQuestion.bloomLevel].bg
                  } ${BLOOM_STYLE[activeQuestion.bloomLevel].color} ${
                    BLOOM_STYLE[activeQuestion.bloomLevel].border
                  }`}
                >
                  {BLOOM_STYLE[activeQuestion.bloomLevel].label} (
                  {BLOOM_STYLE[activeQuestion.bloomLevel].en})
                </span>
                <span
                  className={`text-xs font-semibold px-2.5 py-0.5 rounded border ${
                    getStatusBadge(activeQuestion.status).className
                  }`}
                >
                  {getStatusBadge(activeQuestion.status).label}
                </span>
                {(activeQuestion.hasFormula || activeQuestion.question.includes('$')) && (
                  <span className="text-xs font-semibold px-2 py-0.5 rounded border bg-slate-100 text-slate-700 border-slate-300">
                    Toán - Lý (LaTeX)
                  </span>
                )}
                {activeQuestion.hasImage && (
                  <span className="text-xs font-semibold px-2 py-0.5 rounded border bg-slate-100 text-slate-700 border-slate-300">
                    Sơ đồ minh họa
                  </span>
                )}
                <div className="flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-emerald-50 text-emerald-700 border border-emerald-200 text-[11px] font-medium shadow-2xs">
                  <span className="w-1.5 h-1.5 rounded-full bg-emerald-500 animate-pulse" />
                  <span>Tự động lưu nháp</span>
                </div>
              </div>

              <div className="flex items-center gap-1.5">
                {!isEditing ? (
                  <>
                    <button
                      data-testid="review-editor-edit-btn"
                      onClick={() => setIsEditing(true)}
                      className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold text-slate-700 hover:text-slate-900 bg-white hover:bg-slate-50 border border-slate-300 shadow-2xs transition-colors"
                    >
                      <Edit3 className="w-3.5 h-3.5 text-slate-600" />
                      Chỉnh sửa câu hỏi (E)
                    </button>
                    <button
                      data-testid="review-editor-cycle-bloom-btn"
                      onClick={handleQuickBloomCycle}
                      className="flex items-center gap-1 px-2.5 py-1.5 rounded-lg text-xs font-semibold text-[#008689] bg-[#e6f4f4] hover:bg-[#d5ecec] transition-colors"
                    >
                      <Sparkles className="w-3.5 h-3.5" />
                      Đổi Bloom
                    </button>
                  </>
                ) : (
                  <button
                    data-testid="review-editor-save-btn"
                    onClick={handleSaveEdit}
                    className="flex items-center gap-1 px-3 py-1 rounded-lg text-xs font-semibold bg-[#008689] text-white hover:bg-[#006f72]"
                  >
                    <Save className="w-3.5 h-3.5" />
                    Lưu thay đổi
                  </button>
                )}
              </div>
            </div>

            {(activeQuestion.isFallback || activeQuestion.needsReview || activeQuestion.criticNote) && (
              <div
                className={`rounded-xl px-3.5 py-2.5 border text-xs flex items-start gap-2.5 ${
                  activeQuestion.isFallback || activeQuestion.criticStatus === 'fallback_warning'
                    ? 'bg-rose-50 border-rose-300 text-rose-900'
                    : 'bg-amber-50 border-amber-300 text-amber-900'
                }`}
              >
                <AlertTriangle
                  className={`w-4 h-4 shrink-0 mt-0.5 ${
                    activeQuestion.isFallback ? 'text-rose-600' : 'text-amber-600'
                  }`}
                />
                <div className="space-y-0.5 flex-1">
                  <div className="font-bold">
                    {activeQuestion.isFallback
                      ? 'CẢNH BÁO ĐỎ: Câu hỏi dùng mẫu dự phòng (AI lỗi phần này)'
                      : 'Cần rà soát lại (AI Critic / Bộ kiểm tra công thức)'}
                  </div>
                  <p className="text-[11px] leading-relaxed">
                    {activeQuestion.criticNote ||
                      'Vui lòng kiểm tra lại đáp án, công thức và nội dung câu hỏi trước khi đưa vào đề thi.'}
                  </p>
                </div>
              </div>
            )}

            {/* Question Stem */}
            <div>
              <div className="mb-2 flex items-center gap-2 flex-wrap">
                {activeQuestion.sectionTitle && (
                  <div className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-purple-50 border border-purple-200 text-[11px] font-bold text-purple-800">
                    <Layers className="w-3.5 h-3.5 text-purple-600" />
                    <span>{activeQuestion.sectionTitle}</span>
                  </div>
                )}
                <span className={`inline-flex items-center px-2 py-1 rounded-lg border text-[11px] font-bold ${getAnswerModeMeta(resolveQuestionAnswerMode(activeQuestion)).badgeClass}`}>
                  {getQuestionTypeDisplayLabel(activeQuestion)}
                </span>
              </div>

              <PassageReviewBanner
                question={activeQuestion}
                isEditing={isEditing}
                editPassageTitle={editPassageTitle}
                editPassageContent={editPassageContent}
                onChangePassageTitle={setEditPassageTitle}
                onChangePassageContent={setEditPassageContent}
              />

              <div className="flex items-center justify-between mb-1.5">
                <label className="block text-[11px] font-bold text-slate-400 uppercase">
                  Nội dung câu hỏi — {activeQuestion.chapter}
                </label>
                {isEditing && (
                  <span className="text-[11px] text-indigo-600 font-medium">
                    Đang chọn ô: <strong className="font-bold">{activeFocusedField === 'stem' ? 'Câu hỏi' : activeFocusedField === 'explanation' ? 'Giải thích' : `Đáp án`}</strong>
                  </span>
                )}
              </div>

              {isEditing && (
                <div className="mb-2">
                  <LatexFormulaToolbar onInsert={handleInsertFormula} />
                </div>
              )}

              {isEditing ? (
                <div className="space-y-2">
                  <textarea
                    data-testid="review-editor-stem-textarea"
                    rows={3}
                    value={editStem}
                    onFocus={() => setActiveFocusedField('stem')}
                    onChange={(e) => setEditStem(e.target.value)}
                    className="w-full p-3 rounded-lg border border-slate-300 text-sm text-slate-800 focus:outline-none focus:border-[#008689]"
                    placeholder="Nhập nội dung câu hỏi (sử dụng $...$ cho công thức toán)..."
                  />

                  {/* Live KaTeX Preview for Question Stem */}
                  {(editStem.includes('$') || editStem.includes('\\')) && (
                    <div className="px-3 py-1.5 rounded-lg bg-slate-50 border border-slate-200 text-xs text-slate-800 flex items-start gap-2">
                      <span className="text-[10px] font-mono uppercase text-slate-400 font-semibold tracking-wider shrink-0 mt-0.5">
                        KaTeX:
                      </span>
                      <div className="flex-1 overflow-x-auto">
                        <MathRenderer content={editStem} inline />
                      </div>
                    </div>
                  )}

                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-xs font-semibold text-slate-600">Loại câu:</span>
                      <select
                        data-testid="review-editor-qtype-select"
                        value={editQuestionType}
                        onChange={(e) => handleSwitchReviewTypeOrMode(e.target.value as QuestionType)}
                        className="px-2 py-1 rounded border border-teal-300 bg-white text-xs font-bold text-[#006d70]"
                      >
                        {QUESTION_TYPE_OPTIONS.map((opt) => (
                          <option key={opt.value} value={opt.value}>
                            {opt.shortLabel}
                          </option>
                        ))}
                      </select>

                      <select
                        data-testid="review-editor-amode-select"
                        value={editAnswerMode}
                        onChange={(e) =>
                          handleSwitchReviewTypeOrMode(editQuestionType, e.target.value as AnswerMode)
                        }
                        className="px-2 py-1 rounded border border-slate-300 bg-white text-xs font-semibold text-slate-700"
                      >
                        {getAvailableAnswerModesForType(editQuestionType).map((m) => (
                          <option key={m} value={m}>
                            {getAnswerModeShortLabel(m)}
                          </option>
                        ))}
                      </select>

                      <span className="text-xs font-semibold text-slate-600">Bloom:</span>
                      <select
                        data-testid="review-editor-bloom-select"
                        value={editBloom}
                        onChange={(e) => setEditBloom(e.target.value as BloomLevel)}
                        className="px-2.5 py-1 rounded border border-slate-300 text-xs font-semibold text-slate-700"
                      >
                        {BLOOM_ORDER.map((lvl) => (
                          <option key={lvl} value={lvl}>
                            {BLOOM_STYLE[lvl].label} ({BLOOM_STYLE[lvl].en})
                          </option>
                        ))}
                      </select>

                      <span className="text-xs font-semibold text-slate-600">Điểm:</span>
                      <input
                        data-testid="review-editor-points-input"
                        type="number"
                        step="0.25"
                        min={0}
                        placeholder="0"
                        value={editPoints}
                        onChange={(e) => setEditPoints(e.target.value)}
                        className="w-16 px-2 py-1 rounded border border-slate-300 bg-white text-xs font-bold text-slate-700"
                      />
                    </div>

                    {/* Compact Media Attachment Trigger */}
                    {!editImageUrl && (
                      <div className="relative inline-block" ref={attachPopoverRef}>
                        <button
                          data-testid="review-editor-attach-toggle-btn"
                          type="button"
                          onClick={() => setIsAttachPopoverOpen(!isAttachPopoverOpen)}
                          className="flex items-center gap-1.5 text-xs font-medium text-slate-700 hover:text-slate-900 bg-white hover:bg-slate-50 px-2.5 py-1.5 rounded-lg border border-slate-200 shadow-2xs transition-colors"
                        >
                          <Plus className="w-3.5 h-3.5 text-slate-500" />
                          <span>Đính kèm sơ đồ / ảnh</span>
                        </button>

                        {isAttachPopoverOpen && (
                          <div className="absolute right-0 mt-1.5 w-60 bg-white rounded-xl shadow-xl border border-slate-200 py-1 z-30 text-xs animate-in fade-in slide-in-from-top-1">
                            <button
                              data-testid="review-editor-diagram-studio-btn"
                              type="button"
                              onClick={() => {
                                setIsDiagramStudioOpen(true);
                                setIsAttachPopoverOpen(false);
                              }}
                              className="w-full flex items-center gap-2.5 px-3 py-2 text-slate-700 hover:bg-slate-50 hover:text-[#008689] text-left transition-colors font-medium"
                            >
                              <PenTool className="w-4 h-4 text-slate-500" />
                              <div>
                                <div className="font-semibold text-slate-800">Mở Studio vẽ kỹ thuật</div>
                                <div className="text-[10px] text-slate-400">Draw.io, GeoGebra, Desmos, MolView</div>
                              </div>
                            </button>
                            <button
                              data-testid="review-editor-snipper-btn"
                              type="button"
                              onClick={() => {
                                setIsSnipperOpen(true);
                                setIsAttachPopoverOpen(false);
                              }}
                              className="w-full flex items-center gap-2.5 px-3 py-2 text-slate-700 hover:bg-slate-50 hover:text-[#008689] text-left transition-colors font-medium"
                            >
                              <Scissors className="w-4 h-4 text-slate-500" />
                              <div>
                                <div className="font-semibold text-slate-800">Cắt hình từ giáo trình</div>
                                <div className="text-[10px] text-slate-400">Trích xuất trực tiếp từ trang sách</div>
                              </div>
                            </button>
                            <label className="w-full flex items-center gap-2.5 px-3 py-2 text-slate-700 hover:bg-slate-50 hover:text-slate-900 text-left cursor-pointer transition-colors font-medium">
                              <Upload className="w-4 h-4 text-slate-500" />
                              <div>
                                <div className="font-semibold text-slate-800">Tải file ảnh từ máy</div>
                                <div className="text-[10px] text-slate-400">PNG, JPG, SVG, WebP</div>
                              </div>
                              <input
                                data-testid="review-editor-upload-image-input"
                                type="file"
                                accept="image/*"
                                className="hidden"
                                onChange={async (e) => {
                                  const file = e.target.files?.[0];
                                  if (file) {
                                    setIsAttachPopoverOpen(false);
                                    try {
                                      const uploadRes = await runCommand('exam.review', {
                                        action: 'upload_image',
                                        file,
                                        skipVisual: true,
                                        skipNavigate: true,
                                        silentSync: true,
                                      });
                                      if (uploadRes.ok && uploadRes.data?.imageUrl) {
                                        setEditImageUrl(uploadRes.data.imageUrl);
                                        setEditHasImage(true);
                                        return;
                                      }
                                    } catch (err) {
                                      console.warn('Lỗi tải ảnh server, dùng Data URL', err);
                                    }
                                    const reader = new FileReader();
                                    reader.onload = () => {
                                      setEditImageUrl(reader.result as string);
                                      setEditHasImage(true);
                                    };
                                    reader.readAsDataURL(file);
                                  }
                                }}
                              />
                            </label>
                            <button
                              data-testid="review-editor-url-btn"
                              type="button"
                              onClick={() => {
                                setShowUrlInput(true);
                                setIsAttachPopoverOpen(false);
                              }}
                              className="w-full flex items-center gap-2.5 px-3 py-2 text-slate-700 hover:bg-slate-50 text-left transition-colors font-medium"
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
                    )}
                  </div>

                  {/* Inline URL Input */}
                  {showUrlInput && !editImageUrl && (
                    <div className="flex items-center gap-2 p-2 bg-slate-50 border border-slate-200 rounded-lg text-xs">
                      <input
                        data-testid="review-editor-url-input"
                        type="text"
                        placeholder="Dán URL hình ảnh rồi nhấn Enter..."
                        autoFocus
                        onKeyDown={(e) => {
                          if (e.key === 'Enter' && (e.target as HTMLInputElement).value) {
                            setEditImageUrl((e.target as HTMLInputElement).value);
                            setEditHasImage(true);
                            setShowUrlInput(false);
                          } else if (e.key === 'Escape') {
                            setShowUrlInput(false);
                          }
                        }}
                        className="flex-1 px-2.5 py-1 rounded border border-slate-300 text-xs focus:outline-none focus:border-[#008689] bg-white"
                      />
                      <button
                        data-testid="review-editor-url-close-btn"
                        type="button"
                        onClick={() => setShowUrlInput(false)}
                        className="text-slate-400 hover:text-slate-600 px-1 text-xs"
                      >
                        <X className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  )}

                  {/* Compact Media Card when image is attached */}
                  {editImageUrl && (
                    <div className="flex items-center gap-3 p-2 bg-slate-50 border border-slate-200 rounded-lg text-xs">
                      <div className="relative group shrink-0 w-20 h-16 rounded overflow-hidden border border-slate-200 bg-white flex items-center justify-center">
                        <img
                          src={resolveImageUrl(editImageUrl)}
                          alt="Minh họa"
                          className="w-full h-full object-contain p-0.5"
                        />
                        <button
                          data-testid="review-editor-preview-zoom-btn"
                          type="button"
                          onClick={() => setLightboxData({ isOpen: true, url: resolveImageUrl(editImageUrl), caption: editImageCaption })}
                          className="absolute inset-0 bg-black/35 hover:bg-black/50 opacity-85 hover:opacity-100 focus:opacity-100 flex items-center justify-center text-white transition-opacity text-[10px] font-medium cursor-pointer"
                        >
                          Phóng to
                        </button>
                      </div>

                      <div className="flex-1 min-w-0 space-y-1">
                        <div className="flex items-center justify-between gap-2">
                          <span className="text-[11px] font-semibold text-slate-700">Sơ đồ đính kèm:</span>
                          <div className="flex items-center gap-1.5">
                            <button
                              data-testid="review-editor-edit-diagram-btn"
                              type="button"
                              onClick={() => setIsDiagramStudioOpen(true)}
                              className="px-2 py-0.5 rounded text-[11px] font-medium text-slate-700 bg-white hover:bg-slate-100 border border-slate-200 transition-colors flex items-center gap-1"
                            >
                              <PenTool className="w-3 h-3 text-slate-500" />
                              <span>Sửa trong Studio</span>
                            </button>
                            <label
                              data-testid="review-editor-change-image-label"
                              className="px-2 py-0.5 rounded text-[11px] font-medium text-slate-700 bg-white hover:bg-slate-100 border border-slate-200 cursor-pointer transition-colors flex items-center gap-1"
                            >
                              <Upload className="w-3 h-3 text-slate-500" />
                              <span>Đổi ảnh</span>
                              <input
                                data-testid="review-editor-change-image-input"
                                type="file"
                                accept="image/*"
                                className="hidden"
                                onChange={async (e) => {
                                  const file = e.target.files?.[0];
                                  if (file) {
                                    try {
                                      const uploadRes = await runCommand('exam.review', {
                                        action: 'upload_image',
                                        file,
                                        skipVisual: true,
                                        skipNavigate: true,
                                        silentSync: true,
                                      });
                                      if (uploadRes.ok && uploadRes.data?.imageUrl) {
                                        setEditImageUrl(uploadRes.data.imageUrl);
                                        return;
                                      }
                                    } catch (err) {
                                      console.warn('Lỗi tải ảnh server, dùng Data URL', err);
                                    }
                                    const reader = new FileReader();
                                    reader.onload = () => {
                                      setEditImageUrl(reader.result as string);
                                    };
                                    reader.readAsDataURL(file);
                                  }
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
                              }}
                              className="px-1.5 py-0.5 rounded text-[11px] font-medium text-rose-600 hover:bg-rose-50 border border-rose-200 transition-colors flex items-center gap-1"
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
                          className="w-full px-2.5 py-1 text-xs rounded border border-slate-200 bg-white focus:outline-none focus:border-[#008689] text-slate-700 placeholder-slate-400"
                        />
                      </div>
                    </div>
                  )}
                </div>
              ) : (
                <div className="text-sm font-semibold text-slate-800 leading-relaxed space-y-3">
                  <div>
                    <MathRenderer content={activeQuestion.question} />
                  </div>
                  {Boolean(activeQuestion.imageUrl || (activeQuestion as any).image_url) && (
                    <div className="p-3 bg-slate-50/70 border border-slate-200 rounded-lg shadow-2xs relative">
                      {imgErrorMap[activeQuestion.id] ? (
                        <div className="py-3 px-4 bg-amber-50/90 border border-amber-200 rounded-xl text-center space-y-2">
                          <p className="text-xs text-amber-800 font-semibold">
                            Hình ảnh của câu hỏi này không tồn tại hoặc bị lỗi liên kết
                          </p>
                          <div className="flex flex-wrap items-center justify-center gap-2">
                            <button
                              data-testid="review-editor-error-upload-btn"
                              type="button"
                              onClick={() => {
                                setIsEditing(true);
                                setEditHasImage(true);
                              }}
                              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-white text-xs font-semibold shadow-xs transition-colors"
                            >
                              <Upload className="w-3.5 h-3.5" />
                              <span>Tải ảnh từ máy</span>
                            </button>
                            <button
                              data-testid="review-editor-error-studio-btn"
                              type="button"
                              onClick={() => {
                                setIsEditing(true);
                                setEditHasImage(true);
                                setIsDiagramStudioOpen(true);
                              }}
                              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#008689] hover:bg-[#006f72] text-white text-xs font-semibold shadow-xs transition-colors"
                            >
                              <PenTool className="w-3.5 h-3.5" />
                              <span>Vẽ hình trong Studio</span>
                            </button>
                            <button
                              data-testid="review-editor-error-remove-btn"
                              type="button"
                              onClick={() => {
                                onUpdateQuestion({
                                  ...activeQuestion,
                                  hasImage: false,
                                  imageUrl: undefined,
                                  imageCaption: undefined,
                                });
                                setImgErrorMap((prev) => ({ ...prev, [activeQuestion.id]: false }));
                              }}
                              className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg bg-rose-50 hover:bg-rose-100 text-rose-700 border border-rose-200 text-xs font-semibold transition-colors"
                            >
                              <Trash2 className="w-3.5 h-3.5" />
                              <span>Gỡ liên kết ảnh</span>
                            </button>
                          </div>
                        </div>
                      ) : (
                        <InteractiveExamImage
                          src={resolveImageUrl(activeQuestion.imageUrl || (activeQuestion as any).image_url) || activeQuestion.imageUrl || (activeQuestion as any).image_url}
                          alt={activeQuestion.imageCaption || 'Sơ đồ câu hỏi'}
                          caption={activeQuestion.imageCaption}
                          widthPct={activeQuestion.imageWidthPct || 60}
                          align={activeQuestion.imageAlign || 'center'}
                          offsetPct={activeQuestion.imageOffsetPct}
                          editable={true}
                          testIdPrefix="review-editor-img"
                          imgTestId="review-editor-image-zoom-img"
                          onChangeLayout={(layout) =>
                            onUpdateQuestion({ ...activeQuestion, ...layout })
                          }
                          onZoom={() =>
                            setLightboxData({
                              isOpen: true,
                              url: resolveImageUrl(activeQuestion.imageUrl) || activeQuestion.imageUrl!,
                              caption: activeQuestion.imageCaption,
                            })
                          }
                          onImageError={() =>
                            setImgErrorMap((prev) => ({ ...prev, [activeQuestion.id]: true }))
                          }
                        />
                      )}
                    </div>
                  )}
                </div>
              )}
            </div>

            {isEditing && (
              <div className="flex items-center gap-2">
                <span className="text-xs font-semibold text-slate-600 shrink-0">Thuộc Phần:</span>
                <input
                  data-testid="review-editor-section-input"
                  type="text"
                  value={editSectionTitle}
                  onChange={(e) => setEditSectionTitle(e.target.value)}
                  placeholder="Tên Phần chứa câu hỏi này..."
                  className="flex-1 px-2.5 py-1 rounded border border-slate-300 bg-white text-xs font-medium text-slate-700 focus:outline-none focus:border-[#008689]"
                />
              </div>
            )}

            {/* Options or Multi-Type Body */}
            {(() => {
              const effectiveQ = isEditing
                ? {
                    ...activeQuestion,
                    questionType: editQuestionType,
                    answerMode: editAnswerMode,
                    statements: editStatements,
                    options: editOptions,
                  }
                : activeQuestion;
              const activeMode = resolveQuestionAnswerMode(effectiveQ);
              const qType = effectiveQ.questionType || 'SINGLE_CHOICE';
              const showMultiTypeBody =
                (qType === 'TRUE_FALSE_GROUP' && activeMode !== 'MCQ_OMR') ||
                qType === 'MULTIPLE_RESPONSE' ||
                (qType === 'MATCHING' && activeMode !== 'MCQ_OMR') ||
                qType === 'ESSAY' ||
                (qType === 'SHORT_ANSWER' && activeMode !== 'MCQ_OMR') ||
                (qType === 'GROUP_PASSAGE' && activeMode === 'WRITTEN');
              const showAbcdOptionsBody =
                qType === 'SINGLE_CHOICE' ||
                (activeMode === 'MCQ_OMR' && qType !== 'MULTIPLE_RESPONSE');
              const showWrittenLines =
                qType === 'ESSAY' ||
                (qType === 'MULTIPLE_RESPONSE' && activeMode === 'WRITTEN') ||
                ((qType === 'SHORT_ANSWER' || qType === 'GROUP_PASSAGE') && activeMode === 'WRITTEN');
              const lineCfg = resolveEssayLineConfig({
                ...activeQuestion,
                answerLines:
                  activeQuestion.answerLines !== undefined
                    ? activeQuestion.answerLines
                    : qType === 'ESSAY'
                    ? 3
                    : 1,
              });
              return (
                <>
                  {showMultiTypeBody && (
                    <MultiTypeReviewEditor
                      question={effectiveQ}
                      isEditing={isEditing}
                      editStatements={editStatements}
                      onChangeStatements={setEditStatements}
                      editShortAnswer={editShortAnswer}
                      onChangeShortAnswer={setEditShortAnswer}
                      editCorrectIds={editCorrectIds}
                      onToggleMultiCorrectId={(optId) =>
                        setEditCorrectIds((prev) =>
                          prev.includes(optId)
                            ? prev.length > 1
                              ? prev.filter((id) => id !== optId)
                              : prev
                            : [...prev, optId]
                        )
                      }
                      editOptions={editOptions}
                      onOptionTextChange={handleOptionTextChange}
                      editPassageTitle={editPassageTitle}
                      editPassageContent={editPassageContent}
                      onChangePassageTitle={setEditPassageTitle}
                      onChangePassageContent={setEditPassageContent}
                      editMatchingPairs={editMatchingPairs}
                      onChangeMatchingPairs={setEditMatchingPairs}
                      editSampleAnswer={editSampleAnswer}
                      onChangeSampleAnswer={setEditSampleAnswer}
                      editEssayRubric={editEssayRubric}
                      onChangeEssayRubric={setEditEssayRubric}
                    />
                  )}
                  {showAbcdOptionsBody && (
                    <div className="space-y-2.5">
                      <label className="block text-[11px] font-bold text-slate-400 uppercase">
                        Phương án trả lời {isEditing && '(Bấm vào A/B/C/D để chọn đáp án đúng)'}
                      </label>
                      {(isEditing ? editOptions : activeQuestion.options).map((opt) => {
                        const isCorrect =
                          (isEditing ? editCorrectId : activeQuestion.correctAnswerId) === opt.id;
                        return (
                          <div
                            key={opt.id}
                            className={`p-3 rounded-lg border text-sm flex items-start gap-3 ${
                              isCorrect
                                ? 'bg-emerald-50/60 border-emerald-300 text-emerald-950'
                                : 'bg-slate-50/60 border-slate-200 text-slate-700'
                            }`}
                          >
                            <button
                              data-testid={`review-editor-opt-correct-${opt.id}-btn`}
                              type="button"
                              disabled={!isEditing}
                              onClick={() => setEditCorrectId(opt.id)}
                              className={`w-6 h-6 rounded-md text-xs font-bold flex items-center justify-center shrink-0 mt-0.5 ${
                                isCorrect
                                  ? 'bg-emerald-600 text-white'
                                  : 'bg-white border border-slate-300 text-slate-600'
                              }`}
                            >
                              {opt.label}
                            </button>
                            {isEditing ? (
                              <div className="flex-1 space-y-1">
                                <input
                                  data-testid={`review-editor-opt-text-${opt.id}-input`}
                                  type="text"
                                  value={opt.text}
                                  onFocus={() => setActiveFocusedField(opt.id)}
                                  onChange={(e) => handleOptionTextChange(opt.id, e.target.value)}
                                  className="w-full bg-white px-2.5 py-1 rounded border border-slate-300 text-sm focus:outline-none focus:border-[#008689]"
                                />
                                {(opt.text.includes('$') || opt.text.includes('\\')) && (
                                  <div className="px-2 py-1 rounded bg-slate-50 border border-slate-200 text-xs text-slate-800 flex items-start gap-2">
                                    <span className="text-[10px] font-mono uppercase text-slate-400 font-semibold tracking-wider shrink-0 mt-0.5">
                                      KaTeX:
                                    </span>
                                    <div className="flex-1 overflow-x-auto text-xs">
                                      <MathRenderer content={opt.text} inline />
                                    </div>
                                  </div>
                                )}
                              </div>
                            ) : (
                              <div className="flex-1 leading-relaxed">
                                <MathRenderer
                                  content={formatTrueFalseOptionForLang(opt.text, isQuestionVietnamese(activeQuestion))}
                                />
                              </div>
                            )}
                          </div>
                        );
                      })}
                    </div>
                  )}
                  {showWrittenLines && (
                    <div className="p-3 rounded-xl bg-slate-50 border border-slate-200 space-y-2">
                      <EssayLinesControl
                        questionId={activeQuestion.id}
                        label={qType === 'ESSAY' ? 'Khoảng trống trả lời trên giấy' : 'Số dòng điền câu trả lời'}
                        minLines={qType === 'ESSAY' ? 0 : 1}
                        lines={lineCfg.lines}
                        widthPct={lineCfg.widthPct}
                        spacing={lineCfg.spacing}
                        showSpacing={qType === 'ESSAY'}
                        testIdPrefix="review-lines"
                        onChange={(patch) =>
                          onUpdateQuestion({
                            ...activeQuestion,
                            ...patch,
                          })
                        }
                      />
                      {lineCfg.lines > 0 && (
                        <div className="space-y-1.5 pt-1">
                          {Array.from({ length: Math.min(lineCfg.lines, 8) }).map((_, lIdx) => (
                            <div
                              key={lIdx}
                              style={{ width: `${lineCfg.widthPct}%` }}
                              className={`border-b border-dotted border-slate-400 ${
                                lineCfg.spacing === 'compact'
                                  ? 'h-3'
                                  : lineCfg.spacing === 'wide'
                                  ? 'h-6'
                                  : 'h-4'
                              }`}
                            />
                          ))}
                        </div>
                      )}
                    </div>
                  )}
                </>
              );
            })()}

            {/* Explanation */}
            <div className="p-3.5 rounded-lg bg-slate-50 border border-slate-200">
              <span className="block text-[11px] font-bold text-slate-500 uppercase mb-1">
                Giải thích đáp án & Hướng dẫn chấm
              </span>
              {isEditing ? (
                <div className="space-y-1">
                  <textarea
                    data-testid="review-editor-explanation-textarea"
                    rows={2}
                    value={editExplanation}
                    onFocus={() => setActiveFocusedField('explanation')}
                    onChange={(e) => setEditExplanation(e.target.value)}
                    className="w-full p-2 rounded border border-slate-300 text-xs text-slate-700 bg-white focus:outline-none focus:border-[#008689]"
                  />
                  {(editExplanation.includes('$') || editExplanation.includes('\\')) && (
                    <div className="px-2.5 py-1 rounded bg-slate-100 border border-slate-200 text-xs text-slate-800 flex items-start gap-2">
                      <span className="text-[10px] font-mono uppercase text-slate-400 font-semibold tracking-wider shrink-0 mt-0.5">
                        KaTeX:
                      </span>
                      <div className="flex-1 overflow-x-auto text-xs">
                        <MathRenderer content={editExplanation} inline />
                      </div>
                    </div>
                  )}
                </div>
              ) : (
                <div className="text-xs text-slate-600 leading-relaxed">
                  <MathRenderer content={activeQuestion.explanation} />
                </div>
              )}
            </div>

            {/* Decision Bar */}
            <div className="pt-3 border-t border-slate-100 flex flex-col sm:flex-row items-stretch sm:items-center justify-between gap-2.5 sm:gap-3">
              <button
                data-testid="review-decision-reject-btn"
                onClick={() => handleStatusChange('rejected')}
                className="w-full sm:flex-1 flex items-center justify-center gap-1.5 py-2.5 rounded-lg border border-rose-200 text-rose-600 hover:bg-rose-50 text-xs font-semibold transition-colors"
              >
                <X className="w-4 h-4" />
                Loại câu này (R)
              </button>
              <button
                data-testid="review-decision-approve-btn"
                onClick={() => handleStatusChange('approved')}
                className={`w-full sm:flex-1 flex items-center justify-center gap-1.5 py-2.5 rounded-lg text-white text-xs font-semibold transition-colors ${
                  isLastPendingQuestion
                    ? 'bg-purple-600 hover:bg-purple-700 shadow-sm shadow-purple-600/20'
                    : 'bg-[#008689] hover:bg-[#006f72]'
                }`}
              >
                {isLastPendingQuestion ? (
                  <>
                    <span>Chốt và chuyển sang Bước 4 (A)</span>
                    <ArrowRight className="w-4 h-4" />
                  </>
                ) : (
                  <>
                    <Check className="w-4 h-4" />
                    <span>Chốt câu hỏi vào Đề (A)</span>
                  </>
                )}
              </button>
            </div>
          </div>
        )}

        {/* Right Source Citation Panel & Side-by-Side Reader */}
        {activeQuestion && (
          <div
            className={`${
              isFullscreenSplit
                ? 'lg:col-span-6 h-full max-h-full flex flex-col overflow-hidden p-3.5 gap-2.5'
                : isDocSplitExpanded
                ? 'lg:col-span-7 lg:sticky lg:top-4 lg:max-h-[calc(100vh-115px)] lg:overflow-y-auto p-5 space-y-4'
                : 'lg:col-span-4 p-5 space-y-4'
            } bg-white rounded-xl border border-slate-200 shadow-sm`}
          >
            <div className="flex items-center justify-between gap-2 pb-2.5 border-b border-slate-100 flex-wrap shrink-0">
              <div className="flex items-center gap-2">
                <BookOpen className="w-4 h-4 text-[#008689]" />
                <h3 className="text-sm font-bold text-slate-800">
                  {isFullscreenSplit
                    ? 'Đối chiếu Giáo trình Toàn màn hình (50/50)'
                    : isDocSplitExpanded
                    ? 'Đọc Giáo trình Song song (40/60)'
                    : 'Đối chiếu Giáo trình Gốc'}
                </h3>
                <span className="text-[11px] font-bold text-emerald-700 bg-emerald-50 px-2 py-0.5 rounded-full border border-emerald-200">
                  Khớp {activeQuestion.confidenceScore}%
                </span>
              </div>
              <div className="flex items-center gap-1.5 flex-wrap">
                <button
                  data-testid="review-evidence-fullscreen-split-btn"
                  type="button"
                  onClick={() => {
                    if (isFullscreenSplit) {
                      setIsFullscreenSplit(false);
                    } else {
                      setIsDocSplitExpanded(true);
                      setIsFullscreenSplit(true);
                    }
                  }}
                  className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-bold shadow-xs transition-all cursor-pointer ${
                    isFullscreenSplit
                      ? 'bg-rose-600 hover:bg-rose-700 text-white'
                      : 'bg-teal-50 hover:bg-teal-100 text-[#008689] border border-teal-200'
                  }`}
                  title={
                    isFullscreenSplit
                      ? 'Thu nhỏ thoát chế độ toàn màn hình (Esc)'
                      : 'Chia 2 nửa toàn màn hình (100% không bị Topbar/Sidebar che chắn)'
                  }
                >
                  {isFullscreenSplit ? <Minimize2 className="w-3.5 h-3.5" /> : <Maximize2 className="w-3.5 h-3.5" />}
                  <span>{isFullscreenSplit ? 'Thoát toàn màn (Esc)' : 'Mở rộng 2 nửa toàn màn'}</span>
                </button>
                {!isFullscreenSplit && (
                  <button
                    data-testid="review-evidence-split-toggle-btn"
                    type="button"
                    onClick={() => setIsDocSplitExpanded((prev) => !prev)}
                    className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-bold shadow-xs transition-all cursor-pointer ${
                      isDocSplitExpanded
                        ? 'bg-slate-900 hover:bg-slate-800 text-white'
                        : 'bg-gradient-to-r from-[#008689] to-teal-600 hover:from-[#007073] hover:to-teal-700 text-white'
                    }`}
                    title={isDocSplitExpanded ? 'Thu gọn về bố cục 3 cột mặc định' : 'Mở rộng 40/60 đọc giáo trình gốc rộng rãi ngay bên cạnh câu hỏi'}
                  >
                    {isDocSplitExpanded ? <Minimize2 className="w-3.5 h-3.5" /> : <Columns2 className="w-3.5 h-3.5" />}
                    <span>{isDocSplitExpanded ? 'Thu gọn 3 cột' : 'Mở đọc song song'}</span>
                  </button>
                )}
              </div>
            </div>

            {(isDocSplitExpanded || isFullscreenSplit) && (() => {
              const tName = normalizeVietnameseLegacyFont(activeQuestion.textbookName || '').toLowerCase().trim();
              const resolvedId =
                evidenceCache[activeQuestion.sourceChunkId]?.documentId ||
                activeQuestion.documentId ||
                resolvedDocIdsByName[tName] ||
                '';
              const targetPage = Number(
                evidenceCache[activeQuestion.sourceChunkId]?.pageNumber || activeQuestion.pageNumber || 1
              ) || 1;
              if (!resolvedId) {
                return (
                  <div className="p-4 rounded-xl bg-slate-50 border border-dashed border-slate-300 text-xs text-slate-500 text-center">
                    Không tìm thấy mã tệp gốc của giáo trình này trong kho để hiển thị song song.
                  </div>
                );
              }
              return (
                <InlineSourceDocReader
                  docId={resolvedId}
                  docName={activeQuestion.textbookName || 'Giaotrinh.pdf'}
                  initialPage={targetPage}
                  apiBase={API_BASE}
                  onOpenFullModal={handleOpenSourceDocument}
                  isFullscreen={isFullscreenSplit}
                  onToggleFullscreen={() => {
                    if (isFullscreenSplit) {
                      setIsFullscreenSplit(false);
                    } else {
                      setIsDocSplitExpanded(true);
                      setIsFullscreenSplit(true);
                    }
                  }}
                />
              );
            })()}

            {!isFullscreenSplit && (
              <>
            <div className="p-3.5 rounded-lg bg-slate-50 border border-slate-200 space-y-1.5">
              <div className="flex items-center gap-2 text-xs font-semibold text-slate-700">
                <FileText className="w-3.5 h-3.5 text-[#008689] shrink-0" />
                <span className="truncate">{normalizeVietnameseLegacyFont(activeQuestion.textbookName)}</span>
              </div>
              <p className="text-xs text-slate-500">
                Chương mục:{' '}
                <strong className="text-slate-700">{normalizeVietnameseLegacyFont(activeQuestion.chapter)}</strong>
              </p>
              <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-500">
                <span>
                  Vị trí trích xuất:{' '}
                  <strong className="text-slate-700">
                    {activeQuestion.sourceChunkId &&
                    activeQuestion.sourceChunkId.toLowerCase() !== 'none' &&
                    activeQuestion.sourceChunkId.toLowerCase() !== 'null'
                      ? activeQuestion.sourceChunkId
                      : 'Theo ngữ cảnh giáo trình'}
                  </strong>
                </span>
                {(activeQuestion.pageNumber || evidenceCache[activeQuestion.sourceChunkId]?.pageNumber) && (
                  <span className="px-2 py-0.5 rounded bg-white border border-slate-200 text-[11px] font-bold text-[#008689]">
                    Trang {activeQuestion.pageNumber || evidenceCache[activeQuestion.sourceChunkId]?.pageNumber}
                  </span>
                )}
              </div>
              {!isDocSplitExpanded && (
                <button
                  data-testid="review-evidence-open-doc-btn"
                  type="button"
                  onClick={handleOpenSourceDocument}
                  className="mt-1.5 w-full inline-flex items-center justify-center gap-1.5 px-3 py-1.5 rounded-lg bg-white hover:bg-teal-50 text-[#008689] border border-teal-200 text-xs font-semibold transition-colors cursor-pointer"
                >
                  <ExternalLink className="w-3.5 h-3.5" />
                  <span>
                    Mở cửa sổ xem giáo trình gốc
                    {(activeQuestion.pageNumber || evidenceCache[activeQuestion.sourceChunkId]?.pageNumber)
                      ? ` (Trang ${activeQuestion.pageNumber || evidenceCache[activeQuestion.sourceChunkId]?.pageNumber})`
                      : ''}
                  </span>
                </button>
              )}
            </div>

            <div>
              <span className="block text-[11px] font-bold text-slate-400 uppercase mb-2">
                Minh chứng nguyên văn trong sách
              </span>
              {(() => {
                const rawEv =
                  activeQuestion.sourceEvidence ||
                  evidenceCache[activeQuestion.sourceChunkId]?.text ||
                  '';
                const cleanEv = rawEv ? cleanExtractedChunkPreview(rawEv) : '';
                if (evidenceLoading && !cleanEv) {
                  return (
                    <div className="p-4 rounded-lg bg-slate-50 border border-slate-200 text-xs text-slate-500 italic">
                      Đang truy xuất trích đoạn gốc từ giáo trình...
                    </div>
                  );
                }
                if (!cleanEv) {
                  return (
                    <div className="p-4 rounded-lg bg-slate-50 border border-dashed border-slate-300 text-xs text-slate-500 leading-relaxed">
                      Đoạn trích nguyên văn chưa được đính kèm trong bản lưu cũ. Thầy/cô có thể bấm nút{' '}
                      <strong>&ldquo;Mở đọc song song&rdquo;</strong> ở trên để đối chiếu trực tiếp tại trang sách tương ứng.
                    </div>
                  );
                }
                return (
                  <blockquote className="p-4 rounded-lg bg-[#e6f4f4]/50 border-l-4 border-[#008689] text-xs text-slate-700 leading-relaxed max-h-80 overflow-y-auto">
                    <MathRenderer content={cleanEv} />
                  </blockquote>
                );
              })()}
            </div>
              </>
            )}
          </div>
        )}
      </div>

      {/* Image Lightbox Modal */}
      <ImageLightboxModal
        isOpen={lightboxData.isOpen}
        imageUrl={lightboxData.url}
        imageCaption={lightboxData.caption}
        onClose={() => setLightboxData({ isOpen: false, url: '', caption: '' })}
      />

      {/* Multimodal Diagram Studio Modal */}
      <DiagramStudioModal
        isOpen={isDiagramStudioOpen}
        onClose={() => setIsDiagramStudioOpen(false)}
        initialCaption={editImageCaption || activeQuestion?.imageCaption}
        initialImageUrl={editImageUrl || activeQuestion?.imageUrl}
        onApplyImage={(imgUrl, cap) => {
          setEditImageUrl(imgUrl);
          setEditHasImage(true);
          if (cap) setEditImageCaption(cap);
          if (activeQuestion) {
            setImgErrorMap((prev) => ({ ...prev, [activeQuestion.id]: false }));
            if (!isEditing) {
              onUpdateQuestion({
                ...activeQuestion,
                hasImage: true,
                imageUrl: imgUrl,
                imageCaption: cap || activeQuestion.imageCaption,
              });
            }
          }
        }}
      />

      {/* Textbook Snipping Tool Modal */}
      <TextbookSnipperModal
        isOpen={isSnipperOpen}
        onClose={() => setIsSnipperOpen(false)}
        textbookName={activeQuestion?.textbookName}
        initialCaption={editImageCaption || activeQuestion?.imageCaption}
        onApplyImage={(imgUrl, cap) => {
          setEditImageUrl(imgUrl);
          setEditHasImage(true);
          if (cap) setEditImageCaption(cap);
          if (activeQuestion) {
            setImgErrorMap((prev) => ({ ...prev, [activeQuestion.id]: false }));
            if (!isEditing) {
              onUpdateQuestion({
                ...activeQuestion,
                hasImage: true,
                imageUrl: imgUrl,
                imageCaption: cap || activeQuestion.imageCaption,
              });
            }
          }
        }}
      />

      {/* Original Textbook Viewer Modal (Jump directly to cited page) */}
      <DocumentPreviewModal
        isOpen={docPreviewModal.isOpen}
        fileUrl={docPreviewModal.fileUrl}
        fileName={docPreviewModal.fileName}
        initialOpenLive={true}
        initialPage={docPreviewModal.initialPage}
        onClose={() => setDocPreviewModal({ isOpen: false, fileUrl: '', fileName: '' })}
        onDownload={async () => {
          if (!docPreviewModal.fileUrl) return;
          try {
            const downloadUrl = docPreviewModal.fileUrl.replace('/stream', '/download');
            const res = await apiClient.fetch(downloadUrl);
            if (!res.ok) throw new Error(`HTTP ${res.status}`);
            const blob = await res.blob();
            const objUrl = URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.href = objUrl;
            a.download = docPreviewModal.fileName || 'document.pdf';
            document.body.appendChild(a);
            a.click();
            a.remove();
            setTimeout(() => URL.revokeObjectURL(objUrl), 1500);
          } catch {
            onShowToast('error', 'Không tải được tệp', 'Vui lòng thử tải lại hoặc kiểm tra kết nối.');
          }
        }}
      />

      {showApproveAllModal && (
        <div
          data-testid="review-approve-all-modal"
          className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-xs"
        >
          <div className="bg-white rounded-2xl shadow-2xl border border-slate-200 max-w-md w-full p-5 space-y-4">
            <div className="flex items-start gap-3">
              <div className="w-10 h-10 rounded-xl bg-amber-100 text-amber-600 flex items-center justify-center shrink-0">
                <AlertTriangle className="w-5 h-5" />
              </div>
              <div className="space-y-1">
                <h3 className="text-sm font-bold text-slate-900">
                  Còn {flaggedCount} câu hỏi có cảnh báo cần rà soát
                </h3>
                <p className="text-xs text-slate-600 leading-relaxed">
                  Thầy/Cô có chắc chắn muốn chốt toàn bộ {pendingCount} câu chờ duyệt (tổng hợp lệ {approvedCount + pendingCount} câu, loại bỏ {rejectedCount} câu) và chuyển sang Bước 4 không?
                </p>
              </div>
            </div>
            <div className="flex items-center justify-end gap-2 pt-2 border-t border-slate-100">
              <button
                type="button"
                data-testid="review-approve-all-cancel-btn"
                onClick={() => setShowApproveAllModal(false)}
                className="px-3.5 py-2 rounded-xl text-xs font-semibold text-slate-600 bg-slate-100 hover:bg-slate-200 transition-colors cursor-pointer"
              >
                Quay lại rà soát
              </button>
              <button
                type="button"
                data-testid="review-approve-all-confirm-btn"
                onClick={() => { void executeApproveAllAndProceed(); }}
                className="px-4 py-2 rounded-xl text-xs font-bold text-white bg-purple-600 hover:bg-purple-700 transition-colors shadow-xs cursor-pointer"
              >
                Vẫn chốt &amp; Sang Bước 4
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
