import { sanitizeAvatarUri } from './securitySanitizer';
import { normalizeAllowlistedAscii, serializeSafeStorageObject } from './safeStorageValue';

/**
 * avatarHelper.ts - Tiện ích chuẩn hóa và đồng bộ Avatar toàn hệ thống QuizGen AI
 * Đảm bảo avatar người dùng (Google photo / tải lên cá nhân / khởi tạo theo tên)
 * xuất hiện đồng nhất 100% ở mọi màn hình: Trang cá nhân, Diễn đàn, QGroup, Sidebar...
 */

const MEMORY_AVATAR_CACHE = new Map<string, string>();

const GRADIENT_PALETTES = [
  'from-[#008689] to-[#00a896]', // Teal UTH
  'from-indigo-600 to-blue-600',
  'from-violet-600 to-purple-600',
  'from-sky-600 to-cyan-600',
  'from-emerald-600 to-teal-600',
  'from-amber-600 to-orange-600',
  'from-rose-600 to-pink-600',
  'from-slate-700 to-slate-900',
];

/**
 * Nhận diện tài khoản Ban Quản trị Hệ thống QuizGen AI để dùng mặc định Logo thương hiệu QuizGen AI.
 */
export function isSystemAdminIdentity(email?: string | null, name?: string | null): boolean {
  const cleanEmail = (email || '').trim().toLowerCase();
  const cleanName = (name || '').trim();
  return (
    cleanEmail === 'quizgen.ai.team@gmail.com' ||
    /^quizgen\s*ai$/i.test(cleanName) ||
    /^(?:(?:admin|ths\.?|ts\.?)\s+)*ban\s+quản\s+trị(?:\s+quizgen\s*ai)?$/i.test(cleanName)
  );
}

/**
 * Lấy URL Logo thương hiệu QuizGen AI đang áp dụng (đồng bộ với Logo Web trên Sidebar & Header).
 */
export function getSystemBrandLogoUrl(): string {
  try {
    if (typeof localStorage !== 'undefined') {
      const cached = localStorage.getItem('quizgen_brand_logo_url');
      if (cached && cached.trim()) {
        const safe = sanitizeAvatarUri(cached);
        if (safe) return safe;
        if (cached.trim().startsWith('/')) return cached.trim();
      }
    }
  } catch {
    // ignore storage errors
  }
  return '/logo.png';
}

/**
 * Tạo màu nền gradient cố định, xác định (deterministic) dựa trên hash của tên hoặc email
 */
export function getAvatarGradient(identifier?: string | null): string {
  if (!identifier) return GRADIENT_PALETTES[0];
  if (isSystemAdminIdentity(identifier, identifier)) return GRADIENT_PALETTES[0];
  let hash = 0;
  const str = identifier.trim().toLowerCase();
  for (let i = 0; i < str.length; i++) {
    hash = Math.trunc(Math.imul(31, hash) + str.charCodeAt(i));
  }
  const index = Math.abs(hash) % GRADIENT_PALETTES.length;
  return GRADIENT_PALETTES[index];
}

/**
 * Chuẩn hóa và trích xuất 2 chữ cái viết tắt chuẩn (Initials) theo tên người Việt
 * Tự động loại bỏ học hàm học vị (TS, ThS, PGS, GS, KS, KTS, Admin...)
 */
export function getInitials(name?: string | null, email?: string | null): string {
  const cleanEmail = (email || '').trim().toLowerCase();
  let cleanName = (name || '').trim();

  // Loại bỏ các tiền tố học hàm học vị phổ biến (kể cả ghép nhiều tiền tố như "ThS. Ban Quản trị ...")
  cleanName = cleanName
    .replace(/^(?:(?:PGS\.?\s*TS\.?|GS\.?\s*TS\.?|TS\.?|ThS\.?|KS\.?|KTS\.?|Admin|Ban Quản trị)\s+)+/i, '')
    .trim();

  if (
    cleanEmail === 'quizgen.ai.team@gmail.com' ||
    /^quizgen\s*ai$/i.test(cleanName) ||
    /^ban\s+quản\s+trị(?:\s+quizgen\s*ai)?$/i.test((name || '').trim())
  ) {
    return 'Q';
  }

  if (cleanName) {
    const parts = cleanName.split(/\s+/).filter(Boolean);
    if (parts.length === 1) {
      return parts[0].slice(0, 2).toUpperCase();
    }
    if (parts.length >= 2) {
      // Lấy chữ cái lót và chữ cái tên chính (Chuẩn phong cách danh tính Việt Nam)
      const last = parts[parts.length - 1];
      const prev = parts[parts.length - 2];
      return `${prev[0] || ''}${last[0] || ''}`.toUpperCase();
    }
  }

  if (email) {
    const userPart = email.split('@')[0].replace(/[^a-zA-Z0-9]/g, '');
    if (userPart.length >= 2) {
      return userPart.slice(0, 2).toUpperCase();
    }
    return userPart.toUpperCase() || 'QG';
  }

  return 'QG';
}

/**
 * Tra cứu Avatar URL theo email hoặc tên từ kho lưu trữ đồng bộ client
 */
export function getUserAvatarUrl(email?: string | null, name?: string | null): string | null {
  if (!email && !name) return null;

  try {
    const cleanEmail = (email || '').trim().toLowerCase();

    // 1. Kiểm tra session hiện tại (ưu tiên sessionStorage của tab hiện tại trước localStorage dùng chung)
    for (const rawUserStr of [
      typeof sessionStorage !== 'undefined' ? sessionStorage.getItem('quizgen_user') : null,
      typeof localStorage !== 'undefined' ? localStorage.getItem('quizgen_user') : null,
    ]) {
      if (!rawUserStr) continue;
      try {
        const cu = JSON.parse(rawUserStr);
        const cuEmail = String(cu?.email || '').trim().toLowerCase();
        const cuName = String(cu?.fullName || '').trim().toLowerCase();
        const matchesEmail = Boolean(cleanEmail && cuEmail && cuEmail === cleanEmail);
        const matchesName = Boolean(!cleanEmail && name && cuName && cuName === name.trim().toLowerCase());
        if (matchesEmail || matchesName) {
          const validCurAvt = sanitizeAvatarUri(cu?.avatarUrl);
          if (validCurAvt) return validCurAvt;
          // Nếu chính tài khoản đang đăng nhập chủ động xóa ảnh (avatarUrl === ''), giữ mặc định, không lấy lại cache cũ
          if (matchesEmail && Object.prototype.hasOwnProperty.call(cu, 'avatarUrl')) {
            return null;
          }
        }
      } catch {
        // Bỏ qua JSON lỗi
      }
    }

    // 1b. Kiểm tra bộ nhớ đệm phiên hiện tại (không bị mất khi localStorage đầy)
    if (cleanEmail) {
      const memCached = MEMORY_AVATAR_CACHE.get(cleanEmail);
      if (memCached) return memCached;
    }

    // 2. Tra cứu từ kho lưu trữ avatar tập trung quizgen_user_avatars
    if (cleanEmail) {
      const avatarsMap = JSON.parse(localStorage.getItem('quizgen_user_avatars') || '{}');
      if (avatarsMap[cleanEmail]) {
        return avatarsMap[cleanEmail];
      }
      // Tra cứu case-insensitive
      const lowerKeys = Object.keys(avatarsMap);
      const matchedKey = lowerKeys.find((k) => k.toLowerCase() === cleanEmail);
      if (matchedKey && avatarsMap[matchedKey]) {
        return avatarsMap[matchedKey];
      }
    }

    // 3. Tra cứu từ Google Profiles cache
    if (cleanEmail) {
      const gProfiles = JSON.parse(localStorage.getItem('quizgen_google_profiles') || '{}');
      if (gProfiles[cleanEmail]?.avatarUrl) {
        return gProfiles[cleanEmail].avatarUrl;
      }
    }

    // 4. Tra cứu từ danh sách người dùng đã đăng ký
    const registeredUsers = JSON.parse(localStorage.getItem('quizgen_registered_users') || '[]');
    if (Array.isArray(registeredUsers)) {
      const found = registeredUsers.find(
        (u: any) =>
          (cleanEmail && u.email && u.email.toLowerCase() === cleanEmail) ||
          (name && u.fullName && u.fullName.toLowerCase() === name.trim().toLowerCase())
      );
      if (found?.avatarUrl) {
        return found.avatarUrl;
      }
    }
  } catch (err) {
    console.warn('Lỗi tra cứu avatar:', err);
  }

  return null;
}

/**
 * Lưu avatar vào kho đồng bộ client và thông báo toàn bộ app cập nhật tức thì
 */
export function saveUserAvatarSync(email: string, avatarUrl: string): void {
  const cleanEmail = normalizeAllowlistedAscii(email, 160).toLowerCase();
  const safeAvatarUrl = sanitizeAvatarUri(avatarUrl);
  if (!cleanEmail || !safeAvatarUrl) return;
  const prevCached = MEMORY_AVATAR_CACHE.get(cleanEmail);
  MEMORY_AVATAR_CACHE.set(cleanEmail, safeAvatarUrl);
  try {
    const rawMap = JSON.parse(localStorage.getItem('quizgen_user_avatars') || '{}');
    const avatarsMap: Record<string, unknown> =
      rawMap && typeof rawMap === 'object' && !Array.isArray(rawMap) ? { ...rawMap } : {};
    const prevStored = typeof avatarsMap[cleanEmail] === 'string' ? String(avatarsMap[cleanEmail]) : '';
    if (prevStored === safeAvatarUrl && prevCached === safeAvatarUrl) {
      return;
    }
    avatarsMap[cleanEmail] = safeAvatarUrl;
    try {
      localStorage.setItem('quizgen_user_avatars', serializeSafeStorageObject(avatarsMap));
    } catch {
      // Fallback: bỏ qua nếu localStorage đầy dung lượng, vẫn giữ trong MEMORY_AVATAR_CACHE
    }

    // Chỉ phát sự kiện toàn cục khi URL avatar thực sự thay đổi
    if (typeof window !== 'undefined' && prevStored !== safeAvatarUrl) {
      window.dispatchEvent(
        new CustomEvent('quizgen:avatar-updated', {
          detail: { email: cleanEmail, avatarUrl: safeAvatarUrl },
        })
      );
    }
  } catch (err) {
    console.error('Lỗi lưu trữ avatar đồng bộ:', err);
  }
}

/**
 * Xóa avatar tùy chỉnh theo email để quay về avatar chữ cái mặc định và phát sự kiện đồng bộ toàn hệ thống
 */
export function clearUserAvatarSync(email?: string | null): void {
  if (!email) return;
  try {
    const cleanEmail = normalizeAllowlistedAscii(email, 160).toLowerCase();
    if (!cleanEmail) return;
    MEMORY_AVATAR_CACHE.delete(cleanEmail);
    try {
      const rawMap = JSON.parse(localStorage.getItem('quizgen_user_avatars') || '{}');
      if (rawMap && typeof rawMap === 'object' && !Array.isArray(rawMap) && cleanEmail in rawMap) {
        delete rawMap[cleanEmail];
        localStorage.setItem('quizgen_user_avatars', serializeSafeStorageObject(rawMap));
      }
    } catch {
      // Bỏ qua lỗi quota localStorage
    }
    try {
      const gProfiles = JSON.parse(localStorage.getItem('quizgen_google_profiles') || '{}');
      if (gProfiles && typeof gProfiles === 'object' && !Array.isArray(gProfiles) && gProfiles[cleanEmail]?.avatarUrl) {
        gProfiles[cleanEmail] = { ...gProfiles[cleanEmail], avatarUrl: '' };
        localStorage.setItem('quizgen_google_profiles', serializeSafeStorageObject(gProfiles));
      }
    } catch {
      // Bỏ qua lỗi quota localStorage
    }
    try {
      const regList = JSON.parse(localStorage.getItem('quizgen_registered_users') || '[]');
      if (Array.isArray(regList)) {
        let regChanged = false;
        const nextList = regList.map((u: any) => {
          if (u && String(u.email || '').trim().toLowerCase() === cleanEmail && u.avatarUrl) {
            regChanged = true;
            return { ...u, avatarUrl: '' };
          }
          return u;
        });
        if (regChanged) {
          localStorage.setItem('quizgen_registered_users', JSON.stringify(nextList));
        }
      }
    } catch {
      // Bỏ qua lỗi JSON
    }
    for (const store of [sessionStorage, localStorage]) {
      try {
        const rawUser = store.getItem('quizgen_user');
        if (!rawUser) continue;
        const parsed = JSON.parse(rawUser);
        if (parsed && String(parsed.email || '').trim().toLowerCase() === cleanEmail && parsed.avatarUrl) {
          parsed.avatarUrl = '';
          store.setItem('quizgen_user', serializeSafeStorageObject(parsed));
        }
      } catch {
        // Bỏ qua lỗi JSON
      }
    }
    if (typeof window !== 'undefined') {
      window.dispatchEvent(
        new CustomEvent('quizgen:avatar-updated', {
          detail: { email: cleanEmail, avatarUrl: '' },
        })
      );
    }
  } catch (err) {
    console.error('Lỗi xóa avatar đồng bộ:', err);
  }
}

/**
 * Nạp toàn bộ danh mục Avatar của tất cả người dùng trong hệ thống từ backend
 * Đảm bảo mọi tài khoản (dù mới đăng nhập trên trình duyệt khác) đều nhìn thấy đúng avatar của đồng nghiệp
 */
export async function syncGlobalAvatarsFromBackend(emails?: string[]): Promise<void> {
  try {
    const token =
      localStorage.getItem('quizgen_auth_token') ||
      sessionStorage.getItem('quizgen_auth_token') ||
      '';
    if (!token) return;
    const rawBase = ((import.meta as any).env?.VITE_API_BASE_URL || '/api/v1').trim();
    const baseNormalized = rawBase.replace(/\/+$/, '');
    const qs =
      Array.isArray(emails) && emails.length > 0
        ? `?emails=${encodeURIComponent(
            Array.from(new Set(emails.map((e) => String(e || '').trim().toLowerCase()).filter((e) => e.includes('@'))))
              .slice(0, 200)
              .join(',')
          )}`
        : '';

    const res = await fetch(`${baseNormalized}/auth/users/avatars${qs}`, {
      headers: { Authorization: `Bearer ${token}` },
    }).catch(() => null);
    if (!res || !res.ok) return;

    const data = await res.json().catch(() => null);
    if (data && data.avatars && typeof data.avatars === 'object') {
      const existing = JSON.parse(localStorage.getItem('quizgen_user_avatars') || '{}');
      let changed = false;
      const serverKeys = new Set<string>();

      for (const [email, avt] of Object.entries(data.avatars)) {
        const cleanEmail = email.toLowerCase();
        const safeAvt = sanitizeAvatarUri(avt);
        if (safeAvt) {
          serverKeys.add(cleanEmail);
          MEMORY_AVATAR_CACHE.set(cleanEmail, safeAvt);
          if (existing[cleanEmail] !== safeAvt) {
            existing[cleanEmail] = safeAvt;
            changed = true;
          }
        }
      }

      for (const oldKey of Object.keys(existing)) {
        const lowerOld = oldKey.toLowerCase();
        if (!serverKeys.has(lowerOld)) {
          delete existing[oldKey];
          MEMORY_AVATAR_CACHE.delete(lowerOld);
          changed = true;
        }
      }

      if (changed) {
        try {
          localStorage.setItem('quizgen_user_avatars', serializeSafeStorageObject(existing));
        } catch {
          // Bỏ qua nếu localStorage vượt giới hạn dung lượng
        }
        if (typeof window !== 'undefined') {
          window.dispatchEvent(
            new CustomEvent('quizgen:avatar-updated', {
              detail: { globalSync: true },
            })
          );
        }
      }
    }
  } catch (err) {
    console.warn('[AVATAR SYNC] Không thể tải danh sách avatar từ backend:', err);
  }
}

