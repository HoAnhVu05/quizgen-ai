/**
 * Helpers for safely normalizing untrusted API / browser strings before
 * persisting into Web Storage or forwarding into validated request paths.
 */

const SAFE_TOKEN_CHARS =
  'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789._:/-@+=';
const SAFE_TOKEN_CHAR_MAP: ReadonlyMap<number, string> = new Map(
  Array.from(SAFE_TOKEN_CHARS, (ch) => [ch.codePointAt(0) ?? 0, ch])
);

/**
 * Rebuild an ASCII token or identifier (JWT, model ID, email) using only
 * explicitly allowlisted character codes. Strips all whitespace, HTML, quotes,
 * and control characters.
 */
export function normalizeAllowlistedAscii(value: unknown, maxLen = 4096): string {
  if (typeof value !== 'string') return '';
  const trimmed = value.trim();
  const limit = Math.min(trimmed.length, maxLen);
  let out = '';
  for (let i = 0; i < limit; i++) {
    const code = Number(trimmed.codePointAt(i));
    const safeChar = SAFE_TOKEN_CHAR_MAP.get(code);
    if (safeChar !== undefined) {
      out += safeChar;
    }
  }
  return out;
}

/**
 * Rebuild a general Unicode text value (display names, faculty, academic title)
 * from validated scalar code points, removing control characters and HTML angle brackets.
 */
export function normalizeSafeUnicodeText(value: unknown, maxLen = 1024): string {
  if (typeof value !== 'string') return '';
  let out = '';
  let count = 0;
  for (const ch of value) {
    if (count >= maxLen) break;
    const cp = Number(ch.codePointAt(0));
    // Skip C0/C1 control chars, DEL, '<' (0x3c), and '>' (0x3e)
    if (
      !Number.isInteger(cp) ||
      cp < 0x20 ||
      cp === 0x3c ||
      cp === 0x3e ||
      (cp >= 0x7f && cp <= 0x9f) ||
      cp > 0x10ffff
    ) {
      continue;
    }
    out += String.fromCodePoint(cp);
    count++;
  }
  return out.trim();
}

export function sanitizeStorageProfile<T>(obj: unknown): T | null {
  if (!obj || typeof obj !== 'object' || Array.isArray(obj)) return null;
  const cleanObj: Record<string, unknown> = {};
  for (const [k, v] of Object.entries(obj)) {
    const cleanKey = normalizeAllowlistedAscii(k, 64);
    if (!cleanKey) continue;
    if (typeof v === 'boolean') {
      cleanObj[cleanKey] = v;
    } else if (typeof v === 'number' && Number.isFinite(v)) {
      cleanObj[cleanKey] = Number(v);
    } else if (typeof v === 'string') {
      const strLimit = cleanKey === 'avatarUrl' && v.startsWith('data:image/') ? 524288 : 65536;
      cleanObj[cleanKey] =
        cleanKey === 'id' || cleanKey === 'email' || cleanKey === 'role'
          ? normalizeAllowlistedAscii(v, 256)
          : normalizeSafeUnicodeText(v, strLimit);
    } else if (Array.isArray(v)) {
      cleanObj[cleanKey] = v.map((item) =>
        typeof item === 'string' ? normalizeSafeUnicodeText(item, 512) : item
      );
    }
  }
  return cleanObj as T;
}

/**
 * Normalize a JSON-serializable object into a plain sanitized JSON string
 * for Web Storage persistence.
 */
export function serializeSafeStorageObject(
  obj: Record<string, unknown>,
  depth = 0
): string {
  const cleanObj: Record<string, unknown> = {};
  for (const [k, v] of Object.entries(obj)) {
    const cleanKey = normalizeAllowlistedAscii(k, 160);
    if (!cleanKey) continue;
    if (typeof v === 'boolean') {
      cleanObj[cleanKey] = v;
    } else if (typeof v === 'number' && Number.isFinite(v)) {
      cleanObj[cleanKey] = Number(v);
    } else if (typeof v === 'string') {
      const strLimit = v.startsWith('data:image/') ? 524288 : 65536;
      cleanObj[cleanKey] = normalizeSafeUnicodeText(v, strLimit);
    } else if (Array.isArray(v)) {
      const cleanArr: string[] = [];
      for (const item of v) {
        if (typeof item === 'string') cleanArr.push(normalizeSafeUnicodeText(item, 512));
      }
      cleanObj[cleanKey] = cleanArr;
    } else if (depth < 2 && v && typeof v === 'object') {
      cleanObj[cleanKey] = JSON.parse(
        serializeSafeStorageObject(v as Record<string, unknown>, depth + 1)
      );
    }
  }
  return JSON.stringify(cleanObj);
}
