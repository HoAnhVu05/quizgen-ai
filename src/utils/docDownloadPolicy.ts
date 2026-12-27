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
