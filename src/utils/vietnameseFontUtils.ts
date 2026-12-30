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
  ['öôù', 'ướ'], ['öôø', 'ườ'], ['öôû', 'ưở'], ['öôõ', 'ưỡ'], ['öôï', 'ượ'], ['öô', 'ươ'],
  ['ÖÔÙ', 'ƯỚ'], ['ÖÔØ', 'ƯỜ'], ['ÖÔÛ', 'ƯỞ'], ['ÖÔÕ', 'ƯỠ'], ['ÖÔÏ', 'ƯỢ'], ['ÖÔ', 'ƯƠ'],
  ['Öơ', 'Ươ'], ['Öờ', 'Ườ'], ['Öớ', 'Ướ'], ['Öở', 'Ưở'], ['Öỡ', 'Ưỡ'], ['Öợ', 'Ượ'],
  ['öơ', 'ươ'], ['öờ', 'ườ'], ['öớ', 'ướ'], ['öở', 'ưở'], ['öỡ', 'ưỡ'], ['öợ', 'ượ'],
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

const TCVN3_CHAR_MAP = new Map<string, string>(TCVN3_PAIRS);
// Chỉ đưa ký tự TCVN3 ĐỘC QUYỀN và trường hợp chữ thường ghép chữ hoa (tÕ, Hµ...) vào trigger; KHÔNG đưa Ô Ó Ò È É Ì Í Ý viết hoa
const TCVN3_STRONG_TOKEN_RE = /(?:[®§¸¶·¹¨»¾¼½Æ©ª«¬¡¢£¤¥¦ø÷þßÐÑØÞÜÖÇËÎÏåæëîïñû]|(?:[a-z][ÕÓÔÒÈÉÌÍÝ])|(?:[a-zA-Z\xa1-\xfe®§][\u00ad\xb5\u03bc])|(?:[\u00ad\xb5\u03bc][a-zA-Z\xa1-\xfe®§]))/;
const TCVN3_ANY_EXCLUSIVE_RE = /[®§¸¶·¹¨»¾¼½Æ©ª«¬¡¢£¤¥¦ø÷þßÐÑØÞÜÕÖÇËÎÏåæëîïñû]/;
const UNICODE_EXT_ONLY_RE = /[\u0102\u0103\u0110\u0111\u0128\u0129\u0168\u0169\u01a0\u01a1\u01af\u01b0\u1ea0-\u1ef9]/;
const MIXED_CASE_ACCENT_UI_RE = /[a-zàáâãèéêìíòóôõùúýăđĩũơưạảấầẩẫậắằẳẵặẹẻẽếềểễệỉịọỏốồổỗộớờởỡợụủứừửữựỳỵỷỹ][ÀÁÂÃÈÉÊÌÍÒÓÔÕÙÚÝĂĐĨŨƠƯẠẢẤẦẨẪẬẮẰẲẴẶẸẺẼẾỀỂỄỆỈỊỌỎỐỒỔỖỘỚỜỞỠỢỤỦỨỪỬỮỰỲỴỶỸ]/;
const LATIN1_VN_VOWEL_UI_RE = /[ÀÁÂÈÉÊÌÍÒÓÔÕÙÚÝàáâèéêìíòóôõùúý]/;

function isStrongTcvn3Token(tok: string): boolean {
  if (!tok || UNICODE_EXT_ONLY_RE.test(tok)) return false;
  if (/^(?:μ|µ)?(?:m|s|g|A|V|F|l|L|m[23]?|kg|cm|mm|nm|km)$/.test(tok)) return false;
  if (tok === '-' || tok === '\u2212' || ((tok.includes('-') || tok.includes('\u2212')) && !TCVN3_ANY_EXCLUSIVE_RE.test(tok))) return false;
  return TCVN3_STRONG_TOKEN_RE.test(tok);
}

function convertTcvn3Token(tok: string, forceSpan = false): string {
  if (!tok || UNICODE_EXT_ONLY_RE.test(tok)) return tok;
  if (!forceSpan && LATIN1_VN_VOWEL_UI_RE.test(tok) && !TCVN3_STRONG_TOKEN_RE.test(tok)) return tok;
  let fixed = tok;
  const hasExclusive = TCVN3_ANY_EXCLUSIVE_RE.test(tok);
  if (forceSpan || hasExclusive || /\u00ad/.test(tok)) {
    fixed = fixed.replace(/([a-zA-Z\xa1-\xfe®§])[-\u00ad]/g, '$1ư').replace(/[-\u00ad]([a-zA-Z\xa1-\xfe®§])/g, 'ư$1');
    if (hasExclusive) fixed = fixed.replace(/([a-zA-Z\xa1-\xfe®§])\u2212/g, '$1ư').replace(/\u2212([a-zA-Z\xa1-\xfe®§])/g, 'ư$1');
  }
  const letters = Array.from(fixed).filter((ch) => /[A-Za-zÀ-ỹ\xa1-\xfe®§]/.test(ch));
  const isAllCaps = letters.length >= 2 && letters.every((ch) => ch === ch.toUpperCase() || '¡¢£¤¥¦§'.includes(ch));
  let out = '';
  for (const ch of fixed) {
    out += TCVN3_CHAR_MAP.get(ch) ?? ch;
  }
  return isAllCaps ? out.toUpperCase() : out;
}

function convertTcvn3ByLine(text: string): string {
  if (!text) return '';
  const protectedMicron = text
    .replace(/(\d+)(\s*)μm\b/g, '$1$2__MICRON_UNIT__')
    .replace(/\bμm\b/g, '__MICRON_UNIT__');
  const lines = protectedMicron.split(/(\r?\n)/);
  const out = lines.map((line) => {
    if (line === '\n' || line === '\r\n' || !line) return line;
    const parts = line.split(/(\s+|[,.;:!?()[\]{}"'/]+)/);
    const hasStrong = parts.some((p) => Boolean(p) && isStrongTcvn3Token(p));
    if (!hasStrong) return line;
    const lineHasExtUnicode = parts.some((p) => Boolean(p) && UNICODE_EXT_ONLY_RE.test(p));
    return parts
      .map((p) => {
        if (!p || /^[\s,.;:!?()[\]{}"'/]+$/.test(p) || UNICODE_EXT_ONLY_RE.test(p)) {
          return p;
        }
        if (lineHasExtUnicode && LATIN1_VN_VOWEL_UI_RE.test(p) && !TCVN3_STRONG_TOKEN_RE.test(p)) {
          return p;
        }
        if (!lineHasExtUnicode && (isStrongTcvn3Token(p) || Array.from(p).some((ch) => TCVN3_CHAR_MAP.has(ch)))) {
          return convertTcvn3Token(p, true);
        }
        if (isStrongTcvn3Token(p) || Array.from(p).some((ch) => TCVN3_CHAR_MAP.has(ch))) {
          return convertTcvn3Token(p, false);
        }
        return p;
      })
      .join('');
  });
  return out.join('').replace(/__MICRON_UNIT__/g, 'μm');
}

/**
 * Chuẩn hóa các chuỗi văn bản hoặc tiêu đề chương mục bị lỗi mã font VNI-Windows/TCVN3/PUA sang Unicode chuẩn.
 */
export function normalizeVietnameseLegacyFont(text: string): string {
  if (!text) return '';
  let result = cleanSymbolFontChars(repairLatexControlChars(text))
    .replace(/\u01a2/g, 'Ư')
    .replace(/\u01a3/g, 'ư');

  // 1. Chỉ kích hoạt VNI khi có dấu hiệu VNI rõ rệt hoặc văn bản không chứa chữ cái Unicode Việt (tránh biến "Toàn bộ" -> "Tồn bộ"!).
  const hasHardVni = /(?:CHUYE[ÅẢ]|CHÒU|DAÀM|UOÁN|[aAeEoOuU][ùøûõï]|ö[ùøûõïô]|ô[ùøûõï]|ño|ñö|ñi|[aA][åäëü]|[eEoO][åä]|[A-Z][ÙØÛÕÏ])/;
  const hasSoftVni = /(?:VÒ|a[âáàãêéèú]|e[âáàã]|o[âáàã])/;
  const hasUnicodeVi = /[\u0102\u0103\u0110\u0111\u01a0\u01a1\u01af\u01b0\u1ea0-\u1ef9]/;
  const isVni = (s: string) => hasHardVni.test(s) || (!hasUnicodeVi.test(s) && hasSoftVni.test(s));
  if (isVni(result) && TCVN3_STRONG_TOKEN_RE.test(result)) {
    result = result.split(/(\r?\n)/).map((ln) => {
      if (ln === '\n' || ln === '\r\n' || !ln) return ln;
      if (isVni(ln)) {
        let s = ln.replace(/\bVÒ\b/g, 'VỊ').replace(/\bCHÒU\b/g, 'CHỊU').replace(/\bDAÀM\b/g, 'DẦM').replace(/\bUOÁN\b/g, 'UỐN').replace(/\bCHUYEÅN\b|\bCHUYEẢN\b/g, 'CHUYỂN');
        for (const [pattern, replacement] of VNI_PAIRS) { if (s.includes(pattern)) s = s.split(pattern).join(replacement); }
        return s;
      }
      return TCVN3_STRONG_TOKEN_RE.test(ln) ? convertTcvn3ByLine(ln) : ln;
    }).join('');
  } else if (isVni(result)) {
    result = result.replace(/\bVÒ\b/g, 'VỊ').replace(/\bCHÒU\b/g, 'CHỊU').replace(/\bDAÀM\b/g, 'DẦM').replace(/\bUOÁN\b/g, 'UỐN').replace(/\bCHUYEÅN\b|\bCHUYEẢN\b/g, 'CHUYỂN');
    for (const [pattern, replacement] of VNI_PAIRS) { if (result.includes(pattern)) result = result.split(pattern).join(replacement); }
  } else if (TCVN3_STRONG_TOKEN_RE.test(result)) {
    result = convertTcvn3ByLine(result);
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

  // Khắc phục chữ tiếng Việt bị PDF tách khoảng trắng trước nguyên âm có dấu (H Ồ, TƯ ỞNG, Th ị, h ệ, khi ển, thi ết, tuy ến...)
  result = result.replace(/\b([tT][uưƯ])\s+(ởng|ỞNG)\b/g, '$1$2');
  result = result.replace(/\b([lL]u)\s+(ận|ẬN)\b/g, '$1$2');
  result = result.replace(
    /\b([A-Za-zÀ-ỹđĐ]{1,5})\s+(ển|ết|ến|ễn|ếc|ơng|iển|iết|iễn|iêc|iêm|iên|iêng|iêp|iêt|ươc|ươn|ương|ươp|ươt|uộc|uốc|uôn|uông|uôt|ỂN|ẾT|ẾN|ỄN|ẾC|ƠNG|IỂN|IẾT|IỄN|ƯƠNG)\b/g,
    '$1$2'
  );
  result = result.replace(
    /(^|[\s,(“"])(CH|GH|KH|NG|NH|PH|QU|TH|TR|ch|gh|kh|ng|nh|ph|qu|th|tr|Ch|Gh|Kh|Ng|Nh|Ph|Qu|Th|Tr|[BCDĐGHKLMNPQRSTVXbcdđghklmnpqrstvx])\s+([àáâãèéêìíòóôõùúăđĩũơưạảấầẩẫậắằẳẵặẹẻẽếềểễệỉịọỏốồổỗộớờởỡợụủứừửữựỳỵỷỹÀÁÂÃÈÉÊÌÍÒÓÔÕÙÚĂĐĨŨƠƯẠẢẤẦẨẪẬẮẰẲẴẶẸẺẼẾỀỂỄỆỈỊỌỎỐỒỔỖỘỚỜỞỠỢỤỦỨỪỬỮỰỲỴỶỸ][a-zA-Zà-ỹÀ-ỸđĐ]*)/g,
    '$1$2$3'
  );

  // Thu gọn khoảng trắng thừa quanh dấu câu tiếng Việt bị PDF tách rời (vd: " , " -> ", ", "( văn bản )" -> "(văn bản)")
  result = result.replace(/\s+([,.;:!?])/g, '$1');
  result = result.replace(/\(\s+/g, '(').replace(/\s+\)/g, ')');
  result = result.replace(/([a-zA-Zà-ỹÀ-ỸđĐ])-\s*\n\s*([a-zA-Zà-ỹÀ-ỸđĐ])/g, '$1$2');

  // Nối lại dòng bị PDF ngắt giữa câu, giữ nguyên tách đoạn (\n\n), tiêu đề Markdown (#), đầu mục La Mã, ký hiệu bullet & thẻ hình vẽ
  result = result.replace(/\r\n/g, '\n').replace(/\n{3,}/g, '\n\n');
  result = result.replace(
    /([^\n.!?:;])\n(?!(?:\n|\s*(?:#{1,6}\s|[-•*+✓✔▪◦○►➢➣❖]\s*|\d+[.)]\s|(?:I{1,3}|IV|VI{0,3}|IX|X)[.)]\s|[A-D]\.\s|[A-Za-z]\)\s|\[HÌNH VẼ:|(?:Câu|CÂU|Chương|CHƯƠNG|Bài|BÀI|Phần|PHẦN|Mục|MỤC|Chapter|Section|Part|Hình|HÌNH|Bảng|BẢNG|Figure|Table)\b)))/g,
    '$1 '
  );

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

const SYMBOL_FONT_MAP: Record<string, string> = {
  '\uf020': ' ', '\uf021': '!', '\uf022': '∀', '\uf023': '#', '\uf024': '∃',
  '\uf025': '%', '\uf026': '&', '\uf027': '∋', '\uf028': '(', '\uf029': ')',
  '\uf02a': '*', '\uf02b': '+', '\uf02c': ',', '\uf02d': '-', '\uf02e': '.', '\uf02f': '/',
  '\uf030': '0', '\uf031': '1', '\uf032': '2', '\uf033': '3', '\uf034': '4',
  '\uf035': '5', '\uf036': '6', '\uf037': '7', '\uf038': '8', '\uf039': '9',
  '\uf03a': ':', '\uf03b': ';', '\uf03c': '<', '\uf03d': '=', '\uf03e': '>', '\uf03f': '?',
  '\uf040': '≅',
  '\uf041': 'Α', '\uf042': 'Β', '\uf043': 'Χ', '\uf044': 'Δ', '\uf045': 'Ε',
  '\uf046': 'Φ', '\uf047': 'Γ', '\uf048': 'Η', '\uf049': 'Ι', '\uf04a': 'ϑ',
  '\uf04b': 'Κ', '\uf04c': 'Λ', '\uf04d': 'Μ', '\uf04e': 'Ν', '\uf04f': 'Ο',
  '\uf050': 'Π', '\uf051': 'Θ', '\uf052': 'Ρ', '\uf053': 'Σ', '\uf054': 'Τ',
  '\uf055': 'Υ', '\uf056': 'ς', '\uf057': 'Ω', '\uf058': 'Ξ', '\uf059': 'Ψ', '\uf05a': 'Ζ',
  '\uf05b': '[', '\uf05c': '∴', '\uf05d': ']', '\uf05e': '⊥', '\uf05f': '_', '\uf060': '‾',
  '\uf061': 'α', '\uf062': 'β', '\uf063': 'χ', '\uf064': 'δ', '\uf065': 'ε',
  '\uf066': 'φ', '\uf067': 'γ', '\uf068': 'η', '\uf069': 'ι', '\uf06a': 'ϕ',
  '\uf06b': 'κ', '\uf06c': 'λ', '\uf06d': 'μ', '\uf06e': 'ν', '\uf06f': 'ο',
  '\uf070': 'π', '\uf071': '•', '\uf072': 'ρ', '\uf073': 'σ', '\uf074': 'τ',
  '\uf075': 'υ', '\uf076': 'ϖ', '\uf077': 'ω', '\uf078': 'ξ', '\uf079': 'ψ', '\uf07a': 'ζ',
  '\uf07b': '{', '\uf07c': '|', '\uf07d': '}', '\uf07e': '~',
  '\uf0a0': ' ', '\uf0a1': 'ϒ', '\uf0a2': '′', '\uf0a3': '≤', '\uf0a4': '/',
  '\uf0a5': '∞', '\uf0a6': 'ƒ', '\uf0a7': '•', '\uf0a8': '•', '\uf0a9': '♥', '\uf0aa': '♠',
  '\uf0ab': '↔', '\uf0ac': '←', '\uf0ad': '↑', '\uf0ae': '→', '\uf0af': '↓',
  '\uf0b0': '°', '\uf0b1': '±', '\uf0b2': '″', '\uf0b3': '≥', '\uf0b4': '×',
  '\uf0b5': '∝', '\uf0b6': '∂', '\uf0b7': '•', '\uf0b8': '÷', '\uf0b9': '≠',
  '\uf0ba': '≡', '\uf0bb': '≈', '\uf0bc': '…', '\uf0bd': '|', '\uf0be': '—', '\uf0bf': '↵',
  '\uf0c0': 'ℵ', '\uf0c1': 'ℑ', '\uf0c2': 'ℜ', '\uf0c3': '℘', '\uf0c4': '⊗',
  '\uf0c5': '⊕', '\uf0c6': '∅', '\uf0c7': '∩', '\uf0c8': '∪', '\uf0c9': '⊃',
  '\uf0ca': '⊇', '\uf0cb': '⊄', '\uf0cc': '⊂', '\uf0cd': '⊆', '\uf0ce': '∈', '\uf0cf': '∉',
  '\uf0d0': '∠', '\uf0d1': '∇', '\uf0d2': '®', '\uf0d3': '©', '\uf0d4': '™',
  '\uf0d5': '∏', '\uf0d6': '√', '\uf0d7': '·', '\uf0d8': '•', '\uf0d9': '∧',
  '\uf0da': '∨', '\uf0db': '⇔', '\uf0dc': '⇐', '\uf0dd': '⇑', '\uf0de': '⇒', '\uf0df': '⇓',
  '\uf0e0': '→', '\uf0e1': '⟨', '\uf0e2': '®', '\uf0e3': '©', '\uf0e4': '™',
  '\uf0e5': '∑', '\uf0e6': '(', '\uf0e7': '|', '\uf0e8': '(', '\uf0e9': '⌈',
  '\uf0ea': '|', '\uf0eb': '⌊', '\uf0ec': '{', '\uf0ed': '{', '\uf0ee': '}', '\uf0ef': '|',
  '\uf0f0': ' ', '\uf0f1': '⟩', '\uf0f2': '∫', '\uf0f3': '∫', '\uf0f4': '|', '\uf0f5': '∫',
  '\uf0f6': ')', '\uf0f7': '|', '\uf0f8': ')', '\uf0f9': '⌉', '\uf0fa': '|', '\uf0fb': '⌋',
  '\uf0fc': '✓', '\uf0fd': '}', '\uf0fe': '}', '\uf0ff': ' ',
};

export function cleanSymbolFontChars(text: string): string {
  if (!text) return '';
  let out = text.replace(/[\uf020-\uf0ff]/g, (ch) => SYMBOL_FONT_MAP[ch] ?? ch);
  out = out.replace(/[\uf8e5-\uf8fe]/g, '');
  return out;
}

const COMBINING_TONE_RE = /[\u0300\u0301\u0303\u0309\u0323]/g;
// Chỉ đánh dấu 4 ký tự tofu mất glyph thật (■ □ ▮ ▯) + PUA chữ gãy + TCVN3, KHÔNG quét cả dải \u25a0-\u25cf làm bắt oan tam giác △ (\u25b3) hay bullet ● ○ ▲ ◆!
const MOJIBAKE_OR_BROKEN_WORD_RE = /[¬¸¶¹»¼½¾ÆÇÐÑØÞ\u0080-\u009f\ue000-\uefff\uf100-\uf8df\ufffd\u25a0\u25a1\u25ac\u25ad\u25ae\u25af\u01a2\u01a3]/;
const TCVN3_TIMES_OR_MU_WORD_RE = /(?:[a-zà-ỹ]×|×[a-zà-ỹ]|µ[bcdfghjknpqrtvwxz])/i;
const SAFE_MATH_OR_SI_TOKEN_RE = /^(?:×+|[A-Z0-9]*×[0-9ijkmnxyzA-Z]?|µ(?:m|g|l|L|s|A|V|F|W|Hz|mol|N|Pa|J|C|T|k)?|σµ)$/;
const SPLIT_RHYME_UI_RE = /^(?:ển|ết|ến|ễn|ếc|ơng|ĩn|iển|iết|iễn|iêc|iêm|iên|iêng|iêp|iêt|ươc|ươn|ương|ươp|ươt|uộc|uốc|uôn|uông|uôt)$/i;
const VN_VOWEL_WITH_TONE_RE = /[àáảãạằắẳẵặầấẩẫậèéẻẽẹềếểễệìíỉĩịòóỏõọồốổỗộờớởỡợùúủũụừứửữựỳýỷỹỵ]/i;
const VN_START_VOWELS = new Set(['a', 'ă', 'â', 'e', 'ê', 'i', 'o', 'ô', 'ơ', 'u', 'ư', 'y']);
const VALID_VN_ONSETS = new Set([
  '', 'b', 'c', 'ch', 'd', 'đ', 'g', 'gh', 'gi', 'h', 'k', 'kh',
  'l', 'm', 'n', 'ng', 'ngh', 'nh', 'p', 'ph', 'qu', 'r', 's',
  't', 'th', 'tr', 'v', 'x',
]);
const VALID_VN_RHYMES = new Set([
  'a', 'ac', 'ach', 'ai', 'am', 'an', 'ang', 'anh', 'ao', 'ap', 'at', 'au', 'ay',
  'ă', 'ăc', 'ăm', 'ăn', 'ăng', 'ăp', 'ăt',
  'â', 'âc', 'âm', 'ân', 'âng', 'âp', 'ât', 'âu', 'ây',
  'e', 'ec', 'em', 'en', 'eng', 'eo', 'ep', 'et',
  'ê', 'êch', 'êm', 'ên', 'ênh', 'êp', 'êt', 'êu',
  'i', 'ia', 'ich', 'iêc', 'iêm', 'iên', 'iêng', 'iêp', 'iêt', 'iêu', 'im', 'in', 'inh', 'ip', 'it', 'iu',
  'o', 'oa', 'oac', 'oach', 'oai', 'oam', 'oan', 'oang', 'oanh', 'oao', 'oap', 'oat', 'oay',
  'oă', 'oăc', 'oăm', 'oăn', 'oăng', 'oăp', 'oăt',
  'oc', 'oe', 'oen', 'oeo', 'oet', 'oi', 'om', 'on', 'ong', 'ooc', 'oong', 'op', 'ot',
  'ô', 'ôc', 'ôi', 'ôm', 'ôn', 'ông', 'ôp', 'ôt',
  'ơ', 'ơi', 'ơm', 'ơn', 'ơp', 'ơt',
  'u', 'ua', 'uâc', 'uân', 'uâng', 'uât', 'uây', 'uc',
  'uê', 'uêch', 'uên', 'uênh', 'uêt', 'ui', 'um', 'un', 'ung',
  'uôc', 'uôi', 'uôm', 'uôn', 'uông', 'uôt',
  'uơ', 'uơi', 'uơn', 'up', 'ut',
  'uy', 'uya', 'uych', 'uyên', 'uyêt', 'uyn', 'uynh', 'uyp', 'uyt', 'uyu',
  'ư', 'ưa', 'ưc', 'ưi', 'ưm', 'ưn', 'ưng',
  'ươc', 'ươi', 'ươm', 'ươn', 'ương', 'ươp', 'ươt', 'ươu', 'ưt', 'ưu',
  'y', 'yêc', 'yêm', 'yên', 'yêng', 'yêt', 'yêu',
  'êc', 'iêng', 'iên', 'iêt',
]);
const SCIENCE_LOANWORDS_UI = new Set([
  'hyđrô', 'hiđrô', 'electrôn', 'prôtôn', 'nơtrôn', 'ête', 'brôm', 'crôm',
  'klô', 'amôniac', 'silic', 'pôlime', 'isô', 'xiclô', 'pêrôxit',
  'lôgic', 'lôgíc', 'ôtô', 'ơclit', 'pư', 'ptư', 'ngtư', 'đc',
]);

function isMojibakeOrBrokenToken(tok: string): boolean {
  if (!tok || SAFE_MATH_OR_SI_TOKEN_RE.test(tok)) return false;
  return (
    MOJIBAKE_OR_BROKEN_WORD_RE.test(tok) ||
    MIXED_CASE_ACCENT_UI_RE.test(tok) ||
    TCVN3_TIMES_OR_MU_WORD_RE.test(tok)
  );
}

function isValidVietnameseSyllableUi(word: string): boolean {
  if (!word || word.length > 9) return false;
  const low = word.toLowerCase();
  if (SCIENCE_LOANWORDS_UI.has(low)) return true;
  if (MIXED_CASE_ACCENT_UI_RE.test(word)) return false;
  if (/[A-Z]/.test(word[0]) && /[a-z]/.test(word) && /[A-Z]/.test(word.slice(1))) return false;
  const nfd = low.normalize('NFD');
  let toneCount = 0;
  let stripped = '';
  for (const ch of nfd) {
    if (ch === '\u0300' || ch === '\u0301' || ch === '\u0303' || ch === '\u0309' || ch === '\u0323') {
      toneCount++;
    } else {
      stripped += ch;
    }
  }
  if (toneCount > 1) return false;
  const base = stripped.normalize('NFC');
  if (!base || /[^a-z\u0103\u00e2\u00ea\u00f4\u01a1\u01b0\u0111]/.test(base)) return false;
  let onset = '';
  if (base.startsWith('ngh')) {
    onset = 'ngh';
  } else if (/^(?:ch|gh|gi|kh|ng|nh|ph|qu|th|tr)/.test(base)) {
    onset = base.slice(0, 2);
  } else if (VN_START_VOWELS.has(base[0])) {
    onset = '';
  } else if (VALID_VN_ONSETS.has(base[0])) {
    onset = base[0];
  } else {
    return false;
  }
  const rhyme = base.slice(onset.length);
  if (!rhyme) return onset === 'gi';
  if (VALID_VN_RHYMES.has(rhyme)) return true;
  if (onset === 'gi' && VALID_VN_RHYMES.has(`i${rhyme}`)) return true;
  if (onset === 'qu' && VALID_VN_RHYMES.has(`u${rhyme}`)) return true;
  return false;
}

/**
 * Kiểm tra danh sách đoạn trích (chunks) trên UI bằng cấu trúc âm vị tiếng Việt + tofu/mojibake thật.
 * Tự động bỏ qua từ in hoa/viết tắt học thuật, ngoại ngữ (Đức/Pháp/CJK/English), và ký hiệu toán/Hóa (×, µm, △P).
 */
export function assessVietnameseFontCorruption(chunks: string[]): {
  isCorrupted: boolean;
  brokenCount: number;
  sampleWords: string[];
} {
  if (!chunks || chunks.length === 0) {
    return { isCorrupted: false, brokenCount: 0, sampleWords: [] };
  }
  const combined = cleanSymbolFontChars(chunks.slice(0, 16).join(' '));
  if (/[\u0400-\u04ff\u4e00-\u9fff\u3040-\u30ff\uac00-\ud7af]/.test(combined) && !/[ăơưđĂƠƯĐ]/.test(combined)) {
    return { isCorrupted: false, brokenCount: 0, sampleWords: [] };
  }
  const hasGermanUmlauts = /[äöüÄÖÜ]/.test(combined);
  const hasFrenchMarkers = /[çÇœŒëïÿ]/.test(combined);
  const tokens =
    combined.match(
      /[A-Za-zÀÁÂÃÈÉÊÌÍÒÓÔÕÙÚÝàáâãèéêìíòóôõùúýĂăÂâÊêÔôƠơƯưĐđĨĩŨũ\u01a2\u01a3\u1ea0-\u1ef9äöüÄÖÜßçÇœŒëïÿ®×¬¸¶µ¹»¼½¾ÆÇÐÑØÞ\u0080-\u009f\ue000-\uefff\uf100-\uf8df\ufffd\u25a0\u25a1\u25ac\u25ad\u25ae\u25af]+/g
    ) || [];
  let brokenCount = 0;
  let hardMojibakeCount = 0;
  let vnCount = 0;
  const samples: string[] = [];

  for (const tok of tokens) {
    if (hasGermanUmlauts && /^[a-zäöüß]+$/i.test(tok) && /[äöüß]/i.test(tok)) {
      continue;
    }
    if (hasFrenchMarkers && /^[a-zàâçéèêëîïôùûüÿœæ]+$/i.test(tok) && !/[ăâêôơưđảãạ]/i.test(tok)) {
      continue;
    }
    const hasMojibake = isMojibakeOrBrokenToken(tok);
    const hasVn = VN_VOWEL_WITH_TONE_RE.test(tok) || /[ăâêôơưđ]/i.test(tok);
    if (!hasMojibake && !hasVn) continue;
    // Bỏ qua từ viết tắt chữ hoa học thuật ngắn (HĐQT, TMĐT, VNĐ...) không chứa mojibake
    if (!hasMojibake && tok === tok.toUpperCase() && tok.length <= 7) {
      const vnVowels = tok.toLowerCase().match(/[aăâeêioôơuưyàáảãạằắẳẵặầấẩẫậèéẻẽẹềếểễệìíỉĩịòóỏõọồốổỗộờớởỡợùúủũụừứửữựỳýỷỹỵ]/g) || [];
      if (vnVowels.length <= 1) continue;
    }
    vnCount++;
    const hasSplitRhyme = SPLIT_RHYME_UI_RE.test(tok);
    const invalidSyllable = !isValidVietnameseSyllableUi(tok);
    if (hasMojibake) hardMojibakeCount++;
    if (hasMojibake || hasSplitRhyme || invalidSyllable) {
      brokenCount++;
      if (samples.length < 5 && !samples.includes(tok)) samples.push(tok);
    }
  }

  const isCorrupted =
    hardMojibakeCount >= 2 ||
    (brokenCount >= 3 && (vnCount === 0 || brokenCount / Math.max(1, vnCount) > 0.06));
  return { isCorrupted, brokenCount, sampleWords: samples };
}
