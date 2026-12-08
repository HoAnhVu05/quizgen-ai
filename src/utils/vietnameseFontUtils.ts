/**
 * Vietnamese Legacy Font Normalizer (VNI-Windows, TCVN3 / ABC -> Unicode UTF-8 NFC)
 * Xử lý lỗi font tiếng Việt lịch sử trên các tài liệu giáo trình, slide bài giảng cũ.
 */

// Bảng ánh xạ ký tự 2 byte và 1 byte của VNI-Windows sang Unicode NFC chuẩn
const VNI_PAIRS: [string, string][] = [
  // Chữ hoa 2 ký tự ghép VNI
  ['AÁ', 'Ấ'], ['AÀ', 'Ầ'], ['AẢ', 'Ẩ'], ['AÃ', 'Ẫ'], ['AẠ', 'Ậ'],
  ['AÉ', 'Ắ'], ['AÈ', 'Ằ'], ['AẺ', 'Ẳ'], ['AẼ', 'Ẵ'], ['AẸ', 'Ặ'],
  ['AÅ', 'Ẩ'], ['AÄ', 'Ậ'], ['AÊ', 'Ă'], ['AÂ', 'Â'],
  ['EÁ', 'Ế'], ['EÀ', 'Ề'], ['EẢ', 'Ể'], ['EÃ', 'Ễ'], ['EẠ', 'Ệ'],
  ['EÅ', 'Ể'], ['EÄ', 'Ệ'], ['EÂ', 'Ê'],
  ['OÁ', 'Ố'], ['OÀ', 'Ồ'], ['OẢ', 'Ổ'], ['OÃ', 'Ỗ'], ['OẠ', 'Ộ'],
  ['OÅ', 'Ổ'], ['OÄ', 'Ộ'], ['OÂ', 'Ô'],
  ['ÔÁ', 'Ớ'], ['ÔÀ', 'Ờ'], ['ÔẢ', 'Ở'], ['ÔÃ', 'Ỡ'], ['ÔẠ', 'Ợ'],
  ['ÔÙ', 'Ớ'], ['ÔØ', 'Ờ'], ['ÔÛ', 'Ở'], ['ÔÕ', 'Ỡ'], ['ÔÏ', 'Ợ'],
  ['ÖÁ', 'Ứ'], ['ÖÀ', 'Ừ'], ['ÖẢ', 'Ử'], ['ÖÃ', 'Ữ'], ['ÖẠ', 'Ự'],
  ['ÖÙ', 'Ứ'], ['ÖØ', 'Ừ'], ['ÖÛ', 'Ử'], ['ÖÕ', 'Ữ'], ['ÖÏ', 'Ự'],
  ['UÁ', 'Ú'], ['UÀ', 'Ù'], ['UẢ', 'Ủ'], ['UÃ', 'Ũ'], ['UẠ', 'Ụ'],
  ['UÙ', 'Ú'], ['UØ', 'Ù'], ['UÛ', 'Ủ'], ['UÕ', 'Ũ'], ['UÏ', 'Ụ'],
  ['AÙ', 'Á'], ['AØ', 'À'], ['AÛ', 'Ả'], ['AÕ', 'Ã'], ['AÏ', 'Ạ'],
  ['EÙ', 'É'], ['EØ', 'È'], ['EÛ', 'Ẻ'], ['EÕ', 'Ẽ'], ['EÏ', 'Ẹ'],
  ['OÙ', 'Ó'], ['OØ', 'Ò'], ['OÛ', 'Ỏ'], ['OÕ', 'Õ'], ['OÏ', 'Ọ'],
  ['YÙ', 'Ý'], ['YØ', 'Ỳ'], ['YÛ', 'Ỷ'], ['YÕ', 'Ỹ'],

  // Chữ thường 2 ký tự ghép VNI
  ['aù', 'á'], ['aø', 'à'], ['aû', 'ả'], ['aõ', 'ã'], ['aï', 'ạ'],
  ['aê', 'ă'], ['aé', 'ắ'], ['aè', 'ằ'], ['aú', 'ẳ'], ['aü', 'ẵ'], ['aë', 'ặ'],
  ['aâ', 'â'], ['aá', 'ấ'], ['aà', 'ầ'], ['aå', 'ẩ'], ['aã', 'ẫ'], ['aä', 'ậ'],
  ['eù', 'é'], ['eø', 'è'], ['eû', 'ẻ'], ['eõ', 'ẽ'], ['eï', 'ẹ'],
  ['eâ', 'ê'], ['eá', 'ế'], ['eà', 'ề'], ['eå', 'ể'], ['eã', 'ễ'], ['eä', 'ệ'],
  ['où', 'ó'], ['oø', 'ò'], ['oû', 'ỏ'], ['oõ', 'õ'], ['oï', 'ọ'],
  ['oâ', 'ô'], ['oá', 'ố'], ['oà', 'ồ'], ['oå', 'ổ'], ['oã', 'ỗ'], ['oä', 'ộ'],
  ['ôù', 'ớ'], ['ôø', 'ờ'], ['ôû', 'ở'], ['ôõ', 'ỡ'], ['ôï', 'ợ'],
  ['uù', 'ú'], ['uø', 'ù'], ['uû', 'ủ'], ['uõ', 'ũ'], ['uï', 'ụ'],
  ['öù', 'ứ'], ['öø', 'ừ'], ['öû', 'ử'], ['öõ', 'ữ'], ['öï', 'ự'],
  ['yù', 'ý'], ['yø', 'ỳ'], ['yû', 'ỷ'], ['yõ', 'ỹ'],

  // Ký tự đặc biệt và cụm từ đặc trưng VNI
  ['CHUYEÅN', 'CHUYỂN'], ['CHUYEẢN', 'CHUYỂN'],
  ['DAÀM', 'DẦM'], ['CHÒU', 'CHỊU'], ['UOÁN', 'UỐN'],
  ['Ñ', 'Đ'], ['ñ', 'đ'],
  ['æ', 'ỉ'], ['î', 'ỵ'], ['Î', 'Ỵ']
];

// Bảng ánh xạ TCVN3 (ABC) -> Unicode UTF-8 NFC phòng khi còn sót ký tự từ PDF/chunk cũ
const TCVN3_PAIRS: [string, string][] = [
  ['¸', 'á'], ['µ', 'à'], ['¶', 'ả'], ['·', 'ã'], ['¹', 'ạ'],
  ['¨', 'ă'], ['»', 'ằ'], ['¾', 'ắ'], ['¼', 'ẳ'], ['½', 'ẵ'], ['Æ', 'ặ'],
  ['©', 'â'], ['Ç', 'ầ'], ['Ê', 'ấ'], ['È', 'ẩ'], ['É', 'ẫ'], ['Ë', 'ậ'],
  ['Ì', 'è'], ['Ð', 'é'], ['Î', 'ẻ'], ['Ï', 'ẽ'], ['Ñ', 'ẹ'],
  ['ª', 'ê'], ['Õ', 'ế'], ['Ò', 'ề'], ['Ó', 'ể'], ['Ô', 'ễ'], ['Ö', 'ệ'],
  ['Ý', 'í'], ['×', 'ì'], ['Ø', 'ỉ'], ['Ü', 'ĩ'], ['Þ', 'ị'],
  ['ß', 'ò'], ['ã', 'ó'], ['á', 'ỏ'], ['â', 'õ'], ['ä', 'ọ'],
  ['«', 'ô'], ['è', 'ố'], ['å', 'ồ'], ['æ', 'ổ'], ['ç', 'ỗ'], ['é', 'ộ'],
  ['¬', 'ơ'], ['í', 'ớ'], ['ê', 'ờ'], ['ë', 'ở'], ['ì', 'ỡ'], ['î', 'ợ'],
  ['ï', 'ù'], ['ó', 'ú'], ['ñ', 'ủ'], ['ò', 'ũ'], ['ô', 'ụ'],
  ['­', 'ư'], ['ø', 'ứ'], ['õ', 'ừ'], ['ö', 'ử'], ['÷', 'ữ'], ['ù', 'ự'],
  ['ú', 'ỳ'], ['ý', 'ý'], ['û', 'ỷ'], ['ü', 'ỹ'], ['þ', 'ỵ'],
  ['®', 'đ'], ['¡', 'Ă'], ['¢', 'Â'], ['£', 'Đ'], ['§', 'Đ'], ['¤', 'Ê'], ['¥', 'Ô'], ['¦', 'Ơ'],
];

/**
 * Phục hồi các lệnh LaTeX bị nuốt mất ký tự backslash thành ký tự điều khiển (\t, \f, \b, \r, \n)
 * khi đi qua JSON (ví dụ: "\tan\phi" -> "<TAB>an\phi", "\frac" -> "<FF>rac").
 */
const FORMFEED_LATEX_RE = new RegExp(
  `${String.fromCharCode(12)}(rac|orall|lat|rown)(?![a-zA-Z])`,
  'g'
);
const BACKSPACE_LATEX_RE = new RegExp(
  `${String.fromCharCode(8)}(eta|ar|inom|egin|ot|ullet|ig)(?![a-zA-Z])`,
  'g'
);

export function repairLatexControlChars(text: string): string {
  if (!text) return '';
  let s = text;
  s = s.replace(/\t(an|anh|au|exttt|extbf|extit|extrm|extsf|ext|heta|imes|o|op|riangle|ilde|wo)(?![a-zA-Z])/g, '\\t$1');
  s = s.replace(FORMFEED_LATEX_RE, '\\f$1');
  s = s.replace(BACKSPACE_LATEX_RE, '\\b$1');
  s = s.replace(/\r(ight|ho|angle|floor|ceil|m)(?![a-zA-Z])/g, '\\r$1');
  s = s.replace(/\n(eq|otin|ot|u|abla|mid|i)(?![a-zA-Z])/g, '\\n$1');
  // Làm sạch ký tự TAB còn sót và chuỗi literal "\tany" bị hỏng từ bản escape cũ
  s = s.replace(/[ \t]*\t+[ \t]*/g, ' ');
  s = s.replace(/(^|[\s,(“"])\\t(any|and|he|his|hat|here|o|hat's)\b/g, '$1$2');
  // Sửa trường hợp chuỗi đã bị strip mất tab ở đầu (vd: "an\phi", "an\theta", "heta =") nếu nằm trong ngữ cảnh toán học
  s = s.replace(/(^|[\s=+\-*/({$])an(\s*(?:\\phi|\\varphi|\\theta|\\alpha|\\beta|\\gamma|x\b|y\b|\())/g, '$1\\tan$2');
  return s;
}

/**
 * Khôi phục văn bản PDF bị lệch bảng CMap (liờn -> liên, trờn -> trên, cỏc -> các, khụng -> không, hỳt -> hút...).
 */
export function repairBrokenCmapVietnamese(text: string): string {
  if (!text) return '';
  const sigMatches = text.match(
    /\b(?:liờn|trờn|nờn|siờu|nguyờn|cỏc|tỏc|khỏc|nhỏnh|khụng|gõy|phõn|nhõn|hỳt|tớnh|phớa|kộo|nhúm|đú|chỳ)\b/gi
  );
  if (!sigMatches || sigMatches.length < 2) return text;

  let res = text;
  res = res.replace(/(^|[^ưƯ])ờ([ncmptu]|ng|nh|ch)\b/gi, '$1ê$2');
  res = res.replace(/ỳ([tcnmp]|ng|nh|ch|i)\b/g, 'ú$1');
  res = res.replace(/ỏ([ctnmp]|ng|nh|ch|i|y)\b/g, 'á$1');
  res = res.replace(/\bgiỏ\b/gi, 'giá');
  res = res.replace(/\b([^rRvVmM\s]+)õ([nyum]|ng|nh)\b/g, '$1â$2');
  res = res.replace(/\b(kh|c|đ|th|n|m|s|l)ụ(ng|i)\b/gi, '$1ô$2');
  res = res.replace(/\bdựng\b/g, 'dùng');
  res = res.replace(/\bngtử([a-zA-Zà-ỹ])/g, 'ngtử $1');

  const pairs: [RegExp, string][] = [
    [/\bcú\b/g, 'có'], [/\bCú\b/g, 'Có'],
    [/\bđú\b/g, 'đó'], [/\bĐú\b/g, 'Đó'],
    [/\bnhúm\b/g, 'nhóm'], [/\bNhúm\b/g, 'Nhóm'],
    [/\btớnh\b/g, 'tính'], [/\bTớnh\b/g, 'Tính'],
    [/\bphớa\b/g, 'phía'], [/\bPhớa\b/g, 'Phía'],
    [/\bkhớ\b/g, 'khí'], [/\bchớnh\b/g, 'chính'],
    [/\bvớ\b/g, 'ví'], [/\bớt\b/g, 'ít'],
    [/\bkộo\b/g, 'kéo'], [/\bKộo\b/g, 'Kéo'],
    [/\bphộp\b/g, 'phép'], [/\bkộm\b/g, 'kém'],
    [/\bchỳ\b/g, 'chú'], [/\bcỳ\b/g, 'cú'],
  ];
  for (const [pat, rep] of pairs) {
    res = res.replace(pat, rep);
  }
  return res;
}

/**
 * Chuẩn hóa các chuỗi văn bản hoặc tiêu đề chương mục bị lỗi mã font VNI-Windows/TCVN3 sang Unicode chuẩn.
 */
export function normalizeVietnameseLegacyFont(text: string): string {
  if (!text) return '';
  let result = repairLatexControlChars(text);

  // 1. Kiểm tra dấu hiệu chuỗi chứa mã ký tự VNI đặc trưng
  const hasVniSign = /(?:CHUYE|VÒ|CHÒU|DAÀM|UOÁN|EÅ|EẢ|[a-z][ùøûõï]|[A-Z][ÙØÛÕÏ])/;
  if (hasVniSign.test(result)) {
    // Thay thế từ đơn độc lập
    result = result.replace(/\bVÒ\b/g, 'VỊ');
    result = result.replace(/\bCHÒU\b/g, 'CHỊU');
    result = result.replace(/\bDAÀM\b/g, 'DẦM');
    result = result.replace(/\bUOÁN\b/g, 'UỐN');
    result = result.replace(/\bCHUYEÅN\b|\bCHUYEẢN\b/g, 'CHUYỂN');

    for (const [pattern, replacement] of VNI_PAIRS) {
      if (result.includes(pattern)) {
        result = result.split(pattern).join(replacement);
      }
    }
  } else if (/[®§¸¶¹¨»¾¼Æ©ÊÇÈÉËªÕÒÓÔÖ]/.test(result) && !/[ăâêôơưđàáảãạ]/i.test(result)) {
    for (const [pattern, replacement] of TCVN3_PAIRS) {
      if (result.includes(pattern)) {
        result = result.split(pattern).join(replacement);
      }
    }
  }

  // 1b. Khôi phục văn bản PDF bị lệch bảng CMap (liờn hợp, trờn, cỏc, khụng, hỳt...)
  result = repairBrokenCmapVietnamese(result);

  // 2. Chuẩn hóa các chuỗi TCVN3 bị mất glyph thành '-' hoặc ',' (vd: "Ch-ng 3Giao thoa ,nh s,ng")
  result = result.replace(/\bCh-ng\b/g, 'Chương').replace(/\bCH-NG\b/g, 'CHƯƠNG');
  result = result.replace(/(?<![0-9]),nh\s+s,ng\b/gi, 'ánh sáng');
  result = result.replace(/(Chương\s+\d+)([A-ZÀ-Ỹ])/g, '$1: $2');

  // 3. Chuẩn hóa dạng dựng sẵn Unicode NFC
  try {
    result = result.normalize('NFC');
  } catch {}

  return result.trim();
}

/**
 * Làm sạch trích đoạn RAG bóc tách từ PDF khi xem trước:
 * - Chuẩn hóa Unicode từ VNI/TCVN3
 * - Ghép lại các chữ in hoa tiếng Việt bị tách dấu cách (VD: "TƯ TƯ ỞNG H Ồ" -> "TƯ TƯỞNG HỒ")
 * - Rút gọn chuỗi dấu chấm mục lục (...... -> …)
 */
export function cleanExtractedChunkPreview(text: string): string {
  if (!text) return '';
  let result = normalizeVietnameseLegacyFont(text);

  // Rút gọn chuỗi dấu chấm mục lục dài từ PDF
  result = result.replace(/(?:\.\s*){5,}/g, ' … ');

  // Khắc phục chữ tiếng Việt bị PDF tách khoảng trắng trước nguyên âm có dấu (H Ồ, TƯ ỞNG, Th ị, h ệ, tr ở, tr ò, lu ận...)
  result = result.replace(/\b([tT][uưƯ])\s+(ởng|ỞNG)\b/g, '$1$2');
  result = result.replace(/\b([lL]u)\s+(ận|ẬN)\b/g, '$1$2');
  result = result.replace(
    /(^|[\s,(“"])(CH|GH|KH|NG|NH|PH|QU|TH|TR|ch|gh|kh|ng|nh|ph|qu|th|tr|Ch|Gh|Kh|Ng|Nh|Ph|Qu|Th|Tr|[BCDĐGHKLMNPQRSTVXbcdđghklmnpqrstvx])\s+([àáâãèéêìíòóôõùúăđĩũơưạảấầẩẫậắằẳẵặẹẻẽếềểễệỉịọỏốồổỗộớờởỡợụủứừửữựỳỵỷỹÀÁÂÃÈÉÊÌÍÒÓÔÕÙÚĂĐĨŨƠƯẠẢẤẦẨẪẬẮẰẲẴẶẸẺẼẾỀỂỄỆỈỊỌỎỐỒỔỖỘỚỜỞỠỢỤỦỨỪỬỮỰỲỴỶỸ][a-zA-Zà-ỹÀ-ỸđĐ]*)/g,
    '$1$2$3'
  );

  // Thu gọn khoảng trắng thừa quanh dấu câu tiếng Việt bị PDF tách rời (vd: " , " -> ", ", "( văn bản )" -> "(văn bản)")
  result = result.replace(/\s+([,.;:!?])/g, '$1');
  result = result.replace(/\(\s+/g, '(').replace(/\s+\)/g, ')');
  result = result.replace(/([a-zA-Zà-ỹÀ-ỸđĐ])-\s*\n\s*([a-zA-Zà-ỹÀ-ỸđĐ])/g, '$1$2');

  // Thu gọn nhiều khoảng trắng liên tiếp
  result = result.replace(/[ \t]{2,}/g, ' ');
  return result.trim();
}

/**
 * Chuyển đổi công thức LaTeX phổ biến sang văn bản Unicode dễ đọc khi xuất tệp .txt thuần túy.
 */
export function cleanMathForPlainText(text: string): string {
  if (!text) return '';
  let result = normalizeVietnameseLegacyFont(text);

  // Loại bỏ dấu phân cách LaTeX $$ và $
  result = result.replace(/\$\$/g, '').replace(/\$/g, '');

  // Quy đổi phân số \frac{a}{b} -> (a)/(b) (lặp tối đa 3 lần cho biểu thức lồng nhẹ)
  for (let i = 0; i < 3; i++) {
    result = result.replace(/\\frac\s*\{([^{}]+)\}\s*\{([^{}]+)\}/g, '($1)/($2)');
  }
  result = result.replace(/\\sqrt\s*\{([^{}]+)\}/g, '√($1)');

  const symbolMap: [RegExp, string][] = [
    [/\\cdot/g, '·'],
    [/\\times/g, '×'],
    [/\\div/g, '÷'],
    [/\\pm/g, '±'],
    [/\\leq|\\le\b/g, '≤'],
    [/\\geq|\\ge\b/g, '≥'],
    [/\\neq|\\ne\b/g, '≠'],
    [/\\approx/g, '≈'],
    [/\\infty/g, '∞'],
    [/\\rightarrow|\\to\b/g, '→'],
    [/\\leftrightarrow/g, '↔'],
    [/\\alpha\b/g, 'α'],
    [/\\beta\b/g, 'β'],
    [/\\gamma\b/g, 'γ'],
    [/\\delta\b/g, 'δ'],
    [/\\Delta\b/g, 'Δ'],
    [/\\theta\b/g, 'θ'],
    [/\\varphi\b|\\phi\b/g, 'φ'],
    [/\\pi\b/g, 'π'],
    [/\\omega\b/g, 'ω'],
    [/\\Omega\b/g, 'Ω'],
    [/\\sigma\b/g, 'σ'],
    [/\\lambda\b/g, 'λ'],
    [/\\mu\b/g, 'μ'],
    [/\\sum\b/g, 'Σ'],
    [/\\int\b/g, '∫'],
    [/\\(sin|cos|tan|cot|log|ln|lim)\b/g, '$1'],
    [/\\text\s*\{([^{}]+)\}/g, '$1'],
  ];

  for (const [regex, replacement] of symbolMap) {
    result = result.replace(regex, replacement);
  }

  result = result.replace(/\^\{([^{}]+)\}/g, '^($1)').replace(/_\{([^{}]+)\}/g, '_$1');
  result = result.replace(/[{}]/g, '').replace(/[ \t]{2,}/g, ' ');
  return result.trim();
}
