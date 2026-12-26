import React from 'react';
import { FileText, Layers, Plus, Sliders, X } from 'lucide-react';
import { Question, QuestionType } from '../../types';
import { ExamStandardMode } from '../../types/examBlueprint';
import { CustomExamPaperConfig } from '../../types/examPaperConfig';
import { QUESTION_TYPE_OPTIONS } from '../../utils/questionConversionUtils';
import { AccessibleModal } from '../common/AccessibleModal';
import { SectionCardItem } from './SectionCardItem';
import { SectionLayoutSettingsTab } from './SectionLayoutSettingsTab';
import { distribute10Points, useSectionStructureDraft } from './useSectionStructureDraft';

export { distribute10Points };

export interface SectionStructureModalProps {
  isOpen: boolean;
  onClose: () => void;
  questions: Question[];
  onApplyQuestions: (updated: Question[], toastMsg?: string) => void;
  examStandard: ExamStandardMode;
  onExamStandardChange: (std: ExamStandardMode) => void;
  paperConfig: CustomExamPaperConfig;
  onPaperConfigChange: (cfg: CustomExamPaperConfig) => void;
  subjectName?: string;
  initialFocusSectionKey?: string | null;
}

export const SectionStructureModal: React.FC<SectionStructureModalProps> = (props) => {
  const { isOpen, onClose } = props;
  const draft = useSectionStructureDraft(props);
  const modalBodyRef = React.useRef<HTMLDivElement>(null);

  const handleContainerDragOverAutoScroll = (e: React.DragEvent<HTMLDivElement>) => {
    if (draft.dragSecIdx === null && !draft.dragQuestionId) return;
    const box = modalBodyRef.current;
    if (!box) return;
    const rect = box.getBoundingClientRect();
    const edgeZone = 85;
    if (e.clientY - rect.top < edgeZone) {
      box.scrollTop = Math.max(0, box.scrollTop - 22);
    } else if (rect.bottom - e.clientY < edgeZone) {
      box.scrollTop = Math.min(box.scrollHeight, box.scrollTop + 22);
    }
  };

  return (
    <AccessibleModal
      isOpen={isOpen}
      onClose={onClose}
      dataTestId="qbank-structure-modal"
      zIndexClass="z-modal"
      title="Quản lý cấu trúc đề thi"
      panelClassName="bg-white rounded-2xl shadow-2xl border border-slate-200 w-full max-w-4xl max-h-[90vh] flex flex-col overflow-hidden"
    >
      {/* Modal Header */}
      <div className="px-5 py-4 bg-slate-50 border-b border-slate-200 flex items-center justify-between gap-3">
        <div className="flex items-center gap-2.5 min-w-0">
          <div className="w-9 h-9 rounded-xl bg-emerald-100 text-emerald-700 flex items-center justify-center shrink-0">
            <Sliders className="w-5 h-5" />
          </div>
          <div className="min-w-0">
            <h3 className="text-sm sm:text-base font-bold text-slate-900 truncate">
              {draft.isSingleSectionMode
                ? `Tinh chỉnh Phần: ${draft.focusedSectionObj?.title}`
                : 'Quản lý Cấu trúc Toàn đề, Thứ tự Phần & Khung Đề'}
            </h3>
            <p className="text-xs text-slate-500 truncate">
              {draft.isSingleSectionMode
                ? 'Đổi tên, đổi dạng, gán điểm, đặt dòng chấm và sắp xếp câu trong phần này'
                : 'Sắp xếp thứ tự Phần bằng kéo thả hoặc nút ↑/↓, thêm phần mới và chỉnh khung A4'}
            </p>
          </div>
        </div>
        <button
          data-testid="qbank-structure-close-x-btn"
          type="button"
          onClick={onClose}
          aria-label="Đóng hộp thoại cấu trúc đề"
          className="h-9 w-9 inline-flex items-center justify-center rounded-xl text-slate-500 hover:text-slate-800 hover:bg-slate-200 cursor-pointer shrink-0"
        >
          <X className="w-5 h-5" />
        </button>
      </div>

      {/* 2 Tabs or Single-Section Focus Banner */}
      <div className="px-5 pt-3 pb-2 border-b border-slate-200 bg-white flex flex-wrap items-center justify-between gap-2">
        {draft.isSingleSectionMode ? (
          <div className="flex flex-wrap items-center gap-2">
            <span className="px-2.5 py-1 rounded-lg bg-teal-50 text-[#006d70] border border-teal-200 text-xs font-bold">
              Chế độ Chỉnh riêng Phần ({draft.focusedSectionObj?.questions.length} câu)
            </span>
            <button
              data-testid="qbank-struct-show-all-sections-btn"
              type="button"
              onClick={() => draft.setFocusedSectionKey(null)}
              className="text-xs font-semibold text-slate-600 hover:text-[#008689] hover:underline cursor-pointer"
            >
              ← Mở Cấu trúc Toàn đề ({draft.sections.length} phần)
            </button>
          </div>
        ) : (
          <div className="flex items-center gap-1.5 bg-slate-100 p-1 rounded-xl">
            <button
              data-testid="qbank-structure-tab-sections-btn"
              type="button"
              onClick={() => draft.setActiveTab('sections')}
              className={`px-2.5 py-1.5 rounded-lg text-[11px] font-bold flex items-center gap-1.5 cursor-pointer ${
                draft.activeTab === 'sections' ? 'bg-white text-emerald-700 shadow-sm' : 'text-slate-600'
              }`}
            >
              <Layers className="w-3.5 h-3.5" />
              <span>Các Phần &amp; Câu hỏi ({draft.sections.length} phần • {draft.draftQuestions.length} câu)</span>
            </button>
            <button
              data-testid="qbank-structure-tab-layout-btn"
              type="button"
              onClick={() => draft.setActiveTab('layout')}
              className={`px-2.5 py-1.5 rounded-lg text-[11px] font-bold flex items-center gap-1.5 cursor-pointer ${
                draft.activeTab === 'layout' ? 'bg-white text-emerald-700 shadow-sm' : 'text-slate-600'
              }`}
            >
              <FileText className="w-3.5 h-3.5" />
              <span>Khung Đề, Trộn Mã &amp; Điểm</span>
            </button>
          </div>
        )}
        {draft.pointsSummary.hasExplicitPoints && (
          <span className="text-[11px] font-bold px-2.5 py-1 rounded-lg bg-emerald-50 text-emerald-700 border border-emerald-200">
            Tổng điểm hiện tại: {draft.pointsSummary.totalPoints} điểm
          </span>
        )}
      </div>

      {/* Body */}
      <div
        ref={modalBodyRef}
        onDragOver={handleContainerDragOverAutoScroll}
        className="p-5 overflow-y-auto flex-1 space-y-4"
      >
        {draft.activeTab === 'sections' ? (
          <>
            <div className="space-y-3">
              {draft.visibleSections.map((sec) => {
                const sIdx = Math.max(0, draft.sections.findIndex((item) => item.key === sec.key));
                return (
                  <SectionCardItem
                    key={sec.key}
                    sec={sec}
                    sIdx={sIdx}
                    totalSections={draft.sections.length}
                    isSingleSectionMode={draft.isSingleSectionMode}
                    draftExamStandard={draft.draftExamStandard}
                    editingSecTitleKey={draft.editingSecTitleKey}
                    draftSecTitle={draft.draftSecTitle}
                    setEditingSecTitleKey={draft.setEditingSecTitleKey}
                    setDraftSecTitle={draft.setDraftSecTitle}
                    commitRenamedSection={draft.commitRenamedSection}
                    batchType={draft.batchTypeMap[sec.key]}
                    batchMode={draft.batchModeMap[sec.key]}
                    batchPts={draft.batchPtsMap[sec.key]}
                    batchLines={draft.batchLinesMap[sec.key]}
                    onBatchTypeChange={(s, nextType, nextMode) => {
                      draft.setBatchTypeMap((p) => ({ ...p, [s.key]: nextType }));
                      draft.setBatchModeMap((p) => ({ ...p, [s.key]: nextMode }));
                      draft.applySectionTypeAndMode(s, nextType, nextMode);
                    }}
                    onBatchModeChange={(s, nextType, nextMode) => {
                      draft.setBatchModeMap((p) => ({ ...p, [s.key]: nextMode }));
                      draft.applySectionTypeAndMode(s, nextType, nextMode);
                    }}
                    onBatchPtsChange={(s, val) => {
                      draft.setBatchPtsMap((p) => ({ ...p, [s.key]: val }));
                      draft.applySectionPoints(s, val);
                    }}
                    onBatchLinesChange={(s, val) => {
                      draft.setBatchLinesMap((p) => ({ ...p, [s.key]: val }));
                      draft.applySectionLines(s, val);
                    }}
                    isExpanded={draft.isSingleSectionMode || draft.expandedSecKey === sec.key}
                    onToggleExpand={() => draft.setExpandedSecKey(draft.expandedSecKey === sec.key ? null : sec.key)}
                    dragSecIdx={draft.dragSecIdx}
                    dragOverSecIdx={draft.dragOverSecIdx}
                    setDragSecIdx={draft.setDragSecIdx}
                    setDragOverSecIdx={draft.setDragOverSecIdx}
                    reorderSectionTo={draft.reorderSectionTo}
                    handleMoveSection={draft.handleMoveSection}
                    handleAddQuestionToSection={draft.handleAddQuestionToSection}
                    handleDeleteSection={draft.handleDeleteSection}
                    dragQuestionId={draft.dragQuestionId}
                    dragOverQuestionId={draft.dragOverQuestionId}
                    setDragQuestionId={draft.setDragQuestionId}
                    setDragOverQuestionId={draft.setDragOverQuestionId}
                    handleDropQuestion={draft.handleDropQuestion}
                    handleMoveQuestionInside={draft.handleMoveQuestionInside}
                  />
                );
              })}
            </div>

            {!draft.isSingleSectionMode && (
              <div className="p-3.5 rounded-xl border border-dashed border-teal-300 bg-teal-50/40 flex flex-wrap items-center gap-2 text-xs">
                <input
                  data-testid="qbank-struct-new-sec-name-input"
                  type="text"
                  value={draft.newSectionName}
                  onChange={(e) => draft.setNewSectionName(e.target.value)}
                  placeholder="Tên phần mới (VD: PHẦN III: BÀI TẬP TỰ LUẬN NÂNG CAO)..."
                  className="flex-1 min-w-[200px] h-8 px-3 rounded-lg border border-teal-200 bg-white font-semibold"
                />
                <select
                  data-testid="qbank-struct-new-sec-type-select"
                  value={draft.newSectionType}
                  onChange={(e) => draft.setNewSectionType(e.target.value as QuestionType)}
                  className="h-8 px-2.5 rounded-lg border border-teal-200 bg-white font-semibold"
                >
                  {QUESTION_TYPE_OPTIONS.map((opt) => (
                    <option key={opt.value} value={opt.value}>{opt.shortLabel}</option>
                  ))}
                </select>
                <button
                  type="button"
                  data-testid="qbank-struct-add-section-btn"
                  onClick={draft.handleAddNewSection}
                  className="px-3 py-1.5 rounded-lg bg-[#008689] hover:bg-[#006d70] text-white text-[11px] font-bold inline-flex items-center gap-1.5 shadow-sm cursor-pointer"
                >
                  <Plus className="w-3.5 h-3.5" />
                  <span>Thêm Phần mới</span>
                </button>
              </div>
            )}
          </>
        ) : (
          <SectionLayoutSettingsTab
            draftExamStandard={draft.draftExamStandard}
            setDraftExamStandard={draft.setDraftExamStandard}
            draftPaperConfig={draft.draftPaperConfig}
            setDraftPaperConfig={draft.setDraftPaperConfig}
            totalPoints={draft.pointsSummary.totalPoints}
            onDistribute10Points={draft.handleDistribute10Points}
          />
        )}
      </div>

      {/* Footer */}
      <div className="px-5 py-3.5 bg-slate-50 border-t border-slate-200 flex items-center justify-end gap-2.5">
        <button
          type="button"
          data-testid="qbank-structure-cancel-btn"
          onClick={onClose}
          className="px-3.5 py-1.5 rounded-xl bg-white hover:bg-slate-100 border border-slate-200 text-slate-700 text-xs font-semibold cursor-pointer"
        >
          Hủy
        </button>
        <button
          type="button"
          data-testid="qbank-structure-done-btn"
          onClick={draft.handleSaveAndClose}
          className="px-4 py-1.5 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-bold shadow-sm cursor-pointer"
        >
          Lưu thay đổi
        </button>
      </div>
    </AccessibleModal>
  );
};
