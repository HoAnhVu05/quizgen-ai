import { classifyEndpointIncidentSource, quantaRecoveryBus } from './quantaRecoveryBus';

export async function handleHttpStatusSideEffects(
  res: Response,
  urlStr: string,
  reqMethod: string,
  isAuthEndpoint: boolean,
  isSilentQuanta: boolean,
  clearAuth: () => void
): Promise<void> {
  if (res.status === 429) {
    try {
      const cloned = res.clone();
      const data = await cloned.json();
      const quotaInfo =
        data?.detail && typeof data.detail === 'object' ? data.detail : data;
      if (quotaInfo?.code === 'TOKEN_QUOTA_EXCEEDED' && typeof window !== 'undefined') {
        window.dispatchEvent(new CustomEvent('quizgen:token-quota-exceeded', { detail: quotaInfo }));
      }
    } catch (err) {
      console.warn('[apiClientResponseHandlers] Failed to parse 429 response JSON:', err);
    }
  }

  if (res.status === 403 && !isAuthEndpoint) {
    try {
      const cloned = res.clone();
      const data = await cloned.json();
      const msg = data?.detail || '';
      if (
        typeof msg === 'string' &&
        (msg.includes('bị tạm khóa') || msg.includes('bị khóa') || msg.includes('khóa vĩnh viễn'))
      ) {
        clearAuth();
        if (typeof window !== 'undefined') {
          window.dispatchEvent(new CustomEvent('quizgen:account-locked', { detail: msg }));
        }
      }
    } catch (err) {
      console.warn('[apiClientResponseHandlers] Failed to parse 403 response JSON:', err);
    }
  }

  if (res.status >= 400 && res.status !== 401 && !isAuthEndpoint && !isSilentQuanta) {
    const cleanEp = urlStr.split('?')[0];
    const incSource = classifyEndpointIncidentSource(cleanEp, reqMethod);
    const statusFallbackMap: Record<number, string> = {
      502: `502 Bad Gateway — dịch vụ đích tạm gián đoạn tại ${cleanEp}`,
      503: `503 Service Unavailable — máy chủ tạm quá tải tại ${cleanEp}`,
      504: `504 Gateway Timeout — máy chủ phản hồi quá lâu tại ${cleanEp}`,
    };
    let detailMsg = statusFallbackMap[res.status] || `${res.status} ${res.statusText || ''}`.trim();
    let detailCode = '';
    try {
      const clonedErr = res.clone();
      const errJson = await clonedErr.json();
      if (errJson?.detail && typeof errJson.detail === 'object') {
        detailCode = String(errJson.detail.code || '');
        detailMsg = String(errJson.detail.message || errJson.detail.error || detailMsg);
      } else if (errJson?.detail) {
        detailMsg = String(errJson.detail);
      } else if (errJson?.message) {
        detailMsg = String(errJson.message);
      }
    } catch (err) {
      console.warn('[apiClientResponseHandlers] Failed to parse error response JSON:', err);
    }

    const isTokenQuota429 = res.status === 429 && detailCode === 'TOKEN_QUOTA_EXCEEDED';

    if (!isTokenQuota429 && incSource) {
      quantaRecoveryBus.reportIncident({
        source: incSource,
        operationLabel: `Tác vụ ${cleanEp}`,
        endpoint: cleanEp,
        httpStatus: res.status,
        errorMessage: detailMsg,
      });
    }
  }
}

export async function isRevoked401Message(res: Response): Promise<string | null> {
  try {
    const cloned = res.clone();
    const data = await cloned.json();
    const msg = String(data?.detail || '');
    if (
      msg.includes('ACCOUNT_REVOKED') ||
      msg.includes('SESSION_REVOKED') ||
      msg.includes('bị đăng xuất từ xa') ||
      msg.includes('đã bị thu hồi') ||
      msg.includes('không còn tồn tại') ||
      msg.includes('đã bị xóa') ||
      msg.toLowerCase().includes('mock token')
    ) {
      return msg;
    }
  } catch (err) {
    console.warn('[apiClientResponseHandlers] Failed to parse 401 response JSON:', err);
  }
  return null;
}
