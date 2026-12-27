import { normalizeAllowlistedAscii } from '../../utils/safeStorageValue';

export const PRIMARY_BOOK_STORAGE_KEY = 'quizgen_selected_book_id';
export const SELECTED_BOOKS_STORAGE_KEY = 'quizgen_selected_book_ids';
export const FOCUSED_BOOK_STORAGE_KEY = 'quizgen_focused_book_id';

function sanitizeBookIds(raw: unknown): string[] {
  if (!Array.isArray(raw)) return [];
  const seen = new Set<string>();
  const out: string[] = [];
  for (const item of raw) {
    const clean = normalizeAllowlistedAscii(typeof item === 'string' ? item : String(item ?? ''), 128);
    if (clean && !seen.has(clean)) {
      seen.add(clean);
      out.push(clean);
    }
  }
  return out;
}

export function loadPersistedSelectedBooks(): string[] {
  try {
    const savedSingle = normalizeAllowlistedAscii(localStorage.getItem(PRIMARY_BOOK_STORAGE_KEY), 128);
    let savedList: string[] = [];
    const rawList = localStorage.getItem(SELECTED_BOOKS_STORAGE_KEY);
    if (rawList) {
      try {
        savedList = sanitizeBookIds(JSON.parse(rawList));
      } catch {
        savedList = [];
      }
    }
    if (savedSingle && savedList.length > 0) {
      // Nếu người dùng vừa bấm "Sinh Đề" cho 1 cuốn khác từ Bước 1 / Q-Group / Dashboard
      return savedList.includes(savedSingle) ? savedList : [savedSingle];
    }
    if (savedList.length > 0) return savedList;
    if (savedSingle) return [savedSingle];
  } catch {}
  return [];
}

export function loadPersistedFocusedBook(selectedBooks: string[]): string {
  try {
    const savedFocused = normalizeAllowlistedAscii(localStorage.getItem(FOCUSED_BOOK_STORAGE_KEY), 128);
    if (savedFocused && selectedBooks.includes(savedFocused)) return savedFocused;
    const savedSingle = normalizeAllowlistedAscii(localStorage.getItem(PRIMARY_BOOK_STORAGE_KEY), 128);
    if (savedSingle && selectedBooks.includes(savedSingle)) return savedSingle;
  } catch {}
  return selectedBooks[0] || '';
}

export function persistSelectedBooks(books: string[], focusedId?: string): void {
  const cleanBooks = sanitizeBookIds(books);
  try {
    if (cleanBooks.length > 0) {
      localStorage.setItem(SELECTED_BOOKS_STORAGE_KEY, JSON.stringify(cleanBooks));
      localStorage.setItem(PRIMARY_BOOK_STORAGE_KEY, cleanBooks[0]);
      const effFocused = focusedId && cleanBooks.includes(focusedId) ? focusedId : cleanBooks[0];
      localStorage.setItem(FOCUSED_BOOK_STORAGE_KEY, effFocused);
    } else {
      localStorage.removeItem(SELECTED_BOOKS_STORAGE_KEY);
      localStorage.removeItem(PRIMARY_BOOK_STORAGE_KEY);
      localStorage.removeItem(FOCUSED_BOOK_STORAGE_KEY);
      localStorage.removeItem('quizgen_selected_book_name');
    }
  } catch {}
}
