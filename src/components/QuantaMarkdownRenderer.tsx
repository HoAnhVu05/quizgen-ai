import React, { useMemo } from 'react';
import { ExternalLink, Sparkles } from 'lucide-react';
import { ScreenId } from '../types';
import { QuantaMetricCard, QuantaWorkflowStepCard } from './copilot/QuantaLiveCard';
import { parseMarkdownBlocks } from './copilot/cards/markdownParserUtils';
import { SupportTicketCard } from './copilot/cards/SupportTicketCard';
import { ExamBlueprintCard } from './copilot/cards/ExamBlueprintCard';
import { QuestionPatchCard } from './copilot/cards/QuestionPatchCard';
import { ExamImportCard } from './copilot/cards/ExamImportCard';
import { DocxExportCard, QuickNavCard } from './copilot/cards/DocxAndQuickNavCards';
import { DisambiguationChoicesCard } from './copilot/cards/DisambiguationChoicesCard';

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
  type:
    | 'support_ticket'
    | 'exam_blueprint'
    | 'navigate'
    | 'patch_question'
    | 'import_exam'
    | 'export_docx'
    | 'virtual_hands'
    | 'confirmation_required'
    | 'disambiguation_choices'
    | 'DISPLAY_METRIC_CARD'
    | 'metric_card'
    | 'workflow_live'
    | string;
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

const FRIENDLY_ACTION_NAMES: Record<string, string> = {
  open_profile: 'Hồ sơ cá nhân',
  open_pricing: 'Bảng giá gói',
  open_billing: 'Lịch sử thanh toán',
  toggle_particles: 'Hiệu ứng hạt nền',
};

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
  const { actionElements, markdownText } = useMemo(() => {
    const actions: React.ReactNode[] = [];

    const renderActionCard = (actionType: string, parsedData: any, key: string) => {
      if (actionType === 'support_ticket') {
        return <SupportTicketCard key={key} data={parsedData} onSubmitTicket={onSubmitTicket} />;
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
        return <QuickNavCard key={key} data={parsedData} onNavigate={onNavigate} />;
      }
      if (actionType === 'patch_question') {
        return <QuestionPatchCard key={key} data={parsedData} onPatchQuestion={onPatchQuestion} />;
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
            return String(
              p.targetName ||
                d.targetName ||
                FRIENDLY_ACTION_NAMES[d.actionType] ||
                d.targetScreen ||
                d.actionType ||
                'thao tác'
            ).trim();
          })
          .filter(Boolean);
        actions.push(
          <div
            key="structured-vh-pill"
            className="my-2 inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-teal-50/90 border border-teal-200/80 text-[#006d70] text-xs font-medium"
          >
            <Sparkles className="w-3 h-3 text-[#008689] shrink-0" />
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
                  className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-white hover:bg-teal-50 border border-teal-200 text-[#008689] text-xs font-semibold shadow-sm transition-colors"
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

    const normalizedContent = content
      .replace(/\\\[([\s\S]*?)\\\]/g, (_, m) => `$$${m}$$`)
      .replace(/\\\(([\s\S]*?)\\\)/g, (_, m) => `$${m}$`);

    return { actionElements: actions, markdownText: normalizedContent.trim() };
  }, [
    content,
    structuredActions,
    onNavigate,
    onSubmitTicket,
    onAutoGenerateExam,
    onPatchQuestion,
    onImportExam,
    onSelectDisambiguation,
  ]);

  const renderedBlocks = useMemo(() => parseMarkdownBlocks(markdownText), [markdownText]);

  return (
    <div className="space-y-1 text-xs">
      {renderedBlocks}
      {actionElements}
    </div>
  );
};
