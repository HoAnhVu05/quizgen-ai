import React, { useRef, useState } from 'react';
import { ScreenId, Question, UserProfile } from '../types';
import { DocumentPreviewModal } from './DocumentPreviewModal';
import { downloadFileSafely } from '../utils/fileDownloadHelper';
import { ExamBlueprint, BloomRatioPct, DEFAULT_BLOOM_RATIO_PCT } from '../types/examBlueprint';
import { useQuantaStateObserver } from '../hooks/useQuantaAction';
import {
  BloomDistribution,
  GenerationHistoryRecord,
  GenerationPreset,
  GenerationConfigPanel,
  GenerationHistoryDrawer,
  TextbookLibraryModal,
  GenerationProgressModal,
  ExamBlueprintModal,
} from './aigen';
import { AssignToStudyGroupModal } from './lecturer/AssignToStudyGroupModal';
import { AIGenHeaderBar } from './aigen/AIGenHeaderBar';
import { useGenerationHistory } from './aigen/useGenerationHistory';
import { useDocumentChaptersLoader } from './aigen/useDocumentChaptersLoader';
import { useAIGenerationJob } from './aigen/useAIGenerationJob';
import { useAIGenQuantaBridge } from './aigen/useAIGenQuantaBridge';

export type { GenerationHistoryRecord, BloomDistribution, DocumentItem } from './aigen';

interface AIGenerationScreenProps {
  onNavigate: (screen: ScreenId) => void;
  onGenerateSuccess: (newQuestions?: Question[], targetScreen?: ScreenId, opts?: { append?: boolean }) => void;
  onShowToast: (type: 'success' | 'info' | 'warning' | 'error', title: string, message: string) => void;
  currentUser?: UserProfile | null;
  subscriptionInfo?: {
    plan_name?: string;
    plan_code?: string;
    tokens_remaining?: number;
    monthly_token_limit?: number;
  } | null;
}

export const AIGenerationScreen: React.FC<AIGenerationScreenProps> = ({
  onNavigate,
  onGenerateSuccess,
  onShowToast,
  currentUser,
  subscriptionInfo,
}) => {
  const API_BASE = import.meta.env.VITE_API_BASE_URL || '/api/v1';

  const [bloomDistribution, setBloomDistribution] = useState<BloomDistribution>({
    nhanBiet: 8, thongHieu: 8, vanDung: 4, phanTich: 0,
  });
  const [activePreset, setActivePreset] = useState<GenerationPreset>('giuaKy');
  const [activeMainTab, setActiveMainTab] = useState<'generate' | 'history'>('generate');
  const [assignHistoryRecord, setAssignHistoryRecord] = useState<GenerationHistoryRecord | null>(null);
  const [isBlueprintModalOpen, setIsBlueprintModalOpen] = useState(false);
  const [isCustomBlueprint, setIsCustomBlueprint] = useState(false);
  const [blueprint, setBlueprint] = useState<ExamBlueprint>({
    id: `bp-${Date.now()}`,
    title: 'Đề thi Đa phần Chuẩn hóa',
    subject: 'Môn học',
    durationMinutes: 60,
    totalScore: 10.0,
    sections: [
      {
        id: 'sec-1', order: 1, title: 'PHẦN I: TRẮC NGHIỆM ĐƠN',
        instruction: 'Thí sinh trả lời các câu hỏi trắc nghiệm nhiều lựa chọn.',
        questionType: 'SINGLE_CHOICE', scorePerQuestion: 0.25, totalQuestions: 40, questions: [],
      },
    ],
  });
  const [isLibraryModalOpen, setIsLibraryModalOpen] = useState(false);
  const [libraryModalTab, setLibraryModalTab] = useState<'my' | 'shared'>('shared');
  const [librarySearchQuery, setLibrarySearchQuery] = useState('');
  const [pedagogicalPrompt, setPedagogicalPrompt] = useState<string>('');
  const [selectedDomain, setSelectedDomain] = useState<string>('auto');
  const [defaultBloomRatio, setDefaultBloomRatio] = useState<BloomRatioPct>({ ...DEFAULT_BLOOM_RATIO_PCT });

  const pendingQuantaGenConfigRef = useRef<{
    bookId?: string; bookName?: string; chapter?: string;
    bloomDistribution?: BloomDistribution; pedagogicalPrompt?: string;
    blueprint?: ExamBlueprint; domain?: string; expiresAt: number;
  } | null>(null);

  const history = useGenerationHistory(API_BASE, currentUser, onShowToast);
  const docs = useDocumentChaptersLoader({ apiBase: API_BASE, currentUser, onShowToast, setBloomDistribution });
  const job = useAIGenerationJob({
    apiBase: API_BASE, currentUser,
    selectedBook: docs.selectedBook, selectedBooks: docs.selectedBooks, selectedDocument: docs.selectedDocument,
    documents: docs.documents, myDocuments: docs.myDocuments, sharedDocuments: docs.sharedDocuments,
    selectedChapters: docs.selectedChapters, setSelectedChapters: docs.setSelectedChapters,
    chaptersByDocument: docs.chaptersByDocument, setChaptersByDocument: docs.setChaptersByDocument,
    bloomDistribution, setBloomDistribution, defaultBloomRatio,
    pedagogicalPrompt, selectedDomain, activePreset,
    blueprint, isCustomBlueprint, setIsCustomBlueprint,
    pendingQuantaGenConfigRef, saveHistoryRecord: history.saveHistoryRecord,
    onGenerateSuccess, onNavigate, onShowToast,
  });

  const totalQuestions =
    bloomDistribution.nhanBiet + bloomDistribution.thongHieu + bloomDistribution.vanDung + bloomDistribution.phanTich;

  useAIGenQuantaBridge({
    documents: docs.documents, myDocuments: docs.myDocuments, sharedDocuments: docs.sharedDocuments,
    selectedBook: docs.selectedBook, selectedBooks: docs.selectedBooks, selectedDocument: docs.selectedDocument,
    selectedChapters: docs.selectedChapters, chaptersByDocument: docs.chaptersByDocument,
    bloomDistribution, totalQuestions, pedagogicalPrompt, isCustomBlueprint, blueprint,
    setActiveMainTab, setSelectedBook: docs.setSelectedBook, setSelectedChapters: docs.setSelectedChapters,
    setBloomDistribution, setDefaultBloomRatio, setPedagogicalPrompt, setSelectedDomain, setBlueprint, setIsCustomBlueprint,
    pendingQuantaGenConfigRef, onStartGenerate: job.handleStartGenerate, onShowToast,
  });

  useQuantaStateObserver(
    'step2_generate',
    () => ({
      selectedBook: docs.selectedBook,
      selectedBookName: docs.selectedDocument?.name || null,
      selectedBooksCount: docs.selectedBooks?.length || (docs.selectedBook ? 1 : 0),
      selectedChapters: docs.selectedChapters,
      bloomDistribution, totalQuestions,
      isGenerating: job.isGenerating, generationError: job.generationError,
      generationRunSeq: job.generationRunSeq,
    }),
    [docs.selectedBook, docs.selectedDocument, docs.selectedBooks, docs.selectedChapters, bloomDistribution, totalQuestions, job.isGenerating, job.generationError, job.generationRunSeq]
  );

  const applyPreset = (preset: GenerationPreset) => {
    setActivePreset(preset);
    setIsCustomBlueprint(false);
    if (preset === 'giuaKy') {
      setBloomDistribution({ nhanBiet: 8, thongHieu: 8, vanDung: 4, phanTich: 0 });
      onShowToast('info', 'Áp dụng khuôn mẫu', 'Đề Giữa kỳ (20 câu): 40% NB, 40% TH, 20% VD');
    } else if (preset === 'cuoiKy') {
      setBloomDistribution({ nhanBiet: 12, thongHieu: 16, vanDung: 8, phanTich: 4 });
      onShowToast('info', 'Áp dụng khuôn mẫu', 'Đề Cuối kỳ (40 câu): 30% NB, 40% TH, 20% VD, 10% PT');
    } else {
      setBloomDistribution({ nhanBiet: 7, thongHieu: 3, vanDung: 0, phanTich: 0 });
      onShowToast('info', 'Áp dụng khuôn mẫu', 'Kiểm tra 15 phút (10 câu): 70% NB, 30% TH');
    }
  };

  return (
    <div className="flex-1 p-3.5 sm:p-6 md:p-8 overflow-y-auto space-y-4 sm:space-y-6 bg-[#f7f9fb] text-slate-800 relative">
      <GenerationProgressModal
        isGenerating={job.isGenerating}
        generationError={job.generationError}
        generationStep={job.generationStep}
        generationProgress={job.generationProgress}
        totalQuestions={isCustomBlueprint ? blueprint.sections.reduce((acc, s) => acc + (s.totalQuestions || 0), 0) || totalQuestions : totalQuestions}
        onRetry={() => void job.handleStartGenerate()}
        onUseFallback={job.handleUseFallbackQuestions}
        onCancel={job.handleCancelJob}
        onClose={job.handleCloseModal}
      />

      {!job.isGenerating && job.resumableJob && (
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2 px-4 py-2.5 rounded-2xl bg-teal-50 border border-teal-200 text-teal-900 text-xs">
          <span>
            Phát hiện tác vụ sinh đề đang xử lý dở cho <strong>{job.resumableJob.bookName}</strong> ({job.resumableJob.totalQuestions} câu).
          </span>
          <button
            type="button"
            data-testid="aigen-job-resume-btn"
            onClick={() => void job.handleResumeJob()}
            className="h-8 px-3.5 rounded-xl bg-[#008689] text-white font-bold hover:bg-[#006d70] transition-colors cursor-pointer"
          >
            Khôi phục tiến trình
          </button>
        </div>
      )}

      <AIGenHeaderBar
        activeMainTab={activeMainTab}
        onTabChange={setActiveMainTab}
        historyCount={history.generationHistory.length}
        activePreset={activePreset}
        onApplyPreset={applyPreset}
      />

      {activeMainTab === 'history' ? (
        <GenerationHistoryDrawer
          history={history.generationHistory.map((h) => {
            if (h.documentName && !h.documentName.startsWith('Tài liệu #')) return h;
            const matchedDoc = docs.documents.find((d) => d.id === h.documentId);
            return matchedDoc ? { ...h, documentName: matchedDoc.name } : h;
          })}
          onRestoreConfig={(record) => {
            docs.setSelectedBook(record.documentId);
            docs.setSelectedChapters(record.chapters);
            setBloomDistribution(record.bloomDistribution);
            setPedagogicalPrompt(record.pedagogicalPrompt || '');
            setSelectedDomain(record.domain || 'auto');
            if (record.blueprint && record.isCustomBlueprint) {
              setBlueprint(record.blueprint);
              setIsCustomBlueprint(true);
            } else {
              setIsCustomBlueprint(false);
            }
            setActiveMainTab('generate');
            onShowToast('info', 'Đã tải cấu hình', `Đã áp dụng cấu hình từ ${record.documentName}.`);
          }}
          onApplyQuestions={(questions) => {
            onGenerateSuccess(questions);
            onShowToast('success', 'Đã nạp bộ câu hỏi', `Đã nạp ${questions.length} câu hỏi vào Kiểm duyệt.`);
            onNavigate('review');
          }}
          onOpenInStudio={(questions) => {
            onGenerateSuccess(questions);
            onShowToast('success', 'Đã mở Studio Đề thi', `Đã nạp thẳng ${questions.length} câu hỏi vào Studio.`);
            onNavigate('bank');
          }}
          onAssignToStudyGroup={(record) => setAssignHistoryRecord(record)}
          onDeleteRecord={history.deleteHistoryRecord}
          onNavigateToGenerate={() => setActiveMainTab('generate')}
        />
      ) : (
        <GenerationConfigPanel
          selectedBook={docs.selectedBook}
          selectedBooks={docs.selectedBooks}
          focusedBookId={docs.focusedBookId || docs.selectedBook}
          onFocusBook={docs.setFocusedBookId}
          onSwitchBookVersion={docs.handleSwitchBookVersion}
          resolvedDocsById={docs.resolvedDocsById}
          chaptersGroupedByDocument={docs.chaptersGroupedByDocument}
          onRemoveBook={docs.handleRemoveBook}
          subscriptionInfo={subscriptionInfo}
          selectedDocument={docs.selectedDocument}
          isLoadingDocuments={docs.isLoadingDocuments}
          sharedDocuments={docs.sharedDocuments}
          myDocuments={docs.myDocuments}
          chaptersList={docs.chaptersList}
          filteredChapters={docs.filteredChapters}
          selectedChapters={docs.selectedChapters}
          chapterSearchQuery={docs.chapterSearchQuery}
          onChapterSearchChange={docs.setChapterSearchQuery}
          onToggleChapter={docs.handleToggleChapter}
          onToggleChaptersBatch={docs.handleToggleChaptersBatch}
          onSelectAllChapters={docs.handleSelectAllChapters}
          onOpenLibraryModal={(tab) => { setLibraryModalTab(tab); setIsLibraryModalOpen(true); }}
          onNavigateUpload={() => onNavigate('upload')}
          onViewOriginalDocument={docs.handleViewOriginalDocument}
          bloomDistribution={bloomDistribution}
          onBloomDistributionChange={setBloomDistribution}
          totalQuestions={totalQuestions}
          pedagogicalPrompt={pedagogicalPrompt}
          onPedagogicalPromptChange={setPedagogicalPrompt}
          domain={selectedDomain}
          onDomainChange={setSelectedDomain}
          preflightStats={docs.preflightStats}
          isGenerating={job.isGenerating}
          onStartGenerate={() => void job.handleStartGenerate()}
          blueprint={blueprint}
          isCustomBlueprint={isCustomBlueprint}
          defaultBloomRatio={defaultBloomRatio}
          onDefaultBloomRatioChange={setDefaultBloomRatio}
          onSelectBlueprintMode={setIsCustomBlueprint}
          onResetBlueprint={() => {
            setIsCustomBlueprint(false);
            onShowToast('info', 'Đã quay về chế độ Ma trận Bloom', 'Sinh câu hỏi theo tỷ lệ 4 mức Bloom.');
          }}
          onOpenBlueprintModal={() => setIsBlueprintModalOpen(true)}
        />
      )}

      <ExamBlueprintModal
        isOpen={isBlueprintModalOpen}
        onClose={() => setIsBlueprintModalOpen(false)}
        blueprint={blueprint}
        defaultBloomRatio={defaultBloomRatio}
        onSaveBlueprint={(newBp) => {
          setBlueprint({ ...newBp, isCustom: true, defaultBloomRatio });
          setIsCustomBlueprint(true);
          const totalQ = newBp.sections.reduce((acc, s) => acc + (s.totalQuestions || 0), 0);
          onShowToast('success', 'Đã cập nhật cấu trúc đề', `Đề thi gồm ${newBp.sections.length} phần với ${totalQ} câu hỏi.`);
        }}
      />

      <TextbookLibraryModal
        isOpen={isLibraryModalOpen}
        onClose={() => setIsLibraryModalOpen(false)}
        libraryModalTab={libraryModalTab}
        onTabChange={setLibraryModalTab}
        librarySearchQuery={librarySearchQuery}
        onSearchChange={setLibrarySearchQuery}
        myDocuments={docs.myDocuments}
        sharedDocuments={docs.sharedDocuments}
        selectedBook={docs.selectedBook}
        selectedBooks={docs.selectedBooks}
        onSelectBook={(doc) => { docs.handleSelectBook(doc); setIsLibraryModalOpen(false); }}
        onNavigateUpload={() => { setIsLibraryModalOpen(false); onNavigate('upload'); }}
      />

      {docs.previewDocumentFile && (
        <DocumentPreviewModal
          isOpen={Boolean(docs.previewDocumentFile)}
          fileUrl={docs.previewDocumentFile.url}
          fileName={docs.previewDocumentFile.name}
          fileSize={docs.previewDocumentFile.size}
          fileType={docs.previewDocumentFile.type}
          allowDownload={docs.previewDocumentFile.allowDownload ?? true}
          onClose={() => docs.setPreviewDocumentFile(null)}
          onDownload={() => void downloadFileSafely(docs.previewDocumentFile!.name, docs.previewDocumentFile!.url, onShowToast)}
        />
      )}

      <AssignToStudyGroupModal
        isOpen={Boolean(assignHistoryRecord)}
        onClose={() => setAssignHistoryRecord(null)}
        currentUser={currentUser ?? null}
        questions={assignHistoryRecord?.questions || []}
        defaultTitle={assignHistoryRecord?.documentName ? `Đề ôn tập - ${assignHistoryRecord.documentName}` : 'Bài kiểm tra ôn tập'}
        onShowToast={onShowToast}
      />
    </div>
  );
};
