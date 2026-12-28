import apiClient, { resolveApiUrl } from '../services/apiClient';

/**
 * Tải file an toàn, sạch sẽ, không mở tab about:blank và không bị lỗi lặp prefix API_BASE.
 */
export async function downloadFileSafely(
  fileName: string,
  fileUrl?: string,
  onShowToast?: (type: 'success' | 'error' | 'warning' | 'info', title: string, message: string) => void
): Promise<boolean> {
  if (!fileUrl) {
    onShowToast?.('warning', 'Không tìm thấy tệp', `Tệp "${fileName}" chưa có đường dẫn tải về.`);
    return false;
  }

  // 1. Chuẩn hóa đường dẫn đầy đủ theo API_BASE (hỗ trợ cả Same-Origin lẫn Subdomain Production)
  const trimmed = fileUrl.trim();
  const isLocalScheme = trimmed.startsWith('blob:') || trimmed.startsWith('data:');
  const cleanUrl = isLocalScheme ? trimmed : resolveApiUrl(trimmed);

  // Gỡ cờ inline=true và gắn cờ download=true để tải tệp gốc thay vì lọt nhánh xem trực tuyến
  let downloadEndpoint = cleanUrl;
  if (!isLocalScheme) {
    const baseOrigin =
      typeof window !== 'undefined' && window.location?.origin && window.location.origin !== 'null'
        ? window.location.origin
        : 'http://localhost';
    const parsed = new URL(cleanUrl, baseOrigin);
    parsed.searchParams.delete('inline');
    if (!parsed.searchParams.has('download')) {
      parsed.searchParams.set('download', 'true');
    }
    downloadEndpoint = /^https?:\/\//i.test(cleanUrl)
      ? parsed.toString()
      : `${parsed.pathname}${parsed.search}${parsed.hash}`;
  }

  onShowToast?.('info', 'Đang tải xuống', `Đang tải tệp "${fileName}" về thiết bị...`);

  try {
    // Ưu tiên tải qua apiClient fetch (hỗ trợ JWT Authorization và xử lý stream an toàn)
    const resp = await apiClient.fetch(downloadEndpoint);
    if (resp.status === 403) {
      let detailMsg = 'Tài liệu chia sẻ chỉ hỗ trợ xem trực tuyến, không cho phép tải tệp gốc.';
      try {
        const body = await resp.json();
        if (typeof body?.detail === 'string' && body.detail.trim()) {
          detailMsg = body.detail.trim();
        }
      } catch {
        // Phản hồi 403 không phải JSON thì dùng thông báo mặc định.
      }
      onShowToast?.('warning', 'Không có quyền tải tệp gốc', detailMsg);
      return false;
    }
    if (!resp.ok) {
      if (resp.status === 404) {
        throw new Error('Tệp không tồn tại trên máy chủ hoặc đã bị dọn dẹp.');
      }
      throw new Error(`Máy chủ phản hồi mã ${resp.status}`);
    }

    const blob = await resp.blob();
    const blobUrl = URL.createObjectURL(blob);

    const a = document.createElement('a');
    a.href = blobUrl;
    a.download = fileName;
    // Không dùng a.target = '_blank' để tránh nhảy tab about:blank
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);

    setTimeout(() => {
      URL.revokeObjectURL(blobUrl);
    }, 1500);

    onShowToast?.('success', 'Tải tệp thành công', `Đã tải xuống "${fileName}".`);
    return true;
  } catch (err: any) {
    console.warn('Fetch blob download error, attempting direct anchor fallback:', err);
    try {
      const a = document.createElement('a');
      a.href = downloadEndpoint;
      a.download = fileName;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      return true;
    } catch (fallbackErr: any) {
      onShowToast?.('error', 'Lỗi tải tệp', err?.message || 'Không thể tải tệp tin về máy.');
      return false;
    }
  }
}
