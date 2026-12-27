const DOCUMENT_STAFF_ROLES = new Set(['admin', 'super_admin', 'head_of_department']);

export function isDocumentStaffRole(role?: string | null): boolean {
  return DOCUMENT_STAFF_ROLES.has(String(role || '').trim().toLowerCase());
}

export function canDownloadTextbookDoc(
  doc?: { isOwner?: boolean; userId?: string } | null,
  currentUser?: { id?: string; role?: string | null } | null
): boolean {
  if (isDocumentStaffRole(currentUser?.role)) {
    return true;
  }
  if (!doc) {
    return false;
  }
  if (typeof doc.isOwner === 'boolean') {
    return doc.isOwner;
  }
  const uid = String(currentUser?.id || '').trim();
  const docUid = String(doc.userId || '').trim();
  if (!uid || !docUid) {
    return false;
  }
  if (uid === docUid) {
    return true;
  }
  if (!uid.endsWith('__stu') && !docUid.endsWith('__stu')) {
    const baseUid = uid.endsWith('__staff') ? uid.slice(0, -7) : uid;
    const baseDocUid = docUid.endsWith('__staff') ? docUid.slice(0, -7) : docUid;
    return Boolean(baseUid && baseUid === baseDocUid);
  }
  return false;
}

const LIBRARY_DOC_PATH_RE = /\/documents\/documents\/[^/]+\/(download|stream)\/?$/i;

export function isLibraryDocumentUrl(url?: string | null): boolean {
  const raw = String(url || '').trim();
  if (!raw || raw.startsWith('blob:') || raw.startsWith('data:')) {
    return false;
  }
  let pathname = raw;
  try {
    pathname = new URL(raw, 'http://localhost').pathname;
  } catch {
    pathname = raw.replace(/[?#].*$/, '');
  }
  return LIBRARY_DOC_PATH_RE.test(pathname);
}

export function canDownloadSharedAttachment(
  opts: {
    url?: string | null;
    isTextbook?: boolean;
    ownerUserId?: string | null;
    isOwner?: boolean;
  },
  currentUser?: { id?: string; role?: string | null } | null
): boolean {
  if (!opts.isTextbook && !isLibraryDocumentUrl(opts.url)) {
    return true;
  }
  return canDownloadTextbookDoc(
    { isOwner: opts.isOwner, userId: opts.ownerUserId ?? undefined },
    currentUser
  );
}
