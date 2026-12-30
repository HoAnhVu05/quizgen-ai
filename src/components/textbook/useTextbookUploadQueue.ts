import { useState, useEffect, useCallback, useRef } from 'react';
import { TextbookFile, UserProfile, UserSubscriptionInfo } from '../../types';
import apiClient, { isMockAuthAllowedClient } from '../../services/apiClient';
import {
  DEFAULT_UPLOAD_POLICY,
  fetchPublicSystemConfig,
  getCachedSystemConfig,
  resolveUploadTierPolicy,
  SYSTEM_CONFIG_EVENT,
  SystemOperationalConfig,
  UploadPolicyConfig,
} from '../../utils/systemConfig';
import { formatUploadProgressStage, uploadFileSmart } from './chunkedUploadClient';
import { R2_UPLOAD_THRESHOLD_BYTES, tryUploadDocumentViaR2 } from './r2DirectUploadClient';
import {
  API_BASE,
  clearAiGenDocsCache,
  computeBatchUploadProgress,
  DuplicateModalData,
  UploadProgressState,
} from './textbookDocHelpers';

interface UseTextbookUploadQueueParams {
  textbooks: TextbookFile[];
  subscriptionInfo?: UserSubscriptionInfo | null;
  currentUser?: UserProfile | null;
  onShowToast: (type: 'success' | 'info' | 'warning' | 'error', title: string, message: string) => void;
  onOpenPricingModal?: () => void;
  fetchDocuments: (silent?: boolean) => Promise<void>;
  fetchUploadGuardStatus: () => Promise<void>;
  pendingPollCountRef: React.MutableRefObject<number>;
  setDuplicateModalData: React.Dispatch<React.SetStateAction<DuplicateModalData | null>>;
}

export function useTextbookUploadQueue({
  textbooks,
  subscriptionInfo,
  currentUser,
  onShowToast,
  onOpenPricingModal,
  fetchDocuments,
  fetchUploadGuardStatus,
  pendingPollCountRef,
  setDuplicateModalData,
}: UseTextbookUploadQueueParams) {
  const [isUploading, setIsUploading] = useState(false);
  const [uploadProgressState, setUploadProgressState] = useState<UploadProgressState | null>(null);
  const [scanLanguage, setScanLanguage] = useState<string>('auto');
  const [sysMaxUploadMb, setSysMaxUploadMb] = useState<number>(() => getCachedSystemConfig().max_upload_mb);
  const [uploadPolicy, setUploadPolicy] = useState<UploadPolicyConfig>(
    () => getCachedSystemConfig().upload_policy || DEFAULT_UPLOAD_POLICY
  );
  const activeXhrRef = useRef<{ abort: () => void } | null>(null);
  const uploadAbortedRef = useRef(false);
  const isUploadingRef = useRef(false);
  const hideProgressTimerRef = useRef<number | null>(null);

  useEffect(() => {
    return () => {
      if (hideProgressTimerRef.current !== null) {
        window.clearTimeout(hideProgressTimerRef.current);
        hideProgressTimerRef.current = null;
      }
    };
  }, []);

  const planCodeUpper = String(subscriptionInfo?.plan_code || 'FREE').trim().toUpperCase();
  const isFreePlan = subscriptionInfo ? Boolean(subscriptionInfo.is_free) || planCodeUpper === 'FREE' : true;
  const isEnterprise = planCodeUpper === 'ENTERPRISE';
  const isPro = !isFreePlan || isEnterprise;
  const planName =
    subscriptionInfo?.plan_name?.trim() ||
    (isEnterprise ? 'Gói Khoa & Bộ Môn' : isPro ? (planCodeUpper.startsWith('PRO') ? 'Gói PRO' : `Gói ${planCodeUpper}`) : 'Gói Miễn Phí');

  useEffect(() => {
    let active = true;
    void fetchPublicSystemConfig().then((cfg) => {
      if (!active) return;
      if (cfg.max_upload_mb) setSysMaxUploadMb(cfg.max_upload_mb);
      if (cfg.upload_policy) setUploadPolicy(cfg.upload_policy);
    });
    const onCfgUpdate = (e: Event) => {
      const detail = (e as CustomEvent<SystemOperationalConfig>).detail;
      if (detail?.max_upload_mb) setSysMaxUploadMb(detail.max_upload_mb);
      if (detail?.upload_policy) setUploadPolicy(detail.upload_policy);
    };
    window.addEventListener(SYSTEM_CONFIG_EVENT, onCfgUpdate);
    return () => {
      active = false;
      window.removeEventListener(SYSTEM_CONFIG_EVENT, onCfgUpdate);
    };
  }, []);

  const isExemptRole = ['admin', 'super_admin', 'head_of_department'].includes(
    String(currentUser?.role || '').toLowerCase()
  );
  const activeTierPolicy = resolveUploadTierPolicy(uploadPolicy, planCodeUpper, subscriptionInfo?.quotas, isExemptRole);
  const maxUploadMb = activeTierPolicy.max_mb || (isEnterprise ? 80 : isPro ? sysMaxUploadMb || 50 : 15);
  const maxDocsLimit = isExemptRole ? 999999 : activeTierPolicy.max_docs || (isPro ? 999999 : 3);
  const activeDocsCount = textbooks.filter(
    (t) => !['error', 'cancelled', 'awaiting_ocr_confirm', 'awaiting_lineage_confirm', 'quarantined', 'rejected_final'].includes(t.status)
  ).length;

  const handleUploadFiles = async (files: File[], opts?: { parentDocumentId?: string; versionNote?: string }) => {
    if (!files || files.length === 0 || isUploadingRef.current) return;
    const validFiles: File[] = [];
    for (const f of files) {
      const lastDot = f.name.lastIndexOf('.');
      const ext = lastDot > 0 ? f.name.slice(lastDot + 1).toLowerCase() : '';
      if (ext === 'doc') {
        onShowToast(
          'warning',
          'Định dạng Word cũ (.doc) chưa hỗ trợ trực tiếp',
          `Vui lòng mở "${f.name}" bằng Word và chọn Save As sang .docx rồi tải lên lại.`
        );
        continue;
      }
      if (!['pdf', 'docx', 'txt'].includes(ext)) {
        onShowToast('error', 'Định dạng không hỗ trợ', `Tệp "${f.name}" không hợp lệ. Chỉ cho phép PDF (.pdf), Word (.docx) và TXT.`);
        continue;
      }
      if (f.size <= 0) {
        onShowToast('error', 'Tệp trống không hợp lệ', `Tệp "${f.name}" có dung lượng 0 byte. Vui lòng chọn tệp có nội dung.`);
        continue;
      }
      if (f.size > maxUploadMb * 1024 * 1024) {
        onShowToast('error', 'Tệp quá lớn', `Tệp "${f.name}" vượt quá dung lượng tối đa (${maxUploadMb}MB).`);
        continue;
      }
      validFiles.push(f);
    }
    if (validFiles.length === 0) return;

    if (!opts?.parentDocumentId && maxDocsLimit < 999999) {
      const remainingQuota = Math.max(0, maxDocsLimit - activeDocsCount);
      if (remainingQuota <= 0) {
        onShowToast('warning', 'Đã Đạt Hạn Mức Gói Hiện Tại', `Tài khoản chỉ cho phép lưu trữ tối đa ${maxDocsLimit} giáo trình. Vui lòng nâng cấp lên PRO!`);
        onOpenPricingModal?.();
        return;
      }
      if (validFiles.length > remainingQuota) {
        onShowToast('warning', 'Giới hạn số lượng nạp', `Gói hiện tại chỉ còn nạp thêm được ${remainingQuota} tài liệu.`);
        validFiles.splice(remainingQuota);
      }
    }

    if (hideProgressTimerRef.current !== null) {
      window.clearTimeout(hideProgressTimerRef.current);
      hideProgressTimerRef.current = null;
    }
    isUploadingRef.current = true;
    setIsUploading(true);
    pendingPollCountRef.current = 0;
    const totalFiles = validFiles.length;
    let successCount = 0;
    const token = apiClient.getAccessToken() || localStorage.getItem('quizgen_auth_token') || localStorage.getItem('quizgen_token');
    if (!isMockAuthAllowedClient() && token && token.startsWith('mock-jwt-')) {
      apiClient.notifyAuthRevoked('Phiên đăng nhập cũ (mock token) bị vô hiệu hóa ở môi trường Production. Vui lòng đăng nhập lại.');
      isUploadingRef.current = false;
      setIsUploading(false);
      return;
    }
    const headers: Record<string, string> = {};
    if (token) headers['Authorization'] = `Bearer ${token}`;
    if (currentUser?.id) headers['X-User-Id'] = currentUser.id;

    try {
      let batchMaxPct = 0;
      for (let idx = 0; idx < totalFiles; idx++) {
        const file = validFiles[idx];
        const totalMB = (file.size / (1024 * 1024)).toFixed(1);
        const startPct = computeBatchUploadProgress(idx, totalFiles, 0, batchMaxPct);
        batchMaxPct = startPct;
        setUploadProgressState({
          fileName: totalFiles > 1 ? `[${idx + 1}/${totalFiles}] ${file.name}` : file.name,
          fileSize: `${totalMB} MB`,
          progress: startPct,
          stage: totalFiles > 1 ? `Đang chuẩn bị tệp ${idx + 1}/${totalFiles}...` : `Chuẩn bị tải lên... 0/${totalMB} MB`,
        });

        uploadAbortedRef.current = false;
        const uploadParams = {
          apiBase: API_BASE,
          file,
          headers,
          scanLanguage: scanLanguage || 'auto',
          parentDocumentId: opts?.parentDocumentId,
          versionNote: opts?.versionNote,
          onRegisterAbort: (abortFn: () => void) => {
            activeXhrRef.current = { abort: abortFn };
          },
          refreshAuthHeaders: async () => {
            const refreshedToken = (await apiClient.refreshAccessToken()) || apiClient.getAccessToken();
            if (!refreshedToken) return null;
            headers.Authorization = `Bearer ${refreshedToken}`;
            return { ...headers };
          },
          onProgress: (progressInfo: any) => {
            const overallPercent = computeBatchUploadProgress(idx, totalFiles, progressInfo.percent, batchMaxPct);
            batchMaxPct = overallPercent;
            setUploadProgressState({
              fileName: totalFiles > 1 ? `[${idx + 1}/${totalFiles}] ${file.name}` : file.name,
              fileSize: `${totalMB} MB`,
              progress: overallPercent,
              stage: formatUploadProgressStage(progressInfo),
            });
          },
        };
        const fileStartBatchPct = batchMaxPct;
        const r2Attempt =
          file.size >= R2_UPLOAD_THRESHOLD_BYTES
            ? await tryUploadDocumentViaR2(uploadParams).catch((err: any) => {
                if (err?.message === 'UPLOAD_ABORTED_BY_USER') throw err;
                const msg = String(err?.message || '');
                if (!isMockAuthAllowedClient() && msg.toLowerCase().includes('mock token')) {
                  apiClient.notifyAuthRevoked(msg);
                }
                throw err;
              })
            : { fallback: true as const };
        if (r2Attempt.fallback) {
          batchMaxPct = fileStartBatchPct;
        }
        const resData = r2Attempt.fallback
          ? await uploadFileSmart(uploadParams).catch((err: any) => {
              const msg = String(err?.message || '');
              if (!isMockAuthAllowedClient() && msg.toLowerCase().includes('mock token')) {
                apiClient.notifyAuthRevoked(msg);
              }
              throw err;
            })
          : r2Attempt.data;

        activeXhrRef.current = null;
        let isDupUpload = false;
        try {
          const doc = resData?.document || resData;
          if (doc?.id && doc?.status === 'ready') {
            localStorage.setItem('quizgen_selected_book_id', doc.id);
            localStorage.setItem('quizgen_selected_book_name', doc.name || file.name);
          }
          if (resData?.isDuplicate && doc?.id) {
            isDupUpload = true;
            setDuplicateModalData({
              isOpen: true,
              type: resData.duplicateType || 'exact',
              message: resData.message || 'Tài liệu này đã tồn tại trong thư viện.',
              existingDocument: doc,
              newFileName: file.name,
            });
          }
        } catch {}
        if (!isDupUpload) {
          clearAiGenDocsCache(currentUser?.id);
          const donePct = computeBatchUploadProgress(idx, totalFiles, 100, batchMaxPct);
          batchMaxPct = donePct;
          setUploadProgressState({
            fileName: totalFiles > 1 ? `[${idx + 1}/${totalFiles}] ${file.name}` : file.name,
            fileSize: `${totalMB} MB`,
            progress: donePct,
            stage: idx === totalFiles - 1 ? 'Máy chủ đã tiếp nhận xong (100%)!' : `Hoàn tất tệp ${idx + 1}/${totalFiles} (${donePct}%)!`,
          });
          pendingPollCountRef.current = 0;
          successCount++;
        }
        await fetchDocuments(true);
      }

      if (successCount > 0) {
        onShowToast('success', 'Nạp Giáo Trình Thành Công', `Đã tải lên thành công ${successCount}/${totalFiles} giáo trình.`);
      }
    } catch (err: any) {
      if (err?.message === 'UPLOAD_ABORTED_BY_USER' || uploadAbortedRef.current) {
        const abortMsg =
          successCount > 0
            ? `Đã tải xong ${successCount}/${totalFiles} tệp trước khi hủy.`
            : 'Tiến trình truyền tệp đã được ngắt theo yêu cầu của bạn.';
        onShowToast('info', 'Đã hủy tải tệp lên', abortMsg);
      } else {
        const errMsg =
          successCount > 0
            ? `Đã tải xong ${successCount}/${totalFiles} tệp trước khi gặp lỗi: ${err?.message || 'Lỗi không xác định.'}`
            : err?.message || 'Lỗi không xác định.';
        onShowToast('error', 'Nạp Giáo Trình Thất Bại', errMsg);
      }
    } finally {
      activeXhrRef.current = null;
      isUploadingRef.current = false;
      setIsUploading(false);
      if (hideProgressTimerRef.current !== null) {
        window.clearTimeout(hideProgressTimerRef.current);
      }
      hideProgressTimerRef.current = window.setTimeout(() => {
        hideProgressTimerRef.current = null;
        setUploadProgressState(null);
      }, 1600);
      await fetchDocuments(true);
      await fetchUploadGuardStatus();
    }
  };

  const handleAbortUpload = useCallback(() => {
    if (activeXhrRef.current) {
      uploadAbortedRef.current = true;
      activeXhrRef.current.abort();
    }
  }, []);

  return {
    isUploading,
    uploadProgressState,
    scanLanguage,
    setScanLanguage,
    isEnterprise,
    isPro,
    planName,
    maxUploadMb,
    maxDocsLimit,
    activeDocsCount,
    handleUploadFiles,
    handleAbortUpload,
  };
}
