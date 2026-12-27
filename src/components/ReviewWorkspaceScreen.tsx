import React, { useEffect, useState } from 'react';
import { BookOpen, CheckSquare, FileCheck, Layers, Sparkles, Zap } from 'lucide-react';
import { Question, ScreenId, UserProfile } from '../types';
import apiClient from '../services/apiClient';
import { useQuantaStateObserver } from '../hooks/useQuantaAction';
import { ImageLightboxModal } from './ImageLightboxModal';
import { DiagramStudioModal } from './DiagramStudioModal';
import { TextbookSnipperModal } from './TextbookSnipperModal';
import { DocumentPreviewModal } from './DocumentPreviewModal';
import { BLOOM_ORDER, BLOOM_STYLE, SAMPLE_REVIEW_QUESTIONS } from './review/reviewConstants';
import { useReviewEditBuffer } from './review/useReviewEditBuffer';
import { useReviewWorkspaceState } from './review/useReviewWorkspaceState';
import { ReviewTopToolbar } from './review/ReviewTopToolbar';
import { ReviewQuestionListPane } from './review/ReviewQuestionListPane';
import { ReviewQuestionViewer } from './review/ReviewQuestionViewer';
import { ReviewEvidencePane } from './review/ReviewEvidencePane';
import { ApproveAllConfirmModal } from './review/ApproveAllConfirmModal';

interface ReviewWorkspaceScreenProps {
  questions: Question[];
  onUpdateQuestion: (updated: Question) => void;
  onBatchApprove: () => void;
  onNavigate: (screen: ScreenId) => void;
  onShowToast: (type: 'success' | 'info' | 'warning' | 'error', title: string, message: string) => void;
  currentUser?: UserProfile | null;
  onLoadQuestions?: (questions: Question[]) => void;
  onSelectQuestion?: (question: Question) => void;
}

export const ReviewWorkspaceScreen: React.FC<ReviewWorkspaceScreenProps> = ({
  questions, onUpdateQuestion, onBatchApprove, onNavigate, onShowToast, currentUser, onLoadQuestions, onSelectQuestion,
}) => {
  const [lightboxData, setLightboxData] = useState<{ isOpen: boolean; url: string; caption?: string }>({ isOpen: false, url: '', caption: '' });
  const [imgErrorMap, setImgErrorMap] = useState<Record<string, boolean>>({});
  const [isDiagramStudioOpen, setIsDiagramStudioOpen] = useState(false);
  const [isSnipperOpen, setIsSnipperOpen] = useState(false);
  const [showApproveAllModal, setShowApproveAllModal] = useState(false);

  const isEditingRef = React.useRef(false);
  const setIsEditingProxyRef = React.useRef<(v: boolean) => void>(() => {});
  const stableSetIsEditing = React.useCallback((v: boolean) => { setIsEditingProxyRef.current(v); }, []);

  const ws = useReviewWorkspaceState({
    questions, onUpdateQuestion, onNavigate, onShowToast, currentUser, onLoadQuestions,
    isEditing: false, isEditingRef, setIsEditing: stableSetIsEditing,
  });

  const edit = useReviewEditBuffer({
    activeQuestion: ws.activeQuestion,
    onUpdateQuestion,
    onSelectQuestion,
    onShowToast,
  });

  useEffect(() => {
    isEditingRef.current = edit.isEditing;
    setIsEditingProxyRef.current = edit.setIsEditing;
  }, [edit.isEditing, edit.setIsEditing]);

  useQuantaStateObserver('step3_review', () => ({
    totalQuestions: questions.length,
    filteredCount: ws.filteredQuestions.length,
    activeQuestionId: ws.activeQuestion?.id || null,
    filterStatus: ws.filterStatus,
    filterBloom: ws.filterBloom,
  }), [questions.length, ws.filteredQuestions.length, ws.activeQuestion?.id, ws.filterStatus, ws.filterBloom]);

  const pendingCount = questions.filter((q) => q.status === 'pending').length;
  const approvedCount = questions.filter((q) => q.status === 'approved' || q.status === 'locked_for_exam').length;
  const rejectedCount = questions.filter((q) => q.status === 'rejected').length;
  const flaggedCount = questions.filter((q) => q.isFallback || q.needsReview || q.criticStatus === 'warning' || q.criticStatus === 'fallback_warning').length;
  const isLastPendingQuestion = Boolean(
    ws.activeQuestion && ws.activeQuestion.status === 'pending' &&
    questions.filter((q) => q.id !== ws.activeQuestion!.id && q.status === 'pending').length === 0
  );

  const handleQuickBloomCycle = () => {
    if (!ws.activeQuestion) return;
    const nextBloom = BLOOM_ORDER[(BLOOM_ORDER.indexOf(ws.activeQuestion.bloomLevel) + 1) % BLOOM_ORDER.length];
    onUpdateQuestion({ ...ws.activeQuestion, bloomLevel: nextBloom });
    onShowToast('info', 'Đã đổi mức độ Bloom', `Đã chuyển sang mức "${BLOOM_STYLE[nextBloom].label}" (${BLOOM_STYLE[nextBloom].en}).`);
  };

  const executeApproveAllAndProceed = async () => {
    setShowApproveAllModal(false);
    await Promise.resolve(onBatchApprove());
    onNavigate('bank');
  };

  if (questions.length === 0) {
    return (
      <div className="flex-1 overflow-y-auto p-6 flex items-center justify-center">
        <div className="bg-white rounded-2xl border border-slate-200 p-8 sm:p-10 text-center shadow-sm max-w-lg w-full space-y-5">
          <div className="w-14 h-14 rounded-2xl bg-amber-50 border border-amber-200 text-amber-600 flex items-center justify-center mx-auto shadow-sm">
            <CheckSquare className="w-7 h-7" />
          </div>
          <div className="space-y-2">
            <div className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-bold bg-amber-50 text-amber-800 border border-amber-200">
              Bước 3/4 • Đối soát &amp; Biên tập Đề
            </div>
            <h3 className="text-base sm:text-lg font-bold text-slate-900">Chưa có câu hỏi nào trong phiên làm việc</h3>
            <p className="text-xs sm:text-sm text-slate-500 max-w-md mx-auto leading-relaxed">
              Hãy sinh câu hỏi từ giáo trình ở Bước 2, hoặc nạp bộ câu hỏi mẫu để trải nghiệm đối soát 2 cột song song.
            </p>
          </div>
          <div className="flex flex-col sm:flex-row items-center justify-center gap-2.5 pt-1">
            <button
              type="button"
              data-testid="review-empty-generate-btn"
              onClick={() => onNavigate('generate')}
              className="inline-flex items-center justify-center gap-1.5 px-4 py-2 rounded-xl bg-[#008689] hover:bg-[#006d70] text-white text-xs font-bold shadow-sm transition-colors cursor-pointer"
            >
              <Sparkles className="w-3.5 h-3.5" />
              <span>Sinh câu hỏi ở Bước 2</span>
            </button>
            <button
              type="button"
              data-testid="review-empty-load-sample-btn"
              onClick={() => {
                if (onLoadQuestions) {
                  onLoadQuestions(SAMPLE_REVIEW_QUESTIONS);
                  onShowToast('success', 'Đã nạp 5 câu hỏi mẫu', 'Bộ câu hỏi đối soát kèm trích dẫn giáo trình và công thức KaTeX đã sẵn sàng.');
                }
              }}
              className="inline-flex items-center justify-center gap-1.5 px-4 py-2 rounded-xl bg-white hover:bg-slate-50 border border-slate-200 text-slate-700 text-xs font-bold shadow-sm transition-colors cursor-pointer"
            >
              <Zap className="w-3.5 h-3.5 text-amber-600" />
              <span>Nạp 5 câu hỏi mẫu</span>
            </button>
          </div>
          <div className="pt-4 border-t border-slate-100 flex items-center justify-center gap-3 text-[11px] text-slate-500 flex-wrap">
            <span className="flex items-center gap-1"><BookOpen className="w-3.5 h-3.5" /> Trích dẫn gốc</span>
            <span>•</span>
            <span className="flex items-center gap-1"><Layers className="w-3.5 h-3.5" /> 4 mức Bloom</span>
            <span>•</span>
            <span className="flex items-center gap-1"><FileCheck className="w-3.5 h-3.5" /> Công thức KaTeX</span>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div data-testid="review-main-workspace" className="flex-1 overflow-y-auto p-3.5 sm:p-5 md:p-6 space-y-3.5 sm:space-y-4">
      <ReviewTopToolbar
        totalCount={questions.length} pendingCount={pendingCount} approvedCount={approvedCount}
        rejectedCount={rejectedCount} flaggedCount={flaggedCount}
        hasMixedParts={ws.partitionedAll.hasMixedParts}
        omrCount={ws.partitionedAll.omrQuestions.length}
        writtenCount={ws.partitionedAll.writtenQuestions.length}
        filterStatus={ws.filterStatus} onFilterStatusChange={ws.setFilterStatus}
        filterBloom={ws.filterBloom} onFilterBloomChange={ws.setFilterBloom}
        filterPart={ws.filterPart} onFilterPartChange={ws.setFilterPart}
        genAudit={ws.genAudit} isGeneratingMissing={ws.isGeneratingMissing}
        canGenerateMissing={Boolean(onLoadQuestions)}
        onGenerateMissing={() => { void ws.handleGenerateMissingQuestions(); }}
        onDismissAudit={() => { ws.setGenAudit(null); try { sessionStorage.removeItem('quizgen_last_gen_audit'); } catch {} }}
        onBatchApprove={onBatchApprove}
        onProceedToStep4={() => { if (flaggedCount > 0) setShowApproveAllModal(true); else void executeApproveAllAndProceed(); }}
      />

      <div
        className={
          ws.isFullscreenSplit
            ? 'fixed inset-0 z-[48] w-screen h-screen bg-slate-100 p-2.5 sm:p-3 grid grid-cols-1 lg:grid-cols-12 gap-3 items-stretch overflow-hidden'
            : 'grid grid-cols-1 lg:grid-cols-12 gap-5 items-start'
        }
      >
        <ReviewQuestionListPane
          filteredQuestions={ws.filteredQuestions}
          activeQuestionId={ws.activeQuestion?.id}
          isFullscreenSplit={ws.isFullscreenSplit}
          isDocSplitExpanded={ws.isDocSplitExpanded}
          onSelectQuestion={ws.setSelectedId}
        />

        {ws.activeQuestion && (
          <ReviewQuestionViewer
            activeQuestion={ws.activeQuestion} filteredQuestions={ws.filteredQuestions}
            isDocSplitExpanded={ws.isDocSplitExpanded} isFullscreenSplit={ws.isFullscreenSplit}
            isLastPendingQuestion={isLastPendingQuestion}
            isEditing={edit.isEditing} setIsEditing={edit.setIsEditing}
            editStem={edit.editStem} setEditStem={edit.setEditStem}
            editOptions={edit.editOptions} setEditOptions={edit.setEditOptions}
            editCorrectId={edit.editCorrectId} setEditCorrectId={edit.setEditCorrectId}
            editExplanation={edit.editExplanation} setEditExplanation={edit.setEditExplanation}
            editBloom={edit.editBloom} setEditBloom={edit.setEditBloom}
            editHasImage={edit.editHasImage} setEditHasImage={edit.setEditHasImage}
            editImageUrl={edit.editImageUrl} setEditImageUrl={edit.setEditImageUrl}
            editImageCaption={edit.editImageCaption} setEditImageCaption={edit.setEditImageCaption}
            editStatements={edit.editStatements} setEditStatements={edit.setEditStatements}
            editShortAnswer={edit.editShortAnswer} setEditShortAnswer={edit.setEditShortAnswer}
            editCorrectIds={edit.editCorrectIds} setEditCorrectIds={edit.setEditCorrectIds}
            editPassageTitle={edit.editPassageTitle} setEditPassageTitle={edit.setEditPassageTitle}
            editPassageContent={edit.editPassageContent} setEditPassageContent={edit.setEditPassageContent}
            editMatchingPairs={edit.editMatchingPairs} setEditMatchingPairs={edit.setEditMatchingPairs}
            editSampleAnswer={edit.editSampleAnswer} setEditSampleAnswer={edit.setEditSampleAnswer}
            editEssayRubric={edit.editEssayRubric} setEditEssayRubric={edit.setEditEssayRubric}
            editQuestionType={edit.editQuestionType} editAnswerMode={edit.editAnswerMode}
            editSectionTitle={edit.editSectionTitle} setEditSectionTitle={edit.setEditSectionTitle}
            editPoints={edit.editPoints} setEditPoints={edit.setEditPoints}
            activeFocusedField={edit.activeFocusedField} setActiveFocusedField={edit.setActiveFocusedField}
            imgErrorMap={imgErrorMap} setImgErrorMap={setImgErrorMap}
            onSelectQuestionId={ws.setSelectedId} onInsertFormula={edit.handleInsertFormula}
            onSwitchTypeOrMode={edit.handleSwitchReviewTypeOrMode} onSaveEdit={edit.handleSaveEdit}
            onQuickBloomCycle={handleQuickBloomCycle} onStatusChange={ws.handleStatusChange}
            onUpdateQuestion={onUpdateQuestion} onOpenDiagramStudio={() => setIsDiagramStudioOpen(true)}
            onOpenSnipper={() => setIsSnipperOpen(true)}
            onZoomImage={(url, caption) => setLightboxData({ isOpen: true, url, caption })}
          />
        )}

        {ws.activeQuestion && (
          <ReviewEvidencePane
            activeQuestion={ws.activeQuestion} evidenceCache={ws.evidenceCache}
            evidenceLoading={ws.evidenceLoading} resolvedDocIdsByName={ws.resolvedDocIdsByName}
            isDocSplitExpanded={ws.isDocSplitExpanded} isFullscreenSplit={ws.isFullscreenSplit}
            onToggleDocSplit={() => ws.setIsDocSplitExpanded((p) => !p)}
            onToggleFullscreen={() => {
              if (ws.isFullscreenSplit) ws.setIsFullscreenSplit(false);
              else { ws.setIsDocSplitExpanded(true); ws.setIsFullscreenSplit(true); }
            }}
            onOpenSourceDocument={() => { void ws.handleOpenSourceDocument(); }}
          />
        )}
      </div>

      <ImageLightboxModal isOpen={lightboxData.isOpen} imageUrl={lightboxData.url} imageCaption={lightboxData.caption} onClose={() => setLightboxData({ isOpen: false, url: '', caption: '' })} />
      <DiagramStudioModal
        isOpen={isDiagramStudioOpen} onClose={() => setIsDiagramStudioOpen(false)}
        initialCaption={edit.editImageCaption || ws.activeQuestion?.imageCaption}
        initialImageUrl={edit.editImageUrl || ws.activeQuestion?.imageUrl}
        onApplyImage={(imgUrl, cap) => {
          edit.setEditImageUrl(imgUrl); edit.setEditHasImage(true); if (cap) edit.setEditImageCaption(cap);
          if (ws.activeQuestion) {
            setImgErrorMap((prev) => ({ ...prev, [ws.activeQuestion!.id]: false }));
            if (!edit.isEditing) onUpdateQuestion({ ...ws.activeQuestion, hasImage: true, imageUrl: imgUrl, imageCaption: cap || ws.activeQuestion.imageCaption });
          }
        }}
      />
      <TextbookSnipperModal
        isOpen={isSnipperOpen} onClose={() => setIsSnipperOpen(false)}
        textbookName={ws.activeQuestion?.textbookName} initialCaption={edit.editImageCaption || ws.activeQuestion?.imageCaption}
        onApplyImage={(imgUrl, cap) => {
          edit.setEditImageUrl(imgUrl); edit.setEditHasImage(true); if (cap) edit.setEditImageCaption(cap);
          if (ws.activeQuestion) {
            setImgErrorMap((prev) => ({ ...prev, [ws.activeQuestion!.id]: false }));
            if (!edit.isEditing) onUpdateQuestion({ ...ws.activeQuestion, hasImage: true, imageUrl: imgUrl, imageCaption: cap || ws.activeQuestion.imageCaption });
          }
        }}
      />
      <DocumentPreviewModal
        isOpen={ws.docPreviewModal.isOpen} fileUrl={ws.docPreviewModal.fileUrl}
        fileName={ws.docPreviewModal.fileName} initialOpenLive={true} initialPage={ws.docPreviewModal.initialPage}
        allowDownload={ws.docPreviewModal.allowDownload ?? true}
        onClose={() => ws.setDocPreviewModal({ isOpen: false, fileUrl: '', fileName: '' })}
        onDownload={async () => {
          if (!ws.docPreviewModal.fileUrl) return;
          try {
            const res = await apiClient.fetch(ws.docPreviewModal.fileUrl.replace('/stream', '/download'));
            if (!res.ok) throw new Error(`HTTP ${res.status}`);
            const objUrl = URL.createObjectURL(await res.blob());
            const a = document.createElement('a'); a.href = objUrl; a.download = ws.docPreviewModal.fileName || 'document.pdf';
            document.body.appendChild(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(objUrl), 1500);
          } catch { onShowToast('error', 'Không tải được tệp', 'Vui lòng thử tải lại hoặc kiểm tra kết nối.'); }
        }}
      />
      <ApproveAllConfirmModal
        isOpen={showApproveAllModal} flaggedCount={flaggedCount} pendingCount={pendingCount}
        approvedCount={approvedCount} rejectedCount={rejectedCount}
        onClose={() => setShowApproveAllModal(false)} onConfirm={() => { void executeApproveAllAndProceed(); }}
      />
    </div>
  );
};
