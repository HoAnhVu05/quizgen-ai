import React, { useState, useRef } from 'react';
import { Question, UserProfile } from '../types';
import { partitionExamQuestions } from '../utils/examPartitionUtils';
import { createBlankQuestion } from '../utils/questionConversionUtils';
import apiClient, { API_BASE } from '../services/apiClient';
import { ImageLightboxModal } from './ImageLightboxModal';
import { ModuleMaintenanceNotice } from './common/ModuleMaintenanceNotice';
import { AccessibleModal } from './common/AccessibleModal';
import { AssignToStudyGroupModal } from './lecturer/AssignToStudyGroupModal';
import { useQuantaStateObserver } from '../hooks/useQuantaAction';
import {
  SavedExamItem, ExamStudioHeader, PaperPreviewView, AnswerKeyView, QuestionListView,
  ExamAnalyticsView, SavedExamsModal, QuestionDetailModal, SectionStructureModal,
} from './questionbank';
import { EmptyApprovedBankState } from './questionbank/EmptyApprovedBankState';
import { ExportConfigModal } from './questionbank/ExportConfigModal';
import { MoodlePushModal } from './questionbank/MoodlePushModal';
import { useSavedExamsStore } from './questionbank/useSavedExamsStore';
import { useExamExportController } from './questionbank/useExamExportController';
import { useQuestionBankQuantaHooks } from './questionbank/useQuestionBankQuantaHooks';
import { filterBankEligibleQuestions, useExamVariantsState } from './questionbank/useExamVariantsState';

export type { SavedExamItem };
export { filterBankEligibleQuestions };

interface QuestionBankScreenProps {
  questions: Question[];
  onShowToast: (type: 'success' | 'info' | 'warning' | 'error', title: string, message: string) => void;
  currentUser?: UserProfile | null;
  onNavigate?: (screen: any) => void;
  onLoadQuestions?: (questions: Question[]) => void;
  syncEpoch?: number;
}

export const QuestionBankScreen: React.FC<QuestionBankScreenProps> = ({
  questions, onShowToast, currentUser, onNavigate, onLoadQuestions, syncEpoch = 0,
}) => {
  const workspaceRef = useRef<HTMLDivElement>(null);
  const [viewMode, setViewMode] = useState<'preview_paper' | 'question_list' | 'answer_key' | 'analytics'>('preview_paper');
  const [detailQuestion, setDetailQuestion] = useState<Question | null>(null);
  const [detailInitialEdit, setDetailInitialEdit] = useState(false);
  const [lightboxData, setLightboxData] = useState<{ isOpen: boolean; url: string; caption?: string }>({ isOpen: false, url: '', caption: '' });
  const [assignTarget, setAssignTarget] = useState<{ questions: Question[]; title: string } | null>(null);
  const [isMoodlePushOpen, setIsMoodlePushOpen] = useState(false);
  const [isExamHistoryOpen, setIsExamHistoryOpen] = useState(false);
  const [isStructureModalOpen, setIsStructureModalOpen] = useState(false);
  const [focusSectionKey, setFocusSectionKey] = useState<string | null>(null);

  const vs = useExamVariantsState({ questions, currentUser, onLoadQuestions, syncEpoch, onShowToast });
  const { effectivePool } = vs;

  const store = useSavedExamsStore({
    currentUser, examTitle: vs.examTitle, subjectName: vs.subjectName, facultyName: vs.facultyName,
    universityName: vs.universityName, examDuration: vs.examDuration, examCodeCount: vs.examCodeCount,
    availableCodes: vs.availableCodes, activeExamCode: vs.activeExamCode, activeExamId: vs.activeExamId,
    setActiveExamId: vs.setActiveExamId, targetExamQuestions: vs.targetExamQuestions, onShowToast,
  });

  const exporter = useExamExportController({
    currentUser, availableCodes: vs.availableCodes, activeExamCode: vs.activeExamCode,
    targetExamQuestions: vs.targetExamQuestions, activeVariantQuestions: vs.activeVariantQuestions,
    examVariants: vs.examVariants, universityName: vs.universityName, facultyName: vs.facultyName,
    subjectName: vs.subjectName, selectedSubject: vs.selectedSubject, examTitle: vs.examTitle,
    examDuration: vs.examDuration, examStandard: vs.examStandard, partNumberingMode: vs.partNumberingMode,
    exportPartScope: vs.exportPartScope, setExportPartScope: vs.setExportPartScope,
    examLanguageMode: vs.examLanguageMode, customPaperConfig: vs.customPaperConfig,
    saveExamToStorageAndApi: store.saveExamToStorageAndApi, onShowToast,
  });

  useQuantaStateObserver('step4_bank', () => ({
    viewMode, totalQuestions: vs.activeQuestionsPool.length, examTitle: vs.examTitle,
    subjectName: vs.subjectName, examDuration: vs.examDuration, examStandard: vs.examStandard,
    examCodeCount: vs.examCodeCount, activeExamCode: vs.activeExamCode,
    includeOmrSheet: vs.includeOmrSheet, isExporting: exporter.isExporting,
  }), [viewMode, vs.activeQuestionsPool.length, vs.examTitle, vs.subjectName, vs.examDuration, vs.examStandard, vs.examCodeCount, vs.activeExamCode, vs.includeOmrSheet, exporter.isExporting]);

  const handleLoadSavedExam = async (item: SavedExamItem) => {
    vs.setActiveExamId(item.id); vs.setExamTitle(item.title); vs.setSubjectName(item.subject);
    if (item.university) vs.setUniversityName(item.university);
    if (item.faculty) vs.setFacultyName(item.faculty);
    if (item.durationMinutes) vs.setExamDuration(item.durationMinutes);
    if (Array.isArray(item.examCodes) && item.examCodes.length > 0) vs.setCustomExamCodes(item.examCodes.map((c) => String(c)));
    else if (item.examCodeCount) vs.setExamCodeCount(item.examCodeCount);
    let examQs: Question[] = item.questions?.length ? item.questions : [];
    if (examQs.length === 0) {
      try {
        const res = await apiClient.fetch(`${API_BASE}/exams/${item.id}`);
        if (res.ok) { const detail = await res.json(); if (Array.isArray(detail?.questions)) examQs = detail.questions; }
      } catch (err) { console.warn('Không tải được chi tiết đề đã lưu:', err); }
    }
    if (examQs.length > 0) {
      vs.setInternalLoadedQuestions(examQs); onLoadQuestions?.(examQs); vs.setSelectedIds(examQs.map((q) => q.id));
      vs.setSelectedSubject('all'); setViewMode('preview_paper'); setIsExamHistoryOpen(false);
      onShowToast('success', 'Đã nạp đề thi thành công', `Đã nạp ${examQs.length} câu hỏi từ đề "${item.title}" và chuyển sang bản xem trước A4.`);
    } else {
      onShowToast('warning', 'Không tìm thấy câu hỏi chi tiết', `Bản ghi "${item.title}" chỉ còn siêu dữ liệu cũ.`);
    }
  };

  useQuestionBankQuantaHooks({
    workspaceRef, currentUser, savedExams: store.savedExams, setSavedExams: store.setSavedExams,
    activeQuestionsPool: vs.activeQuestionsPool, setInternalLoadedQuestions: vs.setInternalLoadedQuestions,
    onLoadQuestions, setSelectedIds: vs.setSelectedIds, expandedId: vs.expandedId, setExpandedId: vs.setExpandedId,
    setViewMode, setSearchQuery: vs.setSearchQuery, setIsExamHistoryOpen,
    setExamTitle: vs.setExamTitle, setUniversityName: vs.setUniversityName, setFacultyName: vs.setFacultyName,
    setSubjectName: vs.setSubjectName, setExamDuration: vs.setExamDuration, setExamCodeCount: vs.setExamCodeCount,
    setDefaultIncludeAnswerKey: vs.setDefaultIncludeAnswerKey, setDefaultIncludeExplanation: vs.setDefaultIncludeExplanation,
    setIncludeOmrSheet: vs.setIncludeOmrSheet, setExamStandard: vs.setExamStandard,
    exportPartScope: vs.exportPartScope, setExportPartScope: vs.setExportPartScope,
    activeExamCode: vs.activeExamCode, defaultIncludeAnswerKey: vs.defaultIncludeAnswerKey,
    defaultIncludeExplanation: vs.defaultIncludeExplanation, includeOmrSheet: vs.includeOmrSheet,
    targetExamQuestions: vs.targetExamQuestions, handleReshuffleCodes: vs.handleReshuffleCodes,
    handleLoadSavedExam, handlePrintExamPaper: exporter.handlePrintExamPaper,
    handleExportOmrOnly: exporter.handleExportOmrOnly, handleQuickExportSavedExam: store.handleQuickExportSavedExam,
    handleConfirmExport: exporter.handleConfirmExport, onShowToast,
  });

  const modalPart = partitionExamQuestions(vs.targetExamQuestions, vs.examStandard, vs.customPaperConfig.customSectionOrder);
  const currentDisplayPage = Math.min(vs.currentPage, vs.totalPages);

  return (
    <div ref={workspaceRef} data-testid="qbank-main-workspace" className="flex-1 overflow-y-auto p-3 sm:p-5 md:p-6 space-y-3.5 sm:space-y-5">
      <ExamStudioHeader
        universityName={vs.universityName} onUniversityNameChange={vs.setUniversityName}
        facultyName={vs.facultyName} onFacultyNameChange={vs.setFacultyName}
        subjectName={vs.subjectName} onSubjectNameChange={vs.setSubjectName} subjects={vs.subjects}
        examTitle={vs.examTitle} onExamTitleChange={vs.setExamTitle}
        examCodeCount={vs.examCodeCount} onExamCodeCountChange={vs.setExamCodeCount}
        availableCodes={vs.availableCodes} onCustomCodesChange={vs.setCustomExamCodes}
        examDuration={vs.examDuration} onExamDurationChange={vs.setExamDuration}
        onReshuffleCodes={vs.handleReshuffleCodes} savedExams={store.savedExams}
        onOpenExamHistory={() => setIsExamHistoryOpen(true)} targetQuestionsCount={vs.targetExamQuestions.length}
        isExporting={exporter.isExporting} onExport={exporter.handleExport}
        onExportOmr={() => { void exporter.handleExportOmrOnly(); }}
        onPushMoodle={() => setIsMoodlePushOpen(true)}
        onSaveExam={() => { if (vs.targetExamQuestions.length === 0) onShowToast('warning', 'Chưa có câu hỏi', 'Cần ít nhất 1 câu hỏi đã duyệt để lưu đề thi.'); else void store.saveExamToStorageAndApi('docx', { notify: true }); }}
        onAssignToGroup={() => {
          if (vs.targetExamQuestions.length === 0) { onShowToast('warning', 'Chưa có câu hỏi', 'Cần ít nhất 1 câu hỏi đã duyệt để giao cho lớp học.'); return; }
          void (async () => {
            const saved = await store.saveExamToStorageAndApi('docx', { notify: false });
            setIsExamHistoryOpen(false);
            setAssignTarget({ questions: saved?.questions || vs.targetExamQuestions, title: saved?.title || vs.examTitle || 'Đề ôn tập / Thi thử' });
          })();
        }}
        isSavingExam={store.isSavingExam} onDownloadAnswerKey={exporter.handleDownloadAnswerKey}
        viewMode={viewMode} onViewModeChange={setViewMode}
        availableCodesCount={vs.availableCodes.length} filteredQuestionsCount={vs.filteredQuestions.length}
      />

      {viewMode === 'preview_paper' && (
        <PaperPreviewView
          totalApprovedPoolCount={effectivePool.length} onBackToReview={onNavigate ? () => onNavigate('review') : undefined}
          activeExamCode={vs.activeExamCode} availableCodes={vs.availableCodes} onSelectExamCode={vs.setActiveExamCode}
          onPrint={exporter.handlePrintExamPaper} universityName={vs.universityName} facultyName={vs.facultyName}
          examTitle={vs.examTitle} subjectName={vs.resolvedSubjectName} examDuration={vs.examDuration}
          activeVariantQuestions={vs.activeVariantQuestions} onImageClick={(url, caption) => setLightboxData({ isOpen: true, url, caption })}
          onViewAnswerKey={() => setViewMode('answer_key')}
          onQuickEditQuestion={(qId, data) => vs.handleQuickEditQuestion(qId, data, store.setSavedExams)}
          onDeleteQuestion={vs.handleDeleteQuestion} onRenameSectionTitle={vs.handleRenameSectionTitle}
          printConfig={exporter.activePrintJob} examStandard={vs.examStandard} partNumberingMode={vs.partNumberingMode}
          onPartNumberingModeChange={vs.setPartNumberingMode} includeOmrSheet={vs.includeOmrSheet}
          onIncludeOmrSheetChange={vs.setIncludeOmrSheet} exportPartScope={vs.exportPartScope}
          onExportPartScopeChange={vs.setExportPartScope} examLanguageMode={vs.examLanguageMode}
          onExamLanguageModeChange={vs.setExamLanguageMode} customPaperConfig={vs.customPaperConfig}
          onQuickPaperConfigChange={(patch) => vs.setCustomPaperConfig((prev) => ({ ...prev, ...patch }))}
          onOpenStructureModal={(secKey) => { setFocusSectionKey(secKey || null); setIsStructureModalOpen(true); }}
          onAddQuestion={() => {
            const base = vs.internalLoadedQuestions?.length ? vs.internalLoadedQuestions : questions;
            vs.handleApplyStructuredQuestions([...base, createBlankQuestion({ sectionTitle: base[base.length - 1]?.sectionTitle, questionType: 'SINGLE_CHOICE', subjectName: vs.resolvedSubjectName })], 'Đã thêm 1 câu hỏi mới ở cuối đề.');
          }}
        />
      )}

      {viewMode === 'answer_key' && (vs.effectivePool.length === 0 ? <EmptyApprovedBankState onBackToReview={onNavigate ? () => onNavigate('review') : undefined} /> : (
        <AnswerKeyView availableCodes={vs.availableCodes} targetExamQuestions={vs.targetExamQuestions} examVariants={vs.examVariants} onDownloadAnswerKey={exporter.handleDownloadAnswerKey} />
      ))}

      {viewMode === 'question_list' && (vs.effectivePool.length === 0 ? <EmptyApprovedBankState onBackToReview={onNavigate ? () => onNavigate('review') : undefined} /> : (
        <QuestionListView
          searchQuery={vs.searchQuery} onSearchQueryChange={vs.setSearchQuery} selectedSubject={vs.selectedSubject}
          onSubjectChange={vs.setSelectedSubject} subjects={vs.subjects} totalPoolCount={vs.effectivePool.length}
          selectedBloom={vs.selectedBloom} onBloomChange={vs.setSelectedBloom} filteredQuestions={vs.filteredQuestions}
          paginatedQuestions={vs.paginatedQuestions} selectedIds={vs.selectedIds}
          onToggleSelect={(id) => vs.setSelectedIds((prev) => (prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id]))}
          onSelectAll={() => vs.setSelectedIds(vs.selectedIds.length === vs.filteredQuestions.length ? [] : vs.filteredQuestions.map((q) => q.id))}
          currentPage={currentDisplayPage} totalPages={vs.totalPages} totalFiltered={vs.totalFiltered} itemsPerPage={vs.itemsPerPage}
          onPageChange={vs.setCurrentPage} onItemsPerPageChange={vs.setItemsPerPage} expandedId={vs.expandedId}
          onToggleExpand={(id) => vs.setExpandedId(vs.expandedId === id ? null : id)}
          onViewDetail={(q) => { setDetailInitialEdit(false); setDetailQuestion(q); }}
          onEditQuestion={(q) => { setDetailInitialEdit(true); setDetailQuestion(q); }}
          onDeleteQuestion={vs.handleDeleteQuestion} onImageClick={(url, caption) => setLightboxData({ isOpen: true, url, caption })}
        />
      ))}

      {viewMode === 'analytics' && (vs.effectivePool.length === 0 ? <EmptyApprovedBankState onBackToReview={onNavigate ? () => onNavigate('review') : undefined} /> : (
        <ExamAnalyticsView questions={vs.targetExamQuestions} examDuration={vs.examDuration} subjectName={vs.resolvedSubjectName} universityName={vs.universityName} />
      ))}

      <SavedExamsModal isOpen={isExamHistoryOpen} onClose={() => setIsExamHistoryOpen(false)} savedExams={store.savedExams} onLoadExam={handleLoadSavedExam} onDeleteExam={store.handleDeleteSavedExam} onQuickExportExam={(exam, format) => { void store.handleQuickExportSavedExam(exam, format); }} onOpenAssignModal={(target) => setAssignTarget(target)} currentUser={currentUser} onShowToast={onShowToast} />
      <SectionStructureModal isOpen={isStructureModalOpen} onClose={() => setIsStructureModalOpen(false)} questions={vs.effectivePool} onApplyQuestions={vs.handleApplyStructuredQuestions} examStandard={vs.examStandard} onExamStandardChange={vs.setExamStandard} paperConfig={vs.customPaperConfig} onPaperConfigChange={vs.setCustomPaperConfig} subjectName={vs.resolvedSubjectName} initialFocusSectionKey={focusSectionKey} />
      <QuestionDetailModal isOpen={!!detailQuestion} question={detailQuestion} initialEditMode={detailInitialEdit} onClose={() => { setDetailQuestion(null); setDetailInitialEdit(false); }} onSave={(updatedQ) => { vs.handleQuickEditQuestion(updatedQ.id, updatedQ, store.setSavedExams); setDetailQuestion(updatedQ); }} />
      <ImageLightboxModal isOpen={lightboxData.isOpen} imageUrl={lightboxData.url} imageCaption={lightboxData.caption} onClose={() => setLightboxData({ isOpen: false, url: '', caption: '' })} />
      <ExportConfigModal isOpen={exporter.pendingExportAction !== null} initialAction={exporter.pendingExportAction} availableCodes={vs.availableCodes} activeExamCode={vs.activeExamCode} hasOmrQuestions={modalPart.omrQuestions.length > 0} omrCount={modalPart.omrQuestions.length} writtenCount={modalPart.writtenQuestions.length} defaultPartScope={vs.exportPartScope} defaultIncludeOmr={vs.includeOmrSheet} defaultIncludeAnswerKey={vs.defaultIncludeAnswerKey} defaultIncludeExplanation={vs.defaultIncludeExplanation} isExporting={exporter.isExporting !== null} onClose={() => exporter.setPendingExportAction(null)} onConfirm={exporter.handleConfirmExport} />

      <AccessibleModal isOpen={exporter.showQtiMaintenanceModal} onClose={() => exporter.setShowQtiMaintenanceModal(false)} zIndexClass="z-modal" title="Xuất QTI LMS đang bảo trì" panelClassName="bg-white rounded-3xl border border-slate-200 shadow-2xl max-w-md w-full overflow-hidden">
        <ModuleMaintenanceNotice moduleName="Xuất QTI LMS" compact actionSlot={<button type="button" data-testid="maintenance-qti-close-btn" onClick={() => exporter.setShowQtiMaintenanceModal(false)} className="px-4 py-2 rounded-xl bg-[#008689] hover:bg-[#006d70] text-white text-xs font-bold shadow-sm cursor-pointer">Đã hiểu</button>} />
      </AccessibleModal>

      <AssignToStudyGroupModal isOpen={!!assignTarget} onClose={() => setAssignTarget(null)} currentUser={currentUser || null} questions={assignTarget?.questions || []} defaultTitle={assignTarget?.title || 'Đề ôn tập / Thi thử'} onShowToast={onShowToast} />
      <MoodlePushModal isOpen={isMoodlePushOpen} onClose={() => setIsMoodlePushOpen(false)} examTitle={vs.examTitle} subjectName={vs.resolvedSubjectName} examStandard={vs.examStandard} questions={vs.targetExamQuestions} onShowToast={onShowToast} />
    </div>
  );
};
