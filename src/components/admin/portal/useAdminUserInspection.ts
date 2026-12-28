import React, { useState } from 'react';
import { UserProfile } from '../../../types';
import { apiClient, API_BASE } from '../../../services/apiClient';
import { useQuantaAction } from '../../../hooks/useQuantaAction';
import type { UserDetailsTabId } from './useAdminUserActions';

export function useAdminUserInspection(onShowToast: (type: 'success' | 'info' | 'warning' | 'error', title: string, message: string) => void) {
  const [selectedUserDetails, setSelectedUserDetails] = useState<any | null>(null);
  const [isLoadingUserDetails, setIsLoadingUserDetails] = useState(false);
  const [userDetailsTab, setUserDetailsTab] = useState<UserDetailsTabId>('overview');

  const handleViewUserDetails = async (
    target: UserProfile | string,
    initialTab: UserDetailsTabId = 'overview'
  ) => {
    const uid = typeof target === 'string' ? target : target.id;
    setIsLoadingUserDetails(true);
    try {
      const res = await apiClient.fetch(`${API_BASE}/admin/users/${encodeURIComponent(uid)}/details`);
      if (res.ok) {
        const data = await res.json();
        setSelectedUserDetails(data);
        setUserDetailsTab(initialTab);
      } else {
        const err = await res.json().catch(() => ({}));
        onShowToast('error', 'Lỗi tải dữ liệu', err.detail || 'Không thể xem thông tin chi tiết.');
      }
    } catch (err: any) {
      onShowToast('error', 'Lỗi kết nối', err.message || 'Không thể kết nối đến Admin Service.');
    } finally {
      setIsLoadingUserDetails(false);
    }
  };

  useQuantaAction('ADMIN_INSPECT_USER', async (payload: any) => {
    const target = String(payload?.userIdOrEmail || '').trim();
    if (!target) return;
    await handleViewUserDetails(target, payload?.initialTab || 'overview');
  });

  const handleRevokeSingleSession = async (userId: string, tokenId: string) => {
    try {
      const res = await apiClient.fetch(`${API_BASE}/admin/users/${encodeURIComponent(userId)}/revoke-session/${encodeURIComponent(tokenId)}`, {
        method: 'POST',
      });
      if (res.ok) {
        onShowToast('success', 'Đã thu hồi phiên', 'Thiết bị đã bị đăng xuất khỏi hệ thống.');
        await handleViewUserDetails(userId);
      } else {
        onShowToast('error', 'Lỗi thu hồi', 'Không thể đăng xuất thiết bị này.');
      }
    } catch (e: any) {
      onShowToast('error', 'Lỗi kết nối', e?.message || 'Không thể thu hồi phiên.');
    }
  };

  return {
    selectedUserDetails,
    setSelectedUserDetails,
    isLoadingUserDetails,
    userDetailsTab,
    setUserDetailsTab,
    handleViewUserDetails,
    handleRevokeSingleSession,
  };
}
