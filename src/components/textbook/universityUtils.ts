const GARBAGE_UNIVERSITY_PHRASES = [
  'dành cho',
  'của học viện',
  'là điều',
  'nên chỉ',
  'và cao đẳng',
  'cao đẳng',
  'trên cả nước',
  'thiết kế vào',
  'ngành ',
  'phương pháp',
  'mô hình',
  'nhằm ',
  'sinh viên',
  'có nhiều',
  'tính độc lập',
  'khai phá',
  'cần thiết',
  'khảo thí',
  'chuẩn hóa',
  'chương trình',
  'giáo trình',
  'bài giảng',
  'tài liệu',
  'học phần',
  'môn học',
  'đại cương',
];

/**
 * Validate whether an AI/regex-extracted university string is a real institution name
 * rather than a body-text sentence fragment or heading. Returns trimmed name if valid, or ''.
 */
export function normalizeValidUniversity(raw?: string | null): string {
  const val = String(raw || '').replace(/\s+/g, ' ').trim();
  if (!val || val.length < 3 || val.length > 90) return '';

  // Reject sentence fragments starting with lowercase "đại học ..." / "học viện ..."
  if (/^(đại học|học viện|trường)\s/.test(val)) return '';

  // Reject "Đại học và ...", "Đại học của ...", "Đại học cho ...", etc.
  if (/^(?:trường\s+)?đại\s+học\s+(?:và|của|cho|là|trong|theo|trên|nên|các|một|những|năm|tại|với|để)\b/i.test(val)) {
    return '';
  }

  const lower = val.toLowerCase();
  if (GARBAGE_UNIVERSITY_PHRASES.some((phrase) => lower.includes(phrase))) {
    return '';
  }

  // Reject trailing prepositions/conjunctions from truncated sentences
  if (/\s+(của|và|nên|đã|vào|cho|tại|theo|như|là)$/i.test(val)) {
    return '';
  }

  if (val.split(/\s+/).length > 14) return '';
  return val;
}
