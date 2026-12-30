/**
 * Token-safe legacy Vietnamese decoder (VNI-Windows / TCVN3) & zero-heuristic display sanitizer.
 * - `sanitizeDisplayText` MUST be used by MathRenderer so Unicode Vietnamese, LaTeX math,
 *   and European proper nouns (Schrödinger, Brønsted, Ångström, Möbius) are NEVER mutated.
 * - `normalizeVietnameseLegacyFontImpl` masks math spans and decodes VNI strictly per-token.
 */

export const VNI_PAIRS: [string, string][] = [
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
  ['CHUYEÅN', 'CHUYỂN'], ['CHUYEẢN', 'CHUYỂN'],
  ['DAÀM', 'DẦM'], ['CHÒU', 'CHỊU'], ['UOÁN', 'UỐN'],
  ['Ñ', 'Đ'], ['ñ', 'đ'],
  ['æ', 'ỉ'], ['î', 'ỵ'], ['Î', 'Ỵ'],
];

const VNI_EXACT_WORDS = new Set(['VÒ', 'CHÒU', 'DAÀM', 'UOÁN', 'CHUYEÅN', 'CHUYEẢN']);
const VNI_HARD_PAIR_RE = /(?:[aAeEoOuU][ùøûõï]|ö[ùøûõïô]|ô[ùøûõï]|ño|ñö|ñi|[aA][åäëü]|[eEoO][åä]|[A-Z][ÙØÛÕÏ]|Ñ[A-ZÀ-Ỹ])/;
const VNI_SOFT_PAIR_RE = /(?:a[âáàãêéèú]|e[âáàã]|o[âáàã])/;
const VNI_LOWER_EXACT_RE = /^[ñÑ][aAeEiIoOuUyY]+[bcdfghklmnpqrstvwxz]*$/;
const UNICODE_EXT_ONLY_RE = /[\u0102\u0103\u0110\u0111\u0128\u0129\u0168\u0169\u01a0\u01a1\u01af\u01b0\u1ea0-\u1ef9]/;
const MATH_SEGMENT_RE = /\$\$[\s\S]+?\$\$|\$[^$\n]+?\$|\\\[[\s\S]+?\\\]|\\\([\s\S]+?\\\)/g;
const SPLIT_SEP_RE = /(\s+|[,.;:!?()[\]{}"'/]+)/;
const PURE_SEP_RE = /^[\s,.;:!?()[\]{}"'/]+$/;

export interface LegacyDecodeHelpers {
  repairLatexControlChars: (s: string) => string;
  cleanSymbolFontChars: (s: string) => string;
  repairBrokenCmapVietnamese: (s: string) => string;
  convertTcvn3ByLine: (s: string) => string;
  isValidVietnameseSyllableUi: (word: string) => boolean;
  tcvn3StrongTokenRe: RegExp;
}

/** Safe render-time sanitizer: ZERO VNI/TCVN3/CMap heuristic guessing. */
export function sanitizeDisplayTextImpl(
  text: string,
  repairLatexControlChars: (s: string) => string,
  cleanSymbolFontChars: (s: string) => string
): string {
  if (!text) return '';
  const cleaned = cleanSymbolFontChars(repairLatexControlChars(text))
    .replace(/\u01a2/g, 'Ư')
    .replace(/\u01a3/g, 'ư');
  try {
    return cleaned.normalize('NFC');
  } catch {
    return cleaned;
  }
}

function isVniToken(
  tok: string,
  lineHasUnicodeVi: boolean,
  isValidVnSyllable: (w: string) => boolean
): boolean {
  if (!tok || UNICODE_EXT_ONLY_RE.test(tok) || isValidVnSyllable(tok)) return false;
  if (VNI_EXACT_WORDS.has(tok)) return true;
  if (VNI_HARD_PAIR_RE.test(tok)) return true;
  if (/[ñÑ]/.test(tok) && tok.length <= 7 && VNI_LOWER_EXACT_RE.test(tok)) return true;
  if (/[a-zà-ỹ][åäëüÅÄËÜ]|[A-Z][ÅÄËÜ]/.test(tok) && !lineHasUnicodeVi) return true;
  if (!lineHasUnicodeVi && VNI_SOFT_PAIR_RE.test(tok)) return true;
  return false;
}

function decodeVniToken(tok: string): string {
  let s = tok
    .replace(/\bVÒ\b/g, 'VỊ')
    .replace(/\bCHÒU\b/g, 'CHỊU')
    .replace(/\bDAÀM\b/g, 'DẦM')
    .replace(/\bUOÁN\b/g, 'UỐN')
    .replace(/\bCHUYEÅN\b|\bCHUYEẢN\b/g, 'CHUYỂN');
  for (const [pattern, replacement] of VNI_PAIRS) {
    if (s.includes(pattern)) s = s.split(pattern).join(replacement);
  }
  return s;
}

function convertVniByLine(
  text: string,
  isValidVnSyllable: (w: string) => boolean
): { out: string; converted: boolean } {
  let converted = false;
  const lines = text.split(/(\r?\n)/);
  const out = lines.map((ln) => {
    if (!ln || ln === '\n' || ln === '\r\n') return ln;
    const lineHasUnicodeVi = UNICODE_EXT_ONLY_RE.test(ln);
    const parts = ln.split(SPLIT_SEP_RE);
    return parts
      .map((p) => {
        if (!p || PURE_SEP_RE.test(p)) return p;
        if (isVniToken(p, lineHasUnicodeVi, isValidVnSyllable)) {
          converted = true;
          return decodeVniToken(p);
        }
        return p;
      })
      .join('');
  });
  return { out: out.join(''), converted };
}

export function normalizeVietnameseLegacyFontImpl(
  text: string,
  helpers: LegacyDecodeHelpers
): string {
  if (!text) return '';
  let result = sanitizeDisplayTextImpl(
    text,
    helpers.repairLatexControlChars,
    helpers.cleanSymbolFontChars
  );

  // Protect LaTeX math segments so legacy encoding heuristics NEVER touch formulas
  const mathSpans: string[] = [];
  result = result.replace(MATH_SEGMENT_RE, (m) => {
    mathSpans.push(m);
    return `__MATHSEG_${mathSpans.length - 1}__`;
  });

  // 1. Token-level VNI decoding (never whole-string replace across clean Unicode or European names)
  const vniRes = convertVniByLine(result, helpers.isValidVietnameseSyllableUi);
  result = vniRes.out;

  // 2. Token-level TCVN3 decoding only on lines that still carry strong TCVN3 evidence
  if (helpers.tcvn3StrongTokenRe.test(result)) {
    result = result
      .split(/(\r?\n)/)
      .map((ln) =>
        !ln || ln === '\n' || ln === '\r\n'
          ? ln
          : helpers.tcvn3StrongTokenRe.test(ln)
            ? helpers.convertTcvn3ByLine(ln)
            : ln
      )
      .join('');
  }

  // 3. Broken CMap repair & historical PDF glyph artifacts
  result = helpers.repairBrokenCmapVietnamese(result);
  result = result.replace(/\bCh-ng\b/g, 'Chương').replace(/\bCH-NG\b/g, 'CHƯƠNG');
  result = result.replace(/(?<![0-9]),nh\s+s,ng\b/gi, 'ánh sáng');
  result = result.replace(/(Chương\s+\d+)([A-ZÀ-Ỹ])/g, '$1: $2');

  // Restore protected math spans verbatim
  for (let i = 0; i < mathSpans.length; i++) {
    result = result.replace(`__MATHSEG_${i}__`, mathSpans[i]);
  }

  try {
    result = result.normalize('NFC');
  } catch {}
  return result.trim();
}
