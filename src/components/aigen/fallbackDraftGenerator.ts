import { BloomLevel, Question } from '../../types';
import { findKnowledgeForChapter } from '../../constants/curriculumData';
import { ExamBlueprint } from '../../types/examBlueprint';
import { partitionExamQuestions, resolveSectionAnswerMode } from '../../utils/examPartitionUtils';
import { BloomDistribution } from './aigenTypes';

export function generateDraftQuestions(
  bookName: string,
  chapters: string[],
  bloom: BloomDistribution,
  blueprint?: ExamBlueprint | null
): Question[] {
  const result: Question[] = [];
  const timestamp = Date.now();
  let qIndex = 1;

  const hasCustomBlueprint =
    blueprint &&
    blueprint.sections &&
    (blueprint.sections.length > 1 ||
      blueprint.sections.some((s) => s.questionType !== 'SINGLE_CHOICE') ||
      Boolean((blueprint as any).isCustom));

  if (hasCustomBlueprint && blueprint) {
    blueprint.sections.forEach((sec, sIdx) => {
      const count = sec.totalQuestions || 0;
      if (count <= 0) return;
      const ch = chapters.length > 0 ? chapters[sIdx % chapters.length] : 'Chương tổng hợp';
      const knowledge = findKnowledgeForChapter(bookName, ch);
      const secMode = resolveSectionAnswerMode(sec, blueprint.examStandard || 'UNIVERSITY_ABCD');
      const secStd = blueprint.examStandard || 'UNIVERSITY_ABCD';

      if (sec.questionType === 'TRUE_FALSE_GROUP') {
        for (let i = 0; i < count; i++) {
          result.push({
            id: `q-bp-${timestamp}-${qIndex}`,
            sourceChunkId: `chunk-${knowledge.pageNumber}-${qIndex}`,
            textbookName: bookName,
            chapter: ch,
            bloomLevel: 'Thông hiểu',
            question: `Xét tính Đúng / Sai của các nhận định chuyên môn sau đây trong học phần:`,
            questionType: 'TRUE_FALSE_GROUP',
            answerMode: secMode,
            examStandard: secStd,
            sectionId: sec.id,
            sectionTitle: sec.title,
            sectionOrder: sec.order ?? sIdx + 1,
            options:
              secMode === 'MCQ_OMR'
                ? [
                    { id: `opt-a-${qIndex}`, label: 'A', text: 'a-Đ, b-S, c-Đ, d-S' },
                    { id: `opt-b-${qIndex}`, label: 'B', text: 'a-Đ, b-Đ, c-S, d-S' },
                    { id: `opt-c-${qIndex}`, label: 'C', text: 'a-S, b-Đ, c-Đ, d-S' },
                    { id: `opt-d-${qIndex}`, label: 'D', text: 'a-S, b-S, c-Đ, d-Đ' },
                  ]
                : [],
            correctAnswerId: secMode === 'MCQ_OMR' ? `opt-a-${qIndex}` : '',
            statements: [
              { id: 'stmt-a', label: 'a', text: `Nguyên lý cơ bản của ${ch} luôn được bảo toàn trong điều kiện chuẩn.`, isCorrect: true, explanation: 'Đúng theo lý thuyết giáo trình.' },
              { id: 'stmt-b', label: 'b', text: `Hệ số đáp ứng không phụ thuộc vào tần số và môi trường làm việc.`, isCorrect: false, explanation: 'Sai vì hệ số này phụ thuộc vào môi trường.' },
              { id: 'stmt-c', label: 'c', text: `Khi tham số đầu vào tăng thì đáp ứng ra biến thiên theo hàm số xác định.`, isCorrect: true, explanation: 'Đúng theo mô hình giải tích.' },
              { id: 'stmt-d', label: 'd', text: `Sai số tích lũy bằng 0 trong mọi trường hợp khảo sát thực tế.`, isCorrect: false, explanation: 'Sai vì luôn có sai số ngẫu nhiên.' },
            ],
            explanation: `Đánh giá 4 nhận định Đúng / Sai theo cấu trúc ${sec.title}.`,
            confidenceScore: 95,
            status: 'pending',
            createdAt: 'Dữ liệu mẫu Demo',
          });
          qIndex++;
        }
      } else if (sec.questionType === 'GROUP_PASSAGE') {
        const isCloze = Boolean(sec.clozeMode);
        const blanksText = isCloze ? Array.from({ length: count }, (_, idx) => `(${idx + 1}) ______`).join(', ') : '';
        const passData = sec.passageData || {
          id: `passage-${sec.id || sIdx}`,
          title: isCloze ? `Đoạn văn đục lỗ (Cloze Test) về ${ch}` : `Tình huống phân tích chuyên sâu về ${ch}`,
          isCloze,
          content: isCloze
            ? `Trong nghiên cứu học phần ${bookName}, sinh viên cần hoàn thành các nội dung sau: ${blanksText} để đảm bảo độ tin cậy của toàn bộ quy trình.`
            : `Trong nghiên cứu học phần ${bookName}, việc khảo sát hệ thống đòi hỏi phân tích toàn diện các yếu tố tác động và quy luật bảo toàn.`,
        };
        for (let i = 0; i < count; i++) {
          const t = knowledge.templates[i % knowledge.templates.length];
          const isWrittenPassage = secMode === 'WRITTEN';
          result.push({
            id: `q-bp-${timestamp}-${qIndex}`,
            sourceChunkId: `chunk-${knowledge.pageNumber}-${qIndex}`,
            textbookName: bookName,
            chapter: ch,
            bloomLevel: 'Vận dụng',
            question: isWrittenPassage
              ? isCloze
                ? `Điền từ/cụm từ thích hợp vào chỗ trống (${i + 1}) trong đoạn văn trên:`
                : `Dựa vào bài đọc trên, trình bày câu trả lời ngắn cho vấn đề ${i + 1}:`
              : isCloze
              ? `Chọn phương án phù hợp nhất điền vào chỗ trống (${i + 1}) trong đoạn văn trên:`
              : `Dựa vào dữ liệu tình huống bài đọc trên, ${t ? t.question.toLowerCase() : 'kết luận nào sau đây là chính xác'}?`,
            questionType: 'GROUP_PASSAGE',
            answerMode: secMode,
            examStandard: secStd,
            sectionId: sec.id,
            sectionTitle: sec.title,
            sectionOrder: sec.order ?? sIdx + 1,
            passageData: passData,
            options: isWrittenPassage
              ? []
              : t
              ? t.options.map((o) => ({ ...o, id: `${o.id}-${qIndex}` }))
              : [
                  { id: `opt-a-${qIndex}`, label: 'A', text: 'Phù hợp với dữ liệu thực nghiệm trong bài đọc.' },
                  { id: `opt-b-${qIndex}`, label: 'B', text: 'Mâu thuẫn với giả thiết ban đầu.' },
                  { id: `opt-c-${qIndex}`, label: 'C', text: 'Chỉ xảy ra khi loại trừ toàn bộ yếu tố môi trường.' },
                  { id: `opt-d-${qIndex}`, label: 'D', text: 'Không xác định được theo bài đọc.' },
                ],
            correctAnswerId: isWrittenPassage ? '' : t ? `${t.correctAnswerId}-${qIndex}` : `opt-a-${qIndex}`,
            shortAnswer: isWrittenPassage ? `Đáp án câu ${i + 1}` : undefined,
            explanation: `Căn cứ theo ngữ cảnh bài đọc tình huống của ${sec.title}.`,
            confidenceScore: 94,
            status: 'pending',
            createdAt: 'Dữ liệu mẫu Demo',
          });
          qIndex++;
        }
      } else if (sec.questionType === 'SHORT_ANSWER') {
        for (let i = 0; i < count; i++) {
          const isMcqSa = secMode === 'MCQ_OMR';
          result.push({
            id: `q-bp-${timestamp}-${qIndex}`,
            sourceChunkId: `chunk-${knowledge.pageNumber}-${qIndex}`,
            textbookName: bookName,
            chapter: ch,
            bloomLevel: 'Vận dụng',
            question: isMcqSa
              ? `Chọn phương án điền vào chỗ trống (______) phù hợp nhất trong phát biểu thuộc ${sec.title}:`
              : `Hãy tính toán và điền giá trị định lượng (hoặc thuật ngữ cốt lõi) cho bài toán trong phần ${sec.title}:`,
            questionType: 'SHORT_ANSWER',
            answerMode: secMode,
            examStandard: secStd,
            sectionId: sec.id,
            sectionTitle: sec.title,
            sectionOrder: sec.order ?? sIdx + 1,
            shortAnswer: isMcqSa ? undefined : secMode === 'OMR_2025' ? `${10 * (i + 1)}` : `Đáp án ${i + 1}`,
            options: isMcqSa
              ? [
                  { id: `opt-a-${qIndex}`, label: 'A', text: `Giá trị/từ khóa chuẩn ${i + 1}` },
                  { id: `opt-b-${qIndex}`, label: 'B', text: 'Giá trị nhiễu B' },
                  { id: `opt-c-${qIndex}`, label: 'C', text: 'Giá trị nhiễu C' },
                  { id: `opt-d-${qIndex}`, label: 'D', text: 'Giá trị nhiễu D' },
                ]
              : [],
            correctAnswerId: isMcqSa ? `opt-a-${qIndex}` : '',
            explanation: `Căn cứ công thức tính toán và số liệu học phần ${bookName}.`,
            confidenceScore: 93,
            status: 'pending',
            createdAt: 'Dữ liệu mẫu Demo',
          });
          qIndex++;
        }
      } else if (sec.questionType === 'MATCHING') {
        for (let i = 0; i < count; i++) {
          const isMcqMatch = secMode === 'MCQ_OMR';
          result.push({
            id: `q-bp-${timestamp}-${qIndex}`,
            sourceChunkId: `chunk-${knowledge.pageNumber}-${qIndex}`,
            textbookName: bookName,
            chapter: ch,
            bloomLevel: 'Thông hiểu',
            question: `Hãy ghép mỗi khái niệm ở Cột A với định nghĩa hoặc công thức tương ứng ở Cột B (${ch}):`,
            questionType: 'MATCHING',
            answerMode: secMode,
            examStandard: secStd,
            sectionId: sec.id,
            sectionTitle: sec.title,
            sectionOrder: sec.order ?? sIdx + 1,
            options: isMcqMatch
              ? [
                  { id: `opt-a-${qIndex}`, label: 'A', text: '1-a, 2-b, 3-c, 4-d' },
                  { id: `opt-b-${qIndex}`, label: 'B', text: '1-b, 2-a, 3-d, 4-c' },
                  { id: `opt-c-${qIndex}`, label: 'C', text: '1-c, 2-d, 3-a, 4-b' },
                  { id: `opt-d-${qIndex}`, label: 'D', text: '1-d, 2-c, 3-b, 4-a' },
                ]
              : [],
            correctAnswerId: isMcqMatch ? `opt-a-${qIndex}` : '',
            matchingPairs: [
              { id: `pair-1-${qIndex}`, leftText: `Khái niệm 1 (${ch})`, rightText: 'Định nghĩa / Đặc trưng tương ứng 1' },
              { id: `pair-2-${qIndex}`, leftText: `Khái niệm 2 (${ch})`, rightText: 'Định nghĩa / Đặc trưng tương ứng 2' },
              { id: `pair-3-${qIndex}`, leftText: `Khái niệm 3 (${ch})`, rightText: 'Định nghĩa / Đặc trưng tương ứng 3' },
              { id: `pair-4-${qIndex}`, leftText: `Khái niệm 4 (${ch})`, rightText: 'Định nghĩa / Đặc trưng tương ứng 4' },
            ],
            explanation: `Đối chiếu đúng các cặp khái niệm – định nghĩa trong ${bookName}.`,
            confidenceScore: 93,
            status: 'pending',
            createdAt: 'Dữ liệu mẫu Demo',
          });
          qIndex++;
        }
      } else if (sec.questionType === 'ESSAY') {
        for (let i = 0; i < count; i++) {
          result.push({
            id: `q-bp-${timestamp}-${qIndex}`,
            sourceChunkId: `chunk-${knowledge.pageNumber}-${qIndex}`,
            textbookName: bookName,
            chapter: ch,
            bloomLevel: 'Phân tích',
            question: `Trình bày lời giải chi tiết và lập luận cho bài toán chuyên sâu thuộc ${ch} (${bookName}):`,
            questionType: 'ESSAY',
            answerMode: 'WRITTEN',
            examStandard: secStd,
            sectionId: sec.id,
            sectionTitle: sec.title,
            sectionOrder: sec.order ?? sIdx + 1,
            options: [],
            correctAnswerId: '',
            sampleAnswer: `Bước 1: Xác định các giả thiết và đại lượng đầu vào theo ${ch}.\nBước 2: Thiết lập phương trình / mô hình phân tích.\nBước 3: Biến đổi, tính toán ra kết quả và biện luận ý nghĩa thực tiễn.`,
            essayRubric: [
              { id: `rb-1-${qIndex}`, step: 'Phân tích đúng giả thiết & thiết lập công thức/mô hình', score: 0.5 },
              { id: `rb-2-${qIndex}`, step: 'Triển khai biến đổi chính xác từng bước', score: 1.0 },
              { id: `rb-3-${qIndex}`, step: 'Kết luận kết quả chuẩn xác & biện luận', score: 0.5 },
            ],
            explanation: `Hướng dẫn chấm chi tiết theo từng bước trong thang điểm Rubric.`,
            confidenceScore: 94,
            status: 'pending',
            createdAt: 'Dữ liệu mẫu Demo',
          });
          qIndex++;
        }
      } else {
        const isMulti = sec.questionType === 'MULTIPLE_RESPONSE';
        const isWrittenMulti = isMulti && secMode === 'WRITTEN';
        for (let i = 0; i < count; i++) {
          const t = knowledge.templates[i % knowledge.templates.length];
          const opts = isWrittenMulti
            ? []
            : isMulti
            ? [
                { id: `opt-a-${qIndex}`, label: 'A', text: '(1) và (2)' },
                { id: `opt-b-${qIndex}`, label: 'B', text: '(2) và (3)' },
                { id: `opt-c-${qIndex}`, label: 'C', text: '(1), (3) và (4)' },
                { id: `opt-d-${qIndex}`, label: 'D', text: 'Cả (1), (2), (3) và (4)' },
              ]
            : t
            ? t.options.map((o) => ({ ...o, id: `${o.id}-${qIndex}` }))
            : [
                { id: `opt-a-${qIndex}`, label: 'A', text: 'Phương án A chuẩn xác' },
                { id: `opt-b-${qIndex}`, label: 'B', text: 'Phương án B' },
                { id: `opt-c-${qIndex}`, label: 'C', text: 'Phương án C' },
                { id: `opt-d-${qIndex}`, label: 'D', text: 'Phương án D' },
              ];
          result.push({
            id: `q-bp-${timestamp}-${qIndex}`,
            sourceChunkId: `chunk-${knowledge.pageNumber}-${qIndex}`,
            textbookName: bookName,
            chapter: ch,
            bloomLevel: isMulti ? 'Thông hiểu' : 'Nhận biết',
            question: isMulti
              ? `Cho các nhận định sau về ${ch}:\n(1) Nhận định khoa học thứ nhất.\n(2) Nhận định khoa học thứ hai.\n(3) Nhận định sai lệch về điều kiện áp dụng.\n(4) Nhận định trái ngược với định lý nền tảng.\n${isWrittenMulti ? 'Chỉ ra các nhận định ĐÚNG:' : 'Những nhận định nào là ĐÚNG?'}`
              : t
              ? t.question
              : `Khái niệm nào sau đây là chuẩn xác trong ${ch}?`,
            questionType: sec.questionType || 'SINGLE_CHOICE',
            answerMode: secMode,
            examStandard: secStd,
            sectionId: sec.id,
            sectionTitle: sec.title,
            sectionOrder: sec.order ?? sIdx + 1,
            options: opts,
            correctAnswerId: isWrittenMulti ? '' : isMulti ? opts[0].id : t ? `${t.correctAnswerId}-${qIndex}` : `opt-a-${qIndex}`,
            correctAnswerIds: isMulti && !isWrittenMulti ? [opts[0].id] : undefined,
            sampleAnswer: isWrittenMulti ? 'Các nhận định đúng là (1) và (2).' : undefined,
            explanation: t ? t.explanation : `Minh chứng từ giáo trình ${bookName}.`,
            confidenceScore: 95,
            status: 'pending',
            createdAt: 'Dữ liệu mẫu Demo',
          });
          qIndex++;
        }
      }
    });

    if (result.length > 0) {
      return partitionExamQuestions(result, blueprint.examStandard).orderedQuestions;
    }
  }

  const levels: Array<{ label: BloomLevel; count: number }> = [
    { label: 'Nhận biết', count: bloom.nhanBiet },
    { label: 'Thông hiểu', count: bloom.thongHieu },
    { label: 'Vận dụng', count: bloom.vanDung },
    { label: 'Phân tích', count: bloom.phanTich },
  ];

  levels.forEach((lvl) => {
    for (let i = 0; i < lvl.count; i++) {
      const ch = chapters.length > 0 ? chapters[qIndex % chapters.length] : 'Chương 1';
      const knowledge = findKnowledgeForChapter(bookName, ch);
      const template = knowledge.templates.find((s) => s.level === lvl.label) || knowledge.templates[0];
      result.push({
        id: `q-gen-${timestamp}-${qIndex}`,
        sourceChunkId: `chunk-${knowledge.pageNumber}-${qIndex}`,
        textbookName: bookName,
        chapter: knowledge.chapterName || ch,
        bloomLevel: lvl.label,
        question: template.question + (i > 0 ? ` [Biến thể #${i + 1}]` : ''),
        options: template.options.map((o) => ({ ...o, id: `${o.id}-${qIndex}` })),
        correctAnswerId: `${template.correctAnswerId}-${qIndex}`,
        explanation: template.explanation,
        confidenceScore: Math.floor(92 + Math.random() * 7),
        status: 'pending',
        createdAt: 'Dữ liệu mẫu Demo',
      });
      qIndex++;
    }
  });

  return result;
}
