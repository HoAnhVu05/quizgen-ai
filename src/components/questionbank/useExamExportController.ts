import { useEffect, useState } from 'react';
import { Question, UserProfile } from '../../types';
import { ExamStandardMode, PartNumberingMode } from '../../types/examBlueprint';
import { CustomExamPaperConfig } from '../../types/examPaperConfig';
import {
  detectExamLanguage,
  ExamLanguage,
  partitionExamQuestions,
  resolveQuestionAnswerMode,
} from '../../utils/examPartitionUtils';
import { runCommand } from '../../services/quantaCommandRegistry';
import { cleanMathForPlainText } from '../../utils/vietnameseFontUtils';
import { getCachedSystemConfig } from '../../utils/systemConfig';
import { ExamVariantQuestion } from './types';
import { ExportActionType, ExportConfirmConfig } from './ExportConfigModal';
import { SavedExamItem } from './types';
import { triggerExamBlobDownload } from './useSavedExamsStore';

interface UseExamExportControllerParams {
  currentUser?: UserProfile | null;
  availableCodes: string[];
  activeExamCode: string;
  targetExamQuestions: Question[];
  activeVariantQuestions: ExamVariantQuestion[];
  examVariants: Record<string, ExamVariantQuestion[]>;
  universityName: string;
  facultyName: string;
  subjectName: string;
  selectedSubject: string;
  examTitle: string;
  examDuration: number;
  examStandard: ExamStandardMode;
  partNumberingMode: PartNumberingMode;
  exportPartScope: 'all' | 'separate_sheets' | 'omr' | 'written';
  setExportPartScope: (s: 'all' | 'separate_sheets' | 'omr' | 'written') => void;
  examLanguageMode: 'auto' | ExamLanguage;
  customPaperConfig: CustomExamPaperConfig;
  saveExamToStorageAndApi: (fmt: string) => Promise<SavedExamItem | null>;
  onShowToast: (type: 'success' | 'info' | 'warning' | 'error', title: string, message: string) => void;
}

export function useExamExportController(p: UseExamExportControllerParams) {
  const [isExporting, setIsExporting] = useState<string | null>(null);
  const [showQtiMaintenanceModal, setShowQtiMaintenanceModal] = useState(false);
  const [pendingExportAction, setPendingExportAction] = useState<ExportActionType | null>(null);
  const [activePrintJob, setActivePrintJob] = useState<{
    codes: string[];
    includeAnswerKey: boolean;
    includeExplanation: boolean;
    variants: Record<string, ExamVariantQuestion[]>;
  } | null>(null);

  const handlePrintExamPaper = () => {
    if (p.activeVariantQuestions.length === 0) {
      p.onShowToast('warning', 'Không có câu hỏi để in', 'Vui lòng nạp hoặc tạo câu hỏi trước khi in tờ đề.');
      return;
    }
    setPendingExportAction('print');
  };

  useEffect(() => {
    if (!activePrintJob) return;
    const timer = setTimeout(() => {
      const sourceEl = document.getElementById('quizgen-multi-print-source') || document.getElementById('printable-exam-paper');
      if (!sourceEl) {
        setActivePrintJob(null);
        return;
      }
      let printMount = document.getElementById('quizgen-dedicated-print-mount');
      if (!printMount) {
        printMount = document.createElement('div');
        printMount.id = 'quizgen-dedicated-print-mount';
        document.body.appendChild(printMount);
      }
      const clonedPrintContent = sourceEl.cloneNode(true) as HTMLElement;
      clonedPrintContent.classList.remove('hidden');
      printMount.replaceChildren(...Array.from(clonedPrintContent.childNodes));
      document.body.classList.add('quizgen-printing-exam');

      let cleaned = false;
      const cleanUp = () => {
        if (cleaned) return;
        cleaned = true;
        document.body.classList.remove('quizgen-printing-exam');
        if (printMount && printMount.parentNode) printMount.parentNode.removeChild(printMount);
        window.removeEventListener('afterprint', cleanUp);
        setActivePrintJob(null);
      };
      window.addEventListener('afterprint', cleanUp);
      window.print();
      setTimeout(cleanUp, 3000);
    }, 180);
    return () => clearTimeout(timer);
  }, [activePrintJob]);

  const currentSubject =
    p.subjectName ||
    (p.selectedSubject !== 'all'
      ? p.selectedSubject.replace(/\.[^/.]+$/, '')
      : p.targetExamQuestions[0]?.textbookName?.replace(/\.[^/.]+$/, '') || 'Chưa đặt tên học phần');

  const handleDownloadAnswerKey = () => {
    const lines = [
      `QUIZGEN AI — BẢNG ĐÁP ÁN CHẤM THI & GIẢI THÍCH CHI TIẾT (${p.availableCodes.length} MÃ ĐỀ: ${p.availableCodes.join(', ')})`,
      `Đơn vị: ${p.universityName || 'TRƯỜNG ĐẠI HỌC GIAO THÔNG VẬN TẢI TP.HCM (UTH)'} — ${p.facultyName || 'KHOA CÔNG NGHỆ THÔNG TIN'}`,
      `Kỳ thi: ${p.examTitle}`,
      `Học phần: ${currentSubject}`,
      `Giảng viên: ${p.currentUser?.academicTitle || ''} ${p.currentUser?.fullName || 'Giảng viên'}`,
      `Ngày xuất: ${new Date().toLocaleString('vi-VN')}`,
      '========================================================================',
      'I. BẢNG ĐÁP ÁN NHANH THEO MÃ ĐỀ:',
      `Câu\t${p.availableCodes.map((c) => `Mã ${c}`).join('\t')}`,
      ...p.targetExamQuestions.map(
        (_, i) => `Câu ${i + 1}\t  ${p.availableCodes.map((c) => p.examVariants[c]?.[i]?.correctLabel || '-').join('\t  ')}`
      ),
      `\r\n========================================================================`,
      `II. LỜI GIẢI CHI TIẾT (THEO MÃ ĐỀ ĐANG CHỌN ${p.activeExamCode}):`,
      ...p.activeVariantQuestions.map((q, i) => {
        const rubricStr = q.essayRubric?.length
          ? `\r\n- Thang điểm Rubric: ${q.essayRubric.map((r) => `${cleanMathForPlainText(r.step)} (${r.score}đ)`).join('; ')}`
          : '';
        const sampleStr = q.sampleAnswer ? `\r\n- Bài giải mẫu: ${cleanMathForPlainText(q.sampleAnswer)}` : '';
        const tfStr = q.statements?.length
          ? `\r\n- Chi tiết ý Đúng/Sai: ${q.statements.map((s, idx) => `${s.label || String.fromCharCode(97 + idx)}) ${cleanMathForPlainText(s.text)} [${s.isCorrect ? 'ĐÚNG' : 'SAI'}]`).join(' | ')}`
          : '';
        const matchStr = q.matchingPairs?.length
          ? `\r\n- Cặp ghép nối: ${q.matchingPairs.map((mp, idx) => `${idx + 1}. ${cleanMathForPlainText(mp.leftText)} ↔ ${cleanMathForPlainText(mp.rightText)}`).join(' | ')}`
          : '';
        return `Câu ${i + 1} (Đáp án đúng: ${q.correctLabel}) [${q.bloomLevel}]:\r\n- Câu hỏi: ${cleanMathForPlainText(q.question)}${tfStr}${matchStr}${sampleStr}${rubricStr}\r\n- Giải thích: ${cleanMathForPlainText(q.explanation || '')}\r\n`;
      }),
    ].join('\r\n');

    const blob = new Blob(['\uFEFF' + lines], { type: 'text/plain;charset=utf-8' });
    triggerExamBlobDownload(blob, `QuizGen_AI_DapAn_${p.availableCodes.length}MaDe_${Date.now()}.txt`);
    p.onShowToast(
      'success',
      `Đã tải Bảng Đáp Án Chấm Thi (${p.availableCodes.length} Mã đề)`,
      `Tệp đáp án tổng hợp của ${p.availableCodes.length} mã đề (${p.availableCodes.join(', ')}) kèm lời giải đã được tải xuống.`
    );
  };

  const handleExportOmrOnly = async (overrideOmrMode?: 'single_shared' | 'per_variant'): Promise<boolean> => {
    if (p.targetExamQuestions.length === 0) {
      p.onShowToast('warning', 'Chưa có câu hỏi', 'Không có câu hỏi đã duyệt nào để xuất phiếu OMR.');
      return false;
    }
    setIsExporting('omr');
    try {
      const resolvedOmrMode = overrideOmrMode || (p.availableCodes.length > 1 ? 'single_shared' : 'per_variant');
      const filename = `QuizGen_AI_Phieu_OMR_${p.availableCodes[0] || '101'}_${Date.now()}.pdf`;
      const exportRes = await runCommand('exam.export', {
        bankAction: 'export',
        mode: 'api',
        executeApi: true,
        format: 'omr',
        examTitle: p.examTitle,
        userId: p.currentUser?.id,
        filename,
        payload: {
          format: 'omr',
          examCode: p.activeExamCode || p.availableCodes[0] || '101',
          selectedCodes: p.availableCodes,
          omrMode: resolvedOmrMode,
          sharedBlankCode: resolvedOmrMode === 'single_shared',
          universityName: p.universityName,
          facultyName: p.facultyName,
          subjectName: currentSubject,
          examTitle: p.examTitle,
          durationMinutes: p.examDuration,
          examStandard: p.examStandard,
          partNumberingMode: p.partNumberingMode,
          includeOmrSheet: true,
          config: {
            universityName: p.universityName,
            facultyName: p.facultyName,
            subjectName: currentSubject,
            examTitle: p.examTitle,
            durationMinutes: p.examDuration,
            examCode: p.activeExamCode || p.availableCodes[0] || '101',
            examCodes: p.availableCodes,
            selectedCodes: p.availableCodes,
            examStandard: p.examStandard,
            partNumberingMode: p.partNumberingMode,
            includeOmrSheet: true,
            omrMode: resolvedOmrMode,
            format: 'omr',
          },
          questions: p.activeVariantQuestions.length > 0 ? p.activeVariantQuestions : p.targetExamQuestions,
        },
        skipVisual: true,
        skipNavigate: true,
        silentSync: true,
      });
      if (!exportRes.ok || !exportRes.data?.blob) {
        throw new Error(exportRes.error || 'Không xuất được phiếu OMR từ máy chủ.');
      }
      triggerExamBlobDownload(exportRes.data.blob, exportRes.data.filename || filename);
      p.onShowToast('success', 'Đã tải Phiếu Tô OMR', 'Phiếu trả lời OMR chuẩn khổ A4 đã được tải xuống.');
      return true;
    } catch (err: any) {
      p.onShowToast('error', 'Xuất phiếu OMR thất bại', err?.message || 'Không thể kết nối máy chủ xuất OMR.');
      return false;
    } finally {
      setIsExporting(null);
    }
  };

  const handleExport = (format: 'docx' | 'pdf' | 'qti' | 'moodle_xml') => {
    if (format === 'qti' && !getCachedSystemConfig().feature_flags.qti_export_enabled && p.currentUser?.role !== 'admin') {
      setShowQtiMaintenanceModal(true);
      return;
    }
    if (p.targetExamQuestions.length === 0) {
      p.onShowToast('warning', 'Chưa có câu hỏi', 'Không có câu hỏi nào phù hợp để xuất đề thi.');
      return;
    }
    setPendingExportAction(format);
  };

  const handleConfirmExport = async (cfg: ExportConfirmConfig): Promise<boolean> => {
    const activeScope = cfg.partScope || p.exportPartScope;
    if (activeScope !== p.exportPartScope) p.setExportPartScope(activeScope);

    if (cfg.action === 'print') {
      setPendingExportAction(null);
      setActivePrintJob({
        codes: cfg.selectedCodes,
        includeAnswerKey: cfg.includeAnswerKey,
        includeExplanation: cfg.includeExplanation,
        variants: p.examVariants,
      });
      return true;
    }

    const format = cfg.action;
    const scopeSuffix =
      activeScope === 'separate_sheets' ? '_Tach2To' : activeScope === 'omr' ? '_TracNghiem' : activeScope === 'written' ? '_TuLuan' : '';
    const isMultiZip =
      ((cfg.selectedCodes.length > 1 || activeScope === 'separate_sheets') && cfg.mergeMode === 'zip') ||
      (format === 'qti' && cfg.selectedCodes.length > 1);
    const codeTag = cfg.selectedCodes.length === 1 ? `MaDe${cfg.selectedCodes[0]}` : `${cfg.selectedCodes.length}MaDe`;
    const filename =
      format === 'pdf'
        ? `QuizGen_AI_${isMultiZip ? 'BoDe_PDF' : 'DeThi_OMR'}${scopeSuffix}_${codeTag}_${Date.now()}.${isMultiZip ? 'zip' : 'pdf'}`
        : format === 'qti'
        ? `QuizGen_AI_Moodle_QTI_${codeTag}_${Date.now()}.zip`
        : format === 'moodle_xml'
        ? `QuizGen_AI_Moodle_${codeTag}_${Date.now()}.${isMultiZip ? 'zip' : 'xml'}`
        : `QuizGen_AI_${isMultiZip ? 'BoDe_Word' : 'DeThi_Word'}${scopeSuffix}_${codeTag}_${Date.now()}.${isMultiZip ? 'zip' : 'docx'}`;

    setIsExporting(format);
    try {
      const scopeFilter = (list: ExamVariantQuestion[]) => {
        const partitioned = partitionExamQuestions(list as unknown as Question[], p.examStandard, p.customPaperConfig.customSectionOrder);
        return activeScope === 'omr' ? partitioned.omrQuestions : activeScope === 'written' ? partitioned.writtenQuestions : partitioned.orderedQuestions;
      };
      const selectedVariantsPayload = cfg.selectedCodes.map((code) => ({
        examCode: code,
        questions: scopeFilter(p.examVariants[code] || p.activeVariantQuestions),
      }));
      const primaryQuestions = selectedVariantsPayload[0]?.questions || [];
      if (primaryQuestions.length === 0) {
        p.onShowToast('warning', 'Không có câu hỏi thuộc phần đã chọn', 'Vui lòng chuyển phạm vi về Đầy đủ hoặc phần còn lại để xuất file.');
        return false;
      }

      const shouldIncludeOmr =
        (format === 'pdf' || format === 'docx') &&
        cfg.includeOmrSheet &&
        activeScope !== 'written' &&
        primaryQuestions.some((q) => resolveQuestionAnswerMode(q as any, p.examStandard) !== 'WRITTEN');
      const resolvedOmrMode = cfg.omrMode || 'single_shared';

      const exportRes = await runCommand('exam.export', {
        bankAction: 'export',
        mode: 'api',
        executeApi: true,
        format,
        examTitle: p.examTitle,
        userId: p.currentUser?.id,
        filename,
        payload: {
          format,
          examCode: cfg.selectedCodes[0] || p.activeExamCode,
          exam_code: cfg.selectedCodes[0] || p.activeExamCode,
          code: cfg.selectedCodes[0] || p.activeExamCode,
          selectedCodes: cfg.selectedCodes,
          mergeMode: cfg.mergeMode,
          includeAnswerKey: cfg.includeAnswerKey,
          includeExplanation: cfg.includeExplanation,
          includeOmrSheet: shouldIncludeOmr,
          omrMode: resolvedOmrMode,
          universityName: p.universityName,
          facultyName: p.facultyName,
          university: p.universityName,
          faculty: p.facultyName,
          subjectName: currentSubject,
          subject: currentSubject,
          examTitle: p.examTitle,
          durationMinutes: p.examDuration,
          examStandard: p.examStandard,
          partNumberingMode: p.partNumberingMode,
          variants: selectedVariantsPayload,
          config: {
            universityName: p.universityName,
            facultyName: p.facultyName,
            university: p.universityName,
            faculty: p.facultyName,
            subjectName: currentSubject,
            subject: currentSubject,
            examTitle: p.examTitle,
            durationMinutes: p.examDuration,
            examCode: cfg.selectedCodes[0] || p.activeExamCode,
            exam_code: cfg.selectedCodes[0] || p.activeExamCode,
            examCodeCount: p.availableCodes.length,
            examCodes: p.availableCodes,
            selectedCodes: cfg.selectedCodes,
            mergeMode: cfg.mergeMode,
            examStandard: p.examStandard,
            partNumberingMode: p.partNumberingMode,
            exportPartScope: activeScope,
            examLanguage: p.examLanguageMode === 'auto'
              ? detectExamLanguage(primaryQuestions, currentSubject, p.examTitle)
              : p.examLanguageMode,
            customPaperConfig: { ...p.customPaperConfig, separatePartSheets: activeScope === 'separate_sheets' },
            shuffleQuestions: false,
            shuffleOptions: false,
            includeAnswerKey: cfg.includeAnswerKey,
            includeExplanation: cfg.includeExplanation,
            includeOmrSheet: shouldIncludeOmr,
            omrMode: resolvedOmrMode,
            trueFalseMode: cfg.trueFalseMode || 'cloze',
            baseExamCode: Number(cfg.selectedCodes[0] || p.activeExamCode) || 101,
            format,
          },
          questions: primaryQuestions,
        },
        skipVisual: true,
        skipNavigate: true,
        silentSync: true,
      });

      if (exportRes.data?.httpStatus === 403 && format === 'qti') {
        setPendingExportAction(null);
        setShowQtiMaintenanceModal(true);
        return false;
      }
      if (!exportRes.ok || !exportRes.data?.blob) {
        throw new Error(exportRes.error || `Máy chủ xuất đề phản hồi mã lỗi ${exportRes.data?.httpStatus || 500}.`);
      }
      void p.saveExamToStorageAndApi(format);
      triggerExamBlobDownload(exportRes.data.blob, exportRes.data.filename || filename);
      setPendingExportAction(null);
      const formatLabels = {
        docx: 'Đề thi Microsoft Word (.docx)',
        pdf: 'Đề thi PDF Vector & OMR',
        qti: 'Gói câu hỏi LMS Moodle/QTI (.zip)',
        moodle_xml: 'File Moodle XML (.xml) tương thích LMS / Moodle',
      };
      const resolvedDisplayFilename = exportRes.data.filename || filename;
      p.onShowToast(
        'success',
        `Đã tải ${formatLabels[format]}`,
        `Đã xuất thành công "${resolvedDisplayFilename}" (${cfg.selectedCodes.length} mã đề • ${primaryQuestions.length} câu/đề).`
      );
      return true;
    } catch (err: any) {
      p.onShowToast('error', 'Lỗi xuất đề thi từ máy chủ', err?.message || 'Không thể kết nối dịch vụ xuất bản đề thi. Vui lòng thử lại sau.');
      return false;
    } finally {
      setIsExporting(null);
    }
  };

  return {
    isExporting,
    showQtiMaintenanceModal,
    setShowQtiMaintenanceModal,
    pendingExportAction,
    setPendingExportAction,
    activePrintJob,
    handlePrintExamPaper,
    handleDownloadAnswerKey,
    handleExportOmrOnly,
    handleExport,
    handleConfirmExport,
  };
}
