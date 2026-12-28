import React, { useState } from 'react';
import { apiClient, API_BASE } from '../../../services/apiClient';
import { PlanItem } from '../adminTypes';

export interface CreatePlanDraft {
  code: string;
  name: string;
  price_vnd: number;
  duration_days: number;
  max_documents: number;
  max_questions_month: number;
  max_exams_month: number;
  max_upload_mb: number | string;
  upload_burst_2m: number | string;
  upload_hourly: number | string;
  token_limit: number;
  featuresText: string;
  is_popular: boolean;
  is_active: boolean;
}

export const DEFAULT_NEW_PLAN_DRAFT: CreatePlanDraft = {
  code: '',
  name: '',
  price_vnd: 99000,
  duration_days: 30,
  max_documents: 30,
  max_questions_month: 500,
  max_exams_month: 50,
  max_upload_mb: 50,
  upload_burst_2m: 5,
  upload_hourly: 25,
  token_limit: 500000,
  featuresText: 'Sinh đề AI ưu tiên\nXuất DOCX & PDF OMR\nHỗ trợ kỹ thuật ưu tiên',
  is_popular: false,
  is_active: true,
};

interface UseAdminPaymentsPlansParams {
  loadAllRealData: () => void;
  onShowToast?: (type: 'success' | 'error' | 'warning' | 'info', title: string, message: string) => void;
}

export function useAdminPaymentsPlans({ loadAllRealData, onShowToast }: UseAdminPaymentsPlansParams) {
  const [isCreatePlanOpen, setIsCreatePlanOpen] = useState(false);
  const [isCreatingPlan, setIsCreatingPlan] = useState(false);
  const [newPlanDraft, setNewPlanDraft] = useState<CreatePlanDraft>({ ...DEFAULT_NEW_PLAN_DRAFT });
  const [deletingPlan, setDeletingPlan] = useState<PlanItem | null>(null);
  const [isDeletingPlan, setIsDeletingPlan] = useState(false);

  const handleCreatePlan = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newPlanDraft.code.trim() || !newPlanDraft.name.trim()) return;
    setIsCreatingPlan(true);
    try {
      const features = newPlanDraft.featuresText
        .split('\n')
        .map((s) => s.trim())
        .filter(Boolean);
      const res = await apiClient.fetch(`${API_BASE}/payment/plans`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          code: newPlanDraft.code.trim().toUpperCase(),
          name: newPlanDraft.name.trim(),
          price_vnd: Number(newPlanDraft.price_vnd) || 0,
          duration_days: Number(newPlanDraft.duration_days) || 0,
          max_documents: Number(newPlanDraft.max_documents) || 10,
          max_questions_month: Number(newPlanDraft.max_questions_month) || 500,
          max_exams_month: Number(newPlanDraft.max_exams_month) || 50,
          max_upload_mb: Math.min(100, Math.max(1, Number(newPlanDraft.max_upload_mb) || 50)),
          upload_burst_2m: Math.min(50, Math.max(1, Number(newPlanDraft.upload_burst_2m) || 5)),
          upload_hourly: Math.min(500, Math.max(1, Number(newPlanDraft.upload_hourly) || 25)),
          token_limit: Math.max(0, Number(newPlanDraft.token_limit) || 200000),
          allow_qti_export: true,
          allow_full_bloom: true,
          features,
          is_popular: newPlanDraft.is_popular,
          is_active: newPlanDraft.is_active,
        }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data?.detail || 'Không thể tạo gói cước mới.');
      onShowToast?.('success', 'Đã thêm gói cước mới', data?.message || `Đã tạo gói ${newPlanDraft.name}.`);
      setIsCreatePlanOpen(false);
      setNewPlanDraft({ ...DEFAULT_NEW_PLAN_DRAFT });
      loadAllRealData();
    } catch (err: any) {
      onShowToast?.('error', 'Lỗi tạo gói cước', err?.message || 'Không thể kết nối đến Payment Service.');
    } finally {
      setIsCreatingPlan(false);
    }
  };

  const handleConfirmDeletePlan = async () => {
    if (!deletingPlan) return;
    setIsDeletingPlan(true);
    try {
      const res = await apiClient.fetch(`${API_BASE}/payment/plans/${encodeURIComponent(deletingPlan.id)}`, {
        method: 'DELETE',
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data?.detail || 'Không thể xóa gói cước.');
      onShowToast?.('success', 'Đã xóa gói cước', data?.message || `Đã xóa gói ${deletingPlan.name}.`);
      setDeletingPlan(null);
      loadAllRealData();
    } catch (err: any) {
      onShowToast?.('error', 'Không thể xóa gói cước', err?.message || 'Vui lòng thử lại.');
    } finally {
      setIsDeletingPlan(false);
    }
  };

  return {
    isCreatePlanOpen,
    setIsCreatePlanOpen,
    isCreatingPlan,
    newPlanDraft,
    setNewPlanDraft,
    deletingPlan,
    setDeletingPlan,
    isDeletingPlan,
    handleCreatePlan,
    handleConfirmDeletePlan,
  };
}
