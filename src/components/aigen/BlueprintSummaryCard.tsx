import React from 'react';
import { Sparkles } from 'lucide-react';
import { ExamBlueprint, QUESTION_TYPES_CATALOG } from '../../types/examBlueprint';
import { getAnswerModeMeta, resolveSectionAnswerMode } from '../../utils/examPartitionUtils';

interface BlueprintSummaryCardProps {
  blueprint?: ExamBlueprint;
  blueprintTotal: number;
  onOpenBlueprintModal?: () => void;
}

export const BlueprintSummaryCard: React.FC<BlueprintSummaryCardProps> = ({
  blueprint,
  blueprintTotal,
  onOpenBlueprintModal,
}) => (
  <div className="p-3.5 rounded-xl bg-purple-50/40 border border-purple-200 space-y-2.5">
    <div className="flex items-center justify-between gap-2 flex-wrap">
      <div>
        <div className="text-xs font-bold text-slate-900">
          {blueprint?.title || 'Đề thi Đa phần Chuẩn hóa'}
        </div>
        <div className="text-xs text-slate-600">
          {blueprint?.sections?.length || 1} phần thi • {blueprintTotal} câu • {blueprint?.durationMinutes || 60} phút
        </div>
      </div>
      {onOpenBlueprintModal && (
        <button
          data-testid="aigen-config-blueprint-btn"
          type="button"
          onClick={onOpenBlueprintModal}
          className="h-8 px-3 rounded-xl bg-purple-600 hover:bg-purple-700 text-white text-xs font-bold shadow-sm transition-colors flex items-center gap-1.5 cursor-pointer"
        >
          <Sparkles className="w-3.5 h-3.5" />
          <span>Chỉnh cấu trúc đề</span>
        </button>
      )}
    </div>

    <div className="space-y-1.5">
      {(blueprint?.sections || []).map((sec, sIdx) => {
        const meta = QUESTION_TYPES_CATALOG.find((c) => c.type === sec.questionType);
        const secMode = resolveSectionAnswerMode(sec, blueprint?.examStandard || 'UNIVERSITY_ABCD');
        const modeMeta = getAnswerModeMeta(secMode);
        const hasOverride = Boolean(sec.bloomDistribution);
        return (
          <div
            key={sec.id || sIdx}
            className="px-3 py-2 rounded-lg bg-white border border-purple-100 flex items-center justify-between gap-2 text-xs"
          >
            <div className="min-w-0">
              <div className="font-bold text-slate-800 truncate">{sec.title}</div>
              <div className="text-xs text-slate-600 flex items-center gap-1.5 flex-wrap mt-0.5">
                <span>{meta?.label || sec.questionType}</span>
                <span className={`px-1.5 py-0.5 rounded border font-bold text-xs ${modeMeta.badgeClass}`}>
                  {modeMeta.badgeLabel}
                </span>
                {hasOverride && (
                  <span className="px-1.5 py-0.5 rounded bg-purple-50 text-purple-700 border border-purple-200 font-semibold text-xs">
                    Bloom riêng: {(sec.bloomDistribution as any).nhanBiet}/{(sec.bloomDistribution as any).thongHieu}/{(sec.bloomDistribution as any).vanDung}/{(sec.bloomDistribution as any).phanTich}%
                  </span>
                )}
              </div>
            </div>
            <div className="text-right shrink-0 font-mono text-xs font-bold text-purple-700">
              {sec.totalQuestions} câu • {(sec.totalQuestions * sec.scorePerQuestion).toFixed(2)}đ
            </div>
          </div>
        );
      })}
    </div>
  </div>
);
