/**
 * Nguồn chuẩn duy nhất cho chuẩn hóa số câu hỏi & hậu kiểm sinh đề (Đợt 2 — Lỗi 1).
 *
 * Quy tắc:
 * - Nếu chỉ có `questionCount` mà không có typed counts (`mcqCount`, `essayCount`, ...)
 *   hoặc `sections`: gán rõ `mcqCount = questionCount` và đánh dấu `shouldOverrideStaleBlueprint = true`
 *   để KHÔNG bao giờ kế thừa số câu mặc định 20/40 từ state/blueprint cũ.
 * - Nếu có typed counts hoặc `sections` mà thiếu `questionCount`: lấy tổng thực tế của chúng.
 * - Nếu không nêu bất kỳ số câu nào: giữ mặc định hợp lệ 20 câu (trắc nghiệm).
 * - Hậu kiểm sau sinh: so sánh `requested` vs `actual`, cảnh báo rõ ràng nếu lệch.
 */

export interface BloomRatioSpec {
  know: number;
  understand: number;
  apply: number;
  analyze: number;
}

export interface BloomDistributionSpec {
  nhanBiet: number;
  thongHieu: number;
  vanDung: number;
  phanTich: number;
}

export interface RawExamGenerateCountInput {
  questionCount?: number | string | null;
  mcqCount?: number | string | null;
  essayCount?: number | string | null;
  trueFalseCount?: number | string | null;
  shortAnswerCount?: number | string | null;
  matchingCount?: number | string | null;
  sections?: Array<{ totalQuestions?: number; total_questions?: number }> | null;
  bloomRatio?: Partial<BloomRatioSpec> | null;
  staleCustomBlueprintTotal?: number | null;
  defaultQuestionCount?: number;
}

export interface NormalizedExamGenerateCounts {
  questionCount: number;
  mcqCount?: number;
  essayCount?: number;
  trueFalseCount?: number;
  shortAnswerCount?: number;
  matchingCount?: number;
  hasExplicitCount: boolean;
  hasExplicitTypedCounts: boolean;
  hasExplicitSections: boolean;
  shouldOverrideStaleBlueprint: boolean;
  bloomDistribution: BloomDistributionSpec;
}

function toPositiveIntOrUndefined(raw: unknown): number | undefined {
  if (raw === undefined || raw === null || raw === '') return undefined;
  const n = Number(raw);
  if (!Number.isFinite(n) || n <= 0) return undefined;
  return Math.round(n);
}

function toNonNegIntOrUndefined(raw: unknown): number | undefined {
  if (raw === undefined || raw === null || raw === '') return undefined;
  const n = Number(raw);
  if (!Number.isFinite(n) || n < 0) return undefined;
  return Math.round(n);
}

export function allocateBloomCounts(
  total: number,
  ratio?: Partial<BloomRatioSpec> | null
): BloomDistributionSpec {
  const safeTotal = Math.max(0, Math.round(total));
  const r = {
    know: Number(ratio?.know ?? 30),
    understand: Number(ratio?.understand ?? 40),
    apply: Number(ratio?.apply ?? 20),
    analyze: Number(ratio?.analyze ?? 10),
  };
  const sum = r.know + r.understand + r.apply + r.analyze || 100;
  if (safeTotal === 0) {
    return { nhanBiet: 0, thongHieu: 0, vanDung: 0, phanTich: 0 };
  }
  const nb = sum === safeTotal ? r.know : Math.round((safeTotal * r.know) / sum);
  const th = sum === safeTotal ? r.understand : Math.round((safeTotal * r.understand) / sum);
  const vd = sum === safeTotal ? r.apply : Math.round((safeTotal * r.apply) / sum);
  const pt = Math.max(0, safeTotal - nb - th - vd);
  return { nhanBiet: nb, thongHieu: th, vanDung: vd, phanTich: pt };
}

export function normalizeExamGenerateConfig(
  input: RawExamGenerateCountInput
): NormalizedExamGenerateCounts {
  const rawQ = toPositiveIntOrUndefined(input.questionCount);
  const mcq = toNonNegIntOrUndefined(input.mcqCount);
  const essay = toNonNegIntOrUndefined(input.essayCount);
  const tf = toNonNegIntOrUndefined(input.trueFalseCount);
  const shortA = toNonNegIntOrUndefined(input.shortAnswerCount);
  const matching = toNonNegIntOrUndefined(input.matchingCount);

  const sections = Array.isArray(input.sections) ? input.sections : [];
  const sectionsSum = sections.reduce(
    (s, sec) => s + (Number(sec?.totalQuestions ?? sec?.total_questions) || 0),
    0
  );
  const hasExplicitSections = sections.length > 0 && sectionsSum > 0;
  const typedSum = (mcq || 0) + (essay || 0) + (tf || 0) + (shortA || 0) + (matching || 0);
  const hasExplicitTypedCounts =
    mcq !== undefined ||
    essay !== undefined ||
    tf !== undefined ||
    shortA !== undefined ||
    matching !== undefined;

  const fallbackDefault = Math.max(1, Math.round(Number(input.defaultQuestionCount ?? 20)));
  const resolvedTotal = rawQ ?? (hasExplicitSections ? sectionsSum : typedSum > 0 ? typedSum : fallbackDefault);
  const hasExplicitCount = rawQ !== undefined || hasExplicitSections || typedSum > 0;
  const resolvedMcq =
    !hasExplicitSections && !hasExplicitTypedCounts ? resolvedTotal : mcq;
  const staleTotal = Number(input.staleCustomBlueprintTotal || 0);
  const shouldOverrideStaleBlueprint =
    hasExplicitCount && !hasExplicitSections && !hasExplicitTypedCounts && (staleTotal <= 0 || staleTotal !== resolvedTotal);

  return {
    questionCount: resolvedTotal,
    ...(resolvedMcq !== undefined ? { mcqCount: resolvedMcq } : {}),
    ...(essay !== undefined ? { essayCount: essay } : {}),
    ...(tf !== undefined ? { trueFalseCount: tf } : {}),
    ...(shortA !== undefined ? { shortAnswerCount: shortA } : {}),
    ...(matching !== undefined ? { matchingCount: matching } : {}),
    hasExplicitCount,
    hasExplicitTypedCounts,
    hasExplicitSections,
    shouldOverrideStaleBlueprint,
    bloomDistribution: allocateBloomCounts(resolvedTotal, input.bloomRatio),
  };
}

export interface GenerationCountOutcome {
  matched: boolean;
  requested: number;
  actual: number;
  warningMessage: string;
}

export function evaluateGenerationCountOutcome(
  requested: number,
  actual: number
): GenerationCountOutcome {
  const req = Math.max(0, Math.round(Number(requested || 0)));
  const act = Math.max(0, Math.round(Number(actual || 0)));
  if (req <= 0 || req === act) {
    return { matched: true, requested: req, actual: act, warningMessage: '' };
  }
  return {
    matched: false,
    requested: req,
    actual: act,
    warningMessage: `Số câu thực tế (${act} câu) chưa khớp với yêu cầu (${req} câu). Vui lòng kiểm tra lại trước khi duyệt hoặc xuất đề.`,
  };
}
