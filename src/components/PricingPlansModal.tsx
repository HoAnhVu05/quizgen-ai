import React, { useState, useEffect } from 'react';
import {
  X,
  Check,
  Crown,
  Zap,
  ShieldCheck,
  ArrowRight,
  FileText,
  AlertCircle,
  Flame,
  CheckCircle2,
  Cpu,
  Download,
  BookOpen,
  Headphones,
  Building2,
  Ticket
} from 'lucide-react';
import { SubscriptionPlan, UserSubscriptionInfo, OrderData, UserProfile } from '../types';
import { apiClient, API_BASE } from '../services/apiClient';
import { runCommand } from '../services/quantaCommandRegistry';
import { normalizeAllowlistedAscii } from '../utils/safeStorageValue';
import { ModuleMaintenanceNotice } from './common/ModuleMaintenanceNotice';

interface PricingPlansModalProps {
  isOpen: boolean;
  onClose: () => void;
  currentUser: UserProfile | null;
  subscriptionInfo: UserSubscriptionInfo | null;
  isMaintenanceMode?: boolean;
  onSelectOrder: (order: OrderData) => void;
  onShowToast: (type: 'success' | 'info' | 'warning' | 'error', title: string, message: string) => void;
  initialPlanCode?: string;
  initialVoucherCode?: string;
}

export const PricingPlansModal: React.FC<PricingPlansModalProps> = ({
  isOpen,
  onClose,
  currentUser,
  subscriptionInfo,
  isMaintenanceMode = false,
  onSelectOrder,
  onShowToast,
  initialPlanCode,
  initialVoucherCode,
}) => {
  const [plans, setPlans] = useState<Array<SubscriptionPlan & { max_upload_mb?: number; upload_burst_2m?: number; upload_hourly?: number }>>([]);
  const [isCreatingOrder, setIsCreatingOrder] = useState<boolean>(false);
  const [selectedPlanCode, setSelectedPlanCode] = useState<string>('PRO_YEAR');
  const [liveTokenQuota, setLiveTokenQuota] = useState<UserSubscriptionInfo['token_quota'] | null>(null);
  const [voucherInput, setVoucherInput] = useState<string>('');
  const [appliedVoucher, setAppliedVoucher] = useState<{
    code: string;
    discount_percent: number;
    description?: string;
    remaining_uses?: number;
  } | null>(null);
  const [voucherError, setVoucherError] = useState<string | null>(null);
  const [isValidatingVoucher, setIsValidatingVoucher] = useState<boolean>(false);

  useEffect(() => {
    if (isOpen) {
      setVoucherError(null);
      if (initialPlanCode && initialPlanCode.trim()) setSelectedPlanCode(initialPlanCode.trim().toUpperCase());
      if (initialVoucherCode && initialVoucherCode.trim()) setVoucherInput(initialVoucherCode.trim().toUpperCase());
      void loadPlans();
    }
  }, [isOpen, initialPlanCode, initialVoucherCode]);

  useEffect(() => {
    const handleQuantaPricingEvent = (e: Event) => {
      const detail = (e as CustomEvent)?.detail;
      if (!detail || typeof detail !== 'object') return;
      if (typeof detail.planCode === 'string' && detail.planCode.trim()) {
        setSelectedPlanCode(detail.planCode.trim().toUpperCase());
      }
      const vCode =
        typeof detail.voucherCode === 'string' && detail.voucherCode.trim()
          ? detail.voucherCode.trim()
          : typeof detail.voucher?.code === 'string' && detail.voucher.code.trim()
          ? detail.voucher.code.trim()
          : '';
      if (vCode) {
        setVoucherInput(vCode.toUpperCase());
        setVoucherError(null);
      }
    };
    window.addEventListener('quanta:open-pricing', handleQuantaPricingEvent);
    window.addEventListener('quanta:payment-sync', handleQuantaPricingEvent);
    return () => {
      window.removeEventListener('quanta:open-pricing', handleQuantaPricingEvent);
      window.removeEventListener('quanta:payment-sync', handleQuantaPricingEvent);
    };
  }, []);

  const loadPlans = async () => {
    try {
      const safeUid = normalizeAllowlistedAscii(String(currentUser?.id || '').trim(), 128);
      const safeEmail = normalizeAllowlistedAscii(String(currentUser?.email || '').trim(), 256);
      const quotaUrl = new URL(`${API_BASE}/ai/token-quota`, window.location.origin);
      if (safeUid) quotaUrl.searchParams.set('user_id', safeUid);
      if (safeEmail) quotaUrl.searchParams.set('email', safeEmail);
      const [plansRes, quotaRes] = await Promise.allSettled([
        apiClient.fetch(`${API_BASE}/payment/plans`),
        apiClient.fetch(quotaUrl.toString()),
      ]);
      if (plansRes.status === 'fulfilled' && plansRes.value.ok) {
        const data = await plansRes.value.json();
        const rawPlans: SubscriptionPlan[] = data.plans || [];
        // Hiển thị đầy đủ danh mục gói cước: Free, Pro Tháng, Pro Năm, Enterprise
        setPlans(rawPlans);
      }
      if (quotaRes.status === 'fulfilled' && quotaRes.value.ok) {
        const qData = await quotaRes.value.json();
        setLiveTokenQuota({
          effectiveUsed: Number(qData.effectiveUsed || 0),
          effectiveLimit: Number(qData.effectiveLimit || 0),
          remainingTokens: Number(qData.remainingTokens || 0),
          usagePercent: Number(qData.usagePercent || 0),
          isOverQuota: Boolean(qData.isOverQuota),
        });
      }
    } catch (err) {
      console.error('Lỗi tải danh mục gói cước:', err);
    }
  };

  const getPlanTierRank = (planCode: string, targetPlan?: SubscriptionPlan): number => {
    const code = String(planCode || 'FREE').trim().toUpperCase();
    if (code === 'FREE') return 0;
    const matched = targetPlan || plans.find((item) => String(item.code || '').trim().toUpperCase() === code);
    if (matched) {
      const price = Number(matched.price_vnd || 0);
      const duration = Number(matched.duration_days || 0);
      const tokens = Number(matched.token_limit || 0);
      if (price <= 0 && duration <= 0 && tokens <= 200000) return 0;
      return Math.max(1, price * 1000 + duration * 10 + Math.min(9, Math.floor(tokens / 1_000_000)));
    }
    if (code === 'PRO_MONTH' || code === 'PRO') return 2000 * 1000 + 30 * 10;
    if (code === 'PRO_YEAR') return 5000 * 1000 + 365 * 10;
    if (code === 'ENTERPRISE') return 4990000 * 1000 + 365 * 10;
    return 1000;
  };

  const isSubExpired = String(subscriptionInfo?.status || '').trim().toLowerCase() === 'expired';
  const currentPlanCode = isSubExpired
    ? 'FREE'
    : String(subscriptionInfo?.effective_plan_code || subscriptionInfo?.plan_code || 'FREE').trim().toUpperCase();
  const currentLevel = getPlanTierRank(currentPlanCode);
  const isUserPro = !isSubExpired && (Boolean(subscriptionInfo && !subscriptionInfo.is_free) || (currentPlanCode !== 'FREE' && currentPlanCode !== ''));

  const handleApplyVoucher = async () => {
    const cleanCode = voucherInput.trim().toUpperCase();
    setVoucherError(null);
    if (!cleanCode) {
      setVoucherError('Vui lòng nhập mã giảm giá trước khi áp dụng.');
      return;
    }
    setIsValidatingVoucher(true);
    try {
      const targetPlan = plans.find((pl) => pl.code === selectedPlanCode) || plans.find((pl) => pl.price_vnd > 0);
      const cmdRes = await runCommand('payment.manage', {
        action: 'validate_voucher',
        voucherCode: cleanCode,
        planId: targetPlan?.id,
        planCode: targetPlan?.code,
        skipVisual: true,
        skipNavigate: true,
        silentSync: true,
      });
      if (!cmdRes.ok) {
        setAppliedVoucher(null);
        setVoucherError(cmdRes.data?.detail || cmdRes.error || 'Mã giảm giá không hợp lệ hoặc đã hết hạn.');
        return;
      }
      const data = cmdRes.data?.voucher || {};
      setVoucherInput(data.code || cleanCode);
      setAppliedVoucher({
        code: data.code || cleanCode,
        discount_percent: Number(data.discount_percent || 0),
        description: data.description || '',
        remaining_uses: Number(data.remaining_uses ?? 0),
      });
      onShowToast(
        'success',
        'Áp dụng mã giảm giá thành công',
        `Mã ${data.code || cleanCode} giảm ${data.discount_percent || 0}% đã được áp dụng cho các gói nâng cấp.`
      );
    } catch (err: any) {
      setAppliedVoucher(null);
      setVoucherError(err?.message || 'Không thể kiểm tra mã giảm giá.');
    } finally {
      setIsValidatingVoucher(false);
    }
  };

  const handleClearVoucher = () => {
    setVoucherInput('');
    setAppliedVoucher(null);
    setVoucherError(null);
  };

  const handleBuyPlan = async (plan: SubscriptionPlan) => {
    if (!currentUser) {
      onShowToast('error', 'Chưa đăng nhập', 'Vui lòng đăng nhập để nâng cấp gói cước.');
      return;
    }

    if (plan.code === 'FREE') {
      onShowToast('info', 'Gói Miễn Phí', 'Tài khoản của bạn đã có sẵn hạn mức gói Miễn Phí.');
      return;
    }

    const targetLevel = getPlanTierRank(plan.code, plan);
    if (targetLevel <= currentLevel) {
      onShowToast('warning', 'Không thể mua gói thấp hơn', 'Quý Thầy/Cô đang sở hữu gói dịch vụ tương đương hoặc cao cấp hơn.');
      return;
    }

    setSelectedPlanCode(plan.code);
    setIsCreatingOrder(true);
    setVoucherError(null);
    try {
      const pendingVoucherCode = (appliedVoucher?.code || voucherInput.trim().toUpperCase()) || undefined;
      const cmdRes = await runCommand('payment.manage', {
        action: 'create_order',
        confirmed: true,
        planId: plan.id,
        planCode: plan.code,
        userId: currentUser.id,
        userEmail: currentUser.email,
        userName: currentUser.fullName,
        paymentMethod: 'VIETQR',
        voucherCode: pendingVoucherCode,
        skipVisual: true,
        skipNavigate: true,
        silentSync: true,
      });

      if (!cmdRes.ok) {
        const detailMsg = cmdRes.data?.detail || cmdRes.error || 'Không thể tạo đơn hàng thanh toán.';
        if (pendingVoucherCode) {
          setVoucherError(cmdRes.data?.detail || 'Mã giảm giá không hợp lệ.');
        }
        throw new Error(detailMsg);
      }

      const orderData: OrderData = cmdRes.data?.order;
      if (orderData.status === 'COMPLETED' || orderData.instant_activated) {
        onShowToast(
          'success',
          'Kích hoạt gói thành công!',
          `Đã nâng cấp ${orderData.plan_name} với mã ${orderData.voucher_code || pendingVoucherCode}.`
        );
      }
      setAppliedVoucher(null);
      setVoucherInput('');
      onClose();
      onSelectOrder(orderData);
    } catch (err: any) {
      onShowToast('error', 'Lỗi tạo đơn', err.message || 'Có lỗi xảy ra khi tạo mã QR thanh toán.');
    } finally {
      setIsCreatingOrder(false);
    }
  };

  if (!isOpen) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-3 sm:p-4 bg-slate-950/75 backdrop-blur-md animate-in fade-in duration-200">
      <div
        data-testid="pricing-modal"
        role="dialog"
        className="bg-white rounded-3xl max-w-7xl w-full max-h-[94vh] overflow-hidden shadow-2xl border border-slate-200/80 flex flex-col animate-in zoom-in-95 duration-200"
      >
        
        {/* ===== 1. Premium Animated Aurora Wave Header ===== */}
        <div className="wave-gradient-flow relative px-6 pt-7 pb-10 text-white shrink-0 overflow-visible shadow-md">
          {/* Subtle Ambient Glowing Orbs with organic drift */}
          <div className="fluid-blob-animate absolute top-0 right-1/4 w-96 h-96 bg-white/15 blur-3xl pointer-events-none" />
          <div className="fluid-blob-animate absolute -bottom-10 left-10 w-72 h-72 bg-amber-300/20 blur-2xl pointer-events-none" style={{ animationDelay: '-3s' }} />

          <div className="relative z-20 flex items-center justify-between gap-4">
            <div className="space-y-1.5">
              <div className="flex items-center gap-2">
                <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-[11px] font-black uppercase tracking-wider bg-white/20 text-amber-200 border border-white/30 shadow-sm backdrop-blur-sm">
                  <Crown className="w-3.5 h-3.5 text-amber-300" />
                  Nâng Cấp Bản Quyền Giảng Viên
                </span>
                {currentPlanCode === 'PRO_MONTH' ? (
                  <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[11px] font-bold bg-amber-400/25 text-amber-200 border border-amber-300/40">
                    <Crown className="w-3 h-3 text-amber-300" /> Đang dùng gói Tháng • Nâng cấp 1 Năm chỉ 5.000đ
                  </span>
                ) : currentPlanCode === 'PRO_YEAR' ? (
                  <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[11px] font-bold bg-emerald-400/25 text-emerald-200 border border-emerald-300/40">
                    <CheckCircle2 className="w-3 h-3 text-emerald-300" /> Đã Kích Hoạt PRO 1 Năm VIP
                  </span>
                ) : null}
              </div>
              <h2 className="text-xl sm:text-2xl font-black tracking-tight text-white flex items-center gap-2">
                Mở Khóa Toàn Bộ Sức Mạnh QuizGen AI
              </h2>
              <p className="text-xs sm:text-sm text-white/90 max-w-2xl leading-relaxed">
                Lưu trữ giáo trình không giới hạn, sinh câu hỏi chuẩn kiểm định 6 bậc Bloom và xuất trực tiếp Canvas LMS / Word chuẩn đề thi.
              </p>
            </div>

            <button
              type="button"
              data-testid="pricing-close-btn"
              onClick={onClose}
              className="p-2.5 rounded-2xl text-white/80 hover:text-white bg-white/10 hover:bg-white/20 border border-white/20 transition-all shrink-0 cursor-pointer shadow-sm"
              title="Đóng (Esc)"
            >
              <X className="w-5 h-5" />
            </button>
          </div>

          {/* Undulating Organic Wave Crest overflowing down into content */}
          <div className="absolute -bottom-1 left-0 w-full overflow-hidden leading-none pointer-events-none z-10">
            <svg
              className="relative block w-[200%] h-8 sm:h-10"
              viewBox="0 0 1200 120"
              preserveAspectRatio="none"
            >
              {/* Back wave layer with cyan glow */}
              <path
                d="M0,0 C150,90 350,-40 500,45 C650,110 900,-30 1200,60 L1200,120 L0,120 Z"
                fill="rgba(6, 182, 212, 0.4)"
                className="wave-animate-back"
              />
              {/* Mid wave layer with royal sapphire glow */}
              <path
                d="M0,20 C200,100 450,-20 700,60 C950,120 1100,0 1200,40 L1200,120 L0,120 Z"
                fill="rgba(37, 99, 235, 0.35)"
                className="wave-animate-front"
              />
              {/* Front wave blending into content background */}
              <path
                d="M0,45 C150,110 350,15 600,80 C850,135 1050,35 1200,75 L1200,120 L0,120 Z"
                fill="#f8fafc"
              />
            </svg>
          </div>
        </div>

        {/* ===== 2. Content Body ===== */}
        <div className="p-5 sm:p-7 overflow-y-auto space-y-6 flex-1 bg-[#f8fafc]">
          {isMaintenanceMode ? (
            <div className="bg-white rounded-3xl border border-slate-200/80 shadow-sm py-4">
              <ModuleMaintenanceNotice
                moduleName="Thanh toán VietQR"
                actionSlot={
                  <button
                    type="button"
                    data-testid="maintenance-payments-close-btn"
                    onClick={onClose}
                    className="px-5 py-2.5 rounded-xl bg-[#008689] hover:bg-[#007073] text-white text-xs font-bold shadow-sm transition-colors cursor-pointer"
                  >
                    Đóng cửa sổ
                  </button>
                }
              />
            </div>
          ) : (
            <>
          {/* Current Quota Mini Status */}
          {subscriptionInfo && (
            <div className="bg-white p-3.5 sm:p-4 rounded-2xl border border-slate-200/90 shadow-sm flex flex-wrap items-center justify-between gap-3">
              <div className="flex items-center gap-3">
                <div className={`w-9 h-9 rounded-xl flex items-center justify-center font-bold text-xs ${
                  isUserPro ? 'bg-amber-50 text-amber-600 border border-amber-200' : 'bg-teal-50 text-[#008689] border border-teal-200'
                }`}>
                  {isUserPro ? <Crown className="w-5 h-5" /> : <Zap className="w-5 h-5" />}
                </div>
                <div>
                  <div className="text-xs font-bold text-slate-800 flex items-center gap-2">
                    <span>Gói hiện tại:</span>
                    <span className="font-extrabold text-[#008689]">{subscriptionInfo.plan_name}</span>
                    {subscriptionInfo.expires_at && (
                      <span className="text-[11px] font-normal text-slate-500">
                        (Hạn dùng: {subscriptionInfo.expires_at.slice(0, 10)})
                      </span>
                    )}
                  </div>
                  <div className="text-[11px] text-slate-500 mt-0.5">
                    Hạn mức đã dùng:{' '}
                    <strong className="text-slate-700">
                      {subscriptionInfo.quotas.documents_used} / {subscriptionInfo.quotas.max_documents >= 99999 ? 'Không giới hạn' : `${subscriptionInfo.quotas.max_documents} tài liệu`}
                    </strong>
                    {' • '}
                    <strong className="text-slate-700">
                      {subscriptionInfo.quotas.questions_used_month} / {subscriptionInfo.quotas.max_questions_month >= 99999 ? 'Không giới hạn' : `${subscriptionInfo.quotas.max_questions_month} câu/tháng`}
                    </strong>
                  </div>
                </div>
              </div>

              <div className="text-[11px] font-bold px-3 py-1 rounded-full bg-slate-100 text-slate-600 border border-slate-200">
                Mã tài khoản: {currentUser?.id || currentUser?.email || 'GV-UTH'}
              </div>
            </div>
          )}

          {/* Promo / Voucher Code Input Bar */}
          <div className="bg-white p-3.5 sm:p-4 rounded-2xl border border-slate-200/90 shadow-sm space-y-2.5">
            <div className="flex flex-col md:flex-row md:items-center justify-between gap-3">
              <div className="flex items-center gap-2.5">
                <div className="w-8 h-8 rounded-xl bg-teal-50 border border-teal-200 text-[#008689] flex items-center justify-center shrink-0">
                  <Ticket className="w-4 h-4" />
                </div>
                <div>
                  <div className="text-xs font-extrabold text-slate-900">
                    Mã giảm giá / Voucher từ Quản trị viên
                  </div>
                  <div className="text-[11px] text-slate-500">
                    Nhập mã ưu đãi (ví dụ: UTH2026) để tự động trừ phần trăm trên mã QR thanh toán.
                  </div>
                </div>
              </div>

              <div className="flex flex-wrap sm:flex-nowrap items-center gap-2 w-full md:w-auto">
                <input
                  type="text"
                  data-testid="pricing-voucher-code-input"
                  value={voucherInput}
                  onChange={(e) => {
                    setVoucherInput(e.target.value.toUpperCase());
                    setVoucherError(null);
                  }}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter') {
                      e.preventDefault();
                      void handleApplyVoucher();
                    }
                  }}
                  placeholder="NHẬP MÃ GIẢM GIÁ..."
                  className="flex-1 md:w-52 px-3 py-2 rounded-xl border border-slate-300 bg-slate-50 focus:bg-white focus:border-[#008689] text-xs font-mono font-bold uppercase text-slate-900 placeholder:normal-case placeholder:font-normal placeholder:text-slate-400 outline-none"
                />
                <button
                  type="button"
                  data-testid="pricing-voucher-apply-btn"
                  onClick={() => void handleApplyVoucher()}
                  disabled={isValidatingVoucher || isCreatingOrder}
                  className="px-4 py-2 rounded-xl bg-[#008689] hover:bg-[#006e71] text-white text-xs font-bold shadow-sm transition-colors disabled:opacity-50 whitespace-nowrap cursor-pointer"
                >
                  {isValidatingVoucher ? 'Đang kiểm tra...' : 'Áp dụng'}
                </button>
                {(appliedVoucher || voucherInput.trim().length > 0) && (
                  <button
                    type="button"
                    data-testid="pricing-voucher-clear-btn"
                    onClick={handleClearVoucher}
                    className="px-3 py-2 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-600 text-xs font-bold transition-colors whitespace-nowrap cursor-pointer"
                  >
                    Bỏ mã
                  </button>
                )}
              </div>
            </div>

            {appliedVoucher && (
              <div className="flex flex-wrap items-center gap-2 px-3 py-2 rounded-xl bg-emerald-50 border border-emerald-200 text-xs text-emerald-800">
                <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" />
                <span>
                  Đang áp dụng mã <strong className="font-mono">{appliedVoucher.code}</strong>: giảm{' '}
                  <strong>{appliedVoucher.discount_percent}%</strong> cho các gói trả phí
                  {appliedVoucher.description ? ` (${appliedVoucher.description})` : ''}.
                </span>
              </div>
            )}

            {voucherError && (
              <div className="flex items-center gap-2 px-3 py-2 rounded-xl bg-rose-50 border border-rose-200 text-xs text-[#da1c2d]">
                <AlertCircle className="w-4 h-4 shrink-0" />
                <span>{voucherError}</span>
              </div>
            )}
          </div>

          {/* Pricing Tier Cards Grid */}
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 sm:gap-5">
            {plans.map((p) => {
              const planCodeUpper = String(p.code || '').trim().toUpperCase();
              const planLevel = getPlanTierRank(p.code, p);
              const isCurrent = currentPlanCode === planCodeUpper;
              const isLowerTier = planLevel < currentLevel;
              const isHeroPlan = planCodeUpper === 'PRO_YEAR';
              const isProMonth = planCodeUpper === 'PRO_MONTH';
              const isEnterprise = planCodeUpper === 'ENTERPRISE';
              const isFree = planCodeUpper === 'FREE';
              const isCustomHighPlan = !isHeroPlan && !isProMonth && !isEnterprise && !isFree;
              const isDisabled = isCurrent || isLowerTier || isFree || isCreatingOrder;
              const discountPct = appliedVoucher && p.price_vnd > 0 ? appliedVoucher.discount_percent : 0;
              const finalPrice =
                discountPct > 0
                  ? Math.max(0, Math.floor((p.price_vnd * (100 - discountPct)) / 100))
                  : p.price_vnd;
              const effectiveMaxUploadMb =
                typeof p.max_upload_mb === 'number' && p.max_upload_mb > 0
                  ? p.max_upload_mb
                  : isFree
                  ? 15
                  : isEnterprise
                  ? 80
                  : 50;
              const maxDocsLabel =
                Number(p.max_documents || 0) >= 99999
                  ? 'Không giới hạn tệp'
                  : `Tối đa ${Number(p.max_documents || 3)} tài liệu`;

              return (
                <div
                  key={p.id}
                  className={`relative rounded-3xl p-5 sm:p-6 transition-all duration-300 flex flex-col justify-between ${
                    isHeroPlan
                      ? 'bg-gradient-to-b from-amber-500/[0.04] via-white to-teal-500/[0.04] border-2 border-amber-400 shadow-xl shadow-amber-500/10 ring-4 ring-amber-400/15 scale-[1.01]'
                      : isEnterprise
                      ? 'bg-gradient-to-b from-purple-500/[0.04] via-white to-indigo-500/[0.04] border-2 border-purple-400/80 shadow-lg shadow-purple-500/10 hover:border-purple-500'
                      : isProMonth
                      ? 'bg-white border-2 border-teal-500/60 shadow-md hover:shadow-lg hover:border-[#008689]'
                      : 'bg-white border border-slate-200 shadow-sm hover:border-slate-300'
                  }`}
                >
                  {/* Top Floating Badge */}
                  {isHeroPlan && (
                    <div className="absolute -top-3.5 left-1/2 -translate-x-1/2 px-3.5 py-1 bg-gradient-to-r from-amber-500 to-amber-600 text-white text-[10px] sm:text-[11px] font-black uppercase tracking-wider rounded-full shadow-md flex items-center gap-1.5 shrink-0 whitespace-nowrap">
                      <Flame className="w-3.5 h-3.5 text-yellow-200 fill-yellow-200" />
                      <span>Tiết kiệm 80% • Khuyên Dùng</span>
                    </div>
                  )}

                  {isEnterprise && (
                    <div className="absolute -top-3 left-1/2 -translate-x-1/2 px-3 py-0.5 bg-gradient-to-r from-purple-600 to-indigo-600 text-white text-[10px] font-bold uppercase tracking-wider rounded-full shadow-sm whitespace-nowrap">
                      Khoa &amp; Bộ Môn
                    </div>
                  )}

                  {isProMonth && (
                    <div className="absolute -top-3 left-1/2 -translate-x-1/2 px-3 py-0.5 bg-[#008689] text-white text-[10px] font-bold uppercase tracking-wider rounded-full shadow-sm whitespace-nowrap">
                      Linh Hoạt Từng Tháng
                    </div>
                  )}

                  <div className="space-y-4">
                    {/* Header of Card */}
                    <div className="pt-1">
                      <div className="flex items-center justify-between mb-1.5">
                        <span className={`text-[11px] font-black uppercase tracking-wider ${
                          isHeroPlan ? 'text-amber-700' : isEnterprise ? 'text-purple-700' : isProMonth ? 'text-[#008689]' : 'text-slate-500'
                        }`}>
                          {isFree ? 'Trải Nghiệm' : isProMonth ? 'Gói Tháng' : isHeroPlan ? 'Gói 1 Năm VIP' : isEnterprise ? 'Khoa & Bộ Môn' : planCodeUpper}
                        </span>
                        {isCurrent && (
                          <span className="text-[10px] font-extrabold px-2.5 py-0.5 rounded-full bg-emerald-100 text-emerald-800 border border-emerald-300">
                            Đang Dùng
                          </span>
                        )}
                        {!isCurrent && isLowerTier && (
                          <span className="text-[10px] font-extrabold px-2 py-0.5 rounded-full bg-slate-100 text-slate-500 border border-slate-200">
                            Đã Mua Gói Cao Hơn
                          </span>
                        )}
                      </div>

                      <h3 className="font-extrabold text-slate-900 text-base sm:text-lg">{p.name}</h3>
                      <p className="text-xs text-slate-500 mt-0.5 min-h-[36px]">
                        {isFree
                          ? 'Dành cho giảng viên muốn thử nghiệm tính năng cơ bản.'
                          : isProMonth
                          ? 'Mở khóa toàn bộ tính năng theo từng tháng.'
                          : isHeroPlan
                          ? 'Tối ưu nhất cho cả năm học, sinh đề không giới hạn.'
                          : isEnterprise
                          ? 'Chia sẻ ngân hàng đề thi dùng chung cho toàn Khoa & Bộ môn.'
                          : p.features?.[0] || 'Gói nâng cấp mở rộng hạn mức lưu trữ và sinh đề AI.'}
                      </p>

                      {/* Pricing Tag */}
                      <div className="mt-3 pt-3 border-t border-slate-100 space-y-1">
                        {discountPct > 0 && (
                          <div className="flex items-center gap-1.5">
                            <span className="text-xs text-slate-400 line-through">
                              {p.price_vnd.toLocaleString('vi-VN')}đ
                            </span>
                            <span className="px-1.5 py-0.5 rounded bg-emerald-50 text-emerald-700 border border-emerald-200 text-[10px] font-extrabold">
                              -{discountPct}%
                            </span>
                          </div>
                        )}
                        <div className="flex items-baseline gap-1.5 flex-wrap">
                          <span className={`text-2xl sm:text-3xl font-black tracking-tight ${
                            isHeroPlan ? 'text-amber-600' : isEnterprise ? 'text-purple-600' : isProMonth ? 'text-[#008689]' : 'text-slate-900'
                          }`}>
                            {finalPrice === 0 ? '0đ' : `${finalPrice.toLocaleString('vi-VN')}đ`}
                          </span>
                          {p.duration_days > 0 ? (
                            <span className="text-[11px] text-slate-500 font-semibold">
                              / {p.duration_days === 365 ? (isEnterprise ? 'năm trọn gói' : isHeroPlan ? 'năm (~416đ/tháng)' : 'năm') : p.duration_days === 30 ? 'tháng' : `${p.duration_days} ngày`}
                            </span>
                          ) : (
                            <span className="text-[11px] text-slate-400 font-medium">/ vĩnh viễn</span>
                          )}
                        </div>
                      </div>
                    </div>

                    {/* Features List */}
                    <div className="border-t border-slate-100 pt-3 space-y-2">
                      <div className="text-[10px] font-bold text-slate-700 uppercase tracking-wider">
                        Đặc quyền gói cước:
                      </div>

                      <div className="flex items-start gap-2 text-xs text-slate-800 leading-snug">
                        <div className={`mt-0.5 w-3.5 h-3.5 rounded-full flex items-center justify-center shrink-0 ${
                          isHeroPlan
                            ? 'bg-amber-100 text-amber-700'
                            : isEnterprise
                            ? 'bg-purple-100 text-purple-700'
                            : isProMonth
                            ? 'bg-teal-100 text-[#008689]'
                            : 'bg-slate-100 text-slate-600'
                        }`}>
                          <Cpu className="w-2.5 h-2.5" />
                        </div>
                        <span className="font-bold text-[#008689]">
                          {Number(p.token_limit ?? 200000) >= 999_999_999
                            ? 'Token AI: Vô hạn (Không giới hạn)'
                            : `${Number(p.token_limit ?? 200000).toLocaleString('vi-VN')} Token AI / chu kỳ`}
                        </span>
                      </div>

                      <div className="flex items-start gap-2 text-xs text-slate-800 leading-snug">
                        <div className={`mt-0.5 w-3.5 h-3.5 rounded-full flex items-center justify-center shrink-0 ${
                          isHeroPlan
                            ? 'bg-amber-100 text-amber-700'
                            : isEnterprise
                            ? 'bg-purple-100 text-purple-700'
                            : isProMonth
                            ? 'bg-teal-100 text-[#008689]'
                            : 'bg-slate-100 text-slate-600'
                        }`}>
                          <FileText className="w-2.5 h-2.5" />
                        </div>
                        <span className="font-semibold text-slate-800">
                          Upload tối đa <strong className="text-[#008689]">{effectiveMaxUploadMb} MB</strong>/tệp • {maxDocsLabel}
                        </span>
                      </div>

                      {p.features.map((featureText, idx) => (
                        <div key={idx} className="flex items-start gap-2 text-xs text-slate-700 leading-snug">
                          <div className={`mt-0.5 w-3.5 h-3.5 rounded-full flex items-center justify-center shrink-0 ${
                            isHeroPlan
                              ? 'bg-amber-100 text-amber-700'
                              : isEnterprise
                              ? 'bg-purple-100 text-purple-700'
                              : isProMonth
                              ? 'bg-teal-100 text-[#008689]'
                              : 'bg-slate-100 text-slate-600'
                          }`}>
                            <Check className="w-2.5 h-2.5 stroke-[3]" />
                          </div>
                          <span className={idx < 2 ? 'font-semibold text-slate-900' : ''}>
                            {featureText}
                          </span>
                        </div>
                      ))}
                    </div>
                  </div>

                  {/* CTA Button */}
                  <div className="pt-4 mt-5 border-t border-slate-100">
                    <button
                      type="button"
                      data-testid={`pricing-select-${p.code.toLowerCase()}-btn`}
                      data-plan-code={p.code}
                      onClick={() => void handleBuyPlan(p)}
                      disabled={isDisabled}
                      className={`w-full py-2.5 px-3 rounded-xl text-xs font-bold transition-all duration-200 flex items-center justify-center gap-1.5 ${
                        isCurrent
                          ? 'bg-slate-100 text-slate-400 border border-slate-200 cursor-not-allowed'
                          : isLowerTier || isFree
                          ? 'bg-slate-100 text-slate-400 border border-slate-200 cursor-not-allowed'
                          : isHeroPlan
                          ? 'bg-gradient-to-r from-amber-500 via-amber-600 to-amber-700 hover:from-amber-600 hover:to-amber-800 text-white shadow-md shadow-amber-500/25 hover:scale-[1.01] cursor-pointer'
                          : isEnterprise
                          ? 'bg-gradient-to-r from-purple-600 to-indigo-600 hover:from-purple-700 hover:to-indigo-700 text-white shadow-sm hover:scale-[1.01] cursor-pointer'
                          : isProMonth
                          ? 'bg-[#008689] hover:bg-[#006e71] text-white shadow-sm hover:scale-[1.01] cursor-pointer'
                          : 'bg-slate-800 hover:bg-slate-900 text-white cursor-pointer'
                      }`}
                    >
                      {isCurrent ? (
                        <span>✓ Đang Dùng Gói Này</span>
                      ) : isLowerTier ? (
                        <span>Đã Có Gói Cao Hơn</span>
                      ) : isFree ? (
                        <span>Gói Mặc Định</span>
                      ) : isHeroPlan ? (
                        <>
                          <Crown className="w-3.5 h-3.5 text-amber-200" />
                          <span>Nâng Cấp Năm ({finalPrice.toLocaleString('vi-VN')}đ)</span>
                          <ArrowRight className="w-3 h-3" />
                        </>
                      ) : isEnterprise ? (
                        <>
                          <Building2 className="w-3.5 h-3.5 text-purple-200" />
                          <span>
                            {discountPct > 0
                              ? `Đăng Ký Bộ Môn (${finalPrice.toLocaleString('vi-VN')}đ)`
                              : 'Đăng Ký Gói Bộ Môn'}
                          </span>
                          <ArrowRight className="w-3 h-3" />
                        </>
                      ) : (
                        <>
                          <span>{isCustomHighPlan ? `Nâng Cấp ${p.name}` : 'Nâng Cấp Tháng'} ({finalPrice.toLocaleString('vi-VN')}đ)</span>
                          <ArrowRight className="w-3 h-3" />
                        </>
                      )}
                    </button>
                  </div>
                </div>
              );
            })}
          </div>

          {/* ===== 3. Feature Highlights Comparison Strip ===== */}
          <div className="bg-white rounded-2xl p-5 border border-slate-200/90 shadow-sm space-y-3">
            <h4 className="text-xs font-black text-slate-800 uppercase tracking-wider">
              Tại sao nên nâng cấp Gói PRO Giảng Viên?
            </h4>
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 pt-1">
              <div className="flex items-start gap-3 p-3 rounded-xl bg-slate-50 border border-slate-100">
                <div className="w-8 h-8 rounded-lg bg-teal-100 text-[#008689] flex items-center justify-center shrink-0">
                  <BookOpen className="w-4 h-4" />
                </div>
                <div>
                  <div className="text-xs font-bold text-slate-800">Không Giới Hạn Tệp</div>
                  <div className="text-[11px] text-slate-500 mt-0.5">Nạp hàng chục giáo trình PDF/DOCX phục vụ nghiên cứu & giảng dạy.</div>
                </div>
              </div>

              <div className="flex items-start gap-3 p-3 rounded-xl bg-slate-50 border border-slate-100">
                <div className="w-8 h-8 rounded-lg bg-amber-100 text-amber-700 flex items-center justify-center shrink-0">
                  <Cpu className="w-4 h-4" />
                </div>
                <div>
                  <div className="text-xs font-bold text-slate-800">Chuẩn 6 Mức Bloom</div>
                  <div className="text-[11px] text-slate-500 mt-0.5">Sinh câu hỏi từ Nhận biết đến Đánh giá & Sáng tạo chuẩn kiểm định ABET.</div>
                </div>
              </div>

              <div className="flex items-start gap-3 p-3 rounded-xl bg-slate-50 border border-slate-100">
                <div className="w-8 h-8 rounded-lg bg-indigo-100 text-indigo-700 flex items-center justify-center shrink-0">
                  <Download className="w-4 h-4" />
                </div>
                <div>
                  <div className="text-xs font-bold text-slate-800">Xuất Đề Đa Định Dạng</div>
                  <div className="text-[11px] text-slate-500 mt-0.5">Xuất file Word đề & đáp án, gói QTI nạp trực tiếp Canvas, Moodle LMS.</div>
                </div>
              </div>

              <div className="flex items-start gap-3 p-3 rounded-xl bg-slate-50 border border-slate-100">
                <div className="w-8 h-8 rounded-lg bg-emerald-100 text-emerald-700 flex items-center justify-center shrink-0">
                  <Zap className="w-4 h-4" />
                </div>
                <div>
                  <div className="text-xs font-bold text-slate-800">Ưu Tiên Băng Thông</div>
                  <div className="text-[11px] text-slate-500 mt-0.5">Thời gian sinh đề & bóc tách tài liệu dưới 15 giây, không chờ đợi.</div>
                </div>
              </div>
            </div>
          </div>

          {/* ===== 4. Trust & Security Guarantee Footer with Fluid Gradient Wave ===== */}
          <div className="wave-panel-flow rounded-3xl p-5 text-white flex flex-col sm:flex-row items-center justify-between gap-4 text-xs shadow-lg border border-white/25 relative overflow-hidden">
            <div className="fluid-blob-animate absolute -right-10 -bottom-10 w-60 h-60 bg-white/10 blur-2xl pointer-events-none" />
            <div className="relative z-10 flex items-center gap-3">
              <div className="w-9 h-9 rounded-xl bg-white/20 text-white flex items-center justify-center border border-white/30 shrink-0 shadow-sm">
                <ShieldCheck className="w-5 h-5 text-amber-200" />
              </div>
              <div>
                <span className="font-extrabold text-white text-sm">Thanh toán chuẩn VietQR NAPAS 24/7 an toàn tuyệt đối.</span>
                <span className="text-white/85 block text-[11px] mt-0.5">
                  Tự động quét biến động số dư MB Bank (PayOS) và mở khóa gói cước tức thì sau 2 giây.
                </span>
              </div>
            </div>
            <div className="relative z-10 flex items-center gap-2 text-[11px] text-white/95 shrink-0 bg-white/10 px-3.5 py-2 rounded-xl border border-white/20">
              <Headphones className="w-3.5 h-3.5 text-amber-300" />
              <span>Hỗ trợ kỹ thuật: <strong>quizgen.ai.team@gmail.com</strong></span>
            </div>
          </div>

          {/* ===== 5. Personal Remaining Token Quota Bar (Bottom of Pricing/Payment Modal) ===== */}
          {(() => {
            const tq = liveTokenQuota || subscriptionInfo?.token_quota;
            const matchedPlanLimit = plans.find(
              (pl) => String(pl.code || '').trim().toUpperCase() === currentPlanCode
            )?.token_limit;
            const fallbackLimit =
              typeof matchedPlanLimit === 'number' && matchedPlanLimit > 0
                ? matchedPlanLimit
                : currentPlanCode === 'ENTERPRISE'
                ? 15_000_000
                : currentPlanCode === 'PRO_YEAR'
                ? 3_000_000
                : currentPlanCode === 'PRO_MONTH' || currentPlanCode === 'PRO'
                ? 2_000_000
                : 200_000;
            const effectiveTq = tq || {
              effectiveUsed: 0,
              effectiveLimit: fallbackLimit,
              remainingTokens: fallbackLimit,
              usagePercent: 0,
              isOverQuota: false,
            };
            const used = Math.max(0, effectiveTq.effectiveUsed || 0);
            const limit = Math.max(0, effectiveTq.effectiveLimit || 0);
            const isUnlimitedToken = limit >= 999_999_999;
            const remaining = Math.max(0, effectiveTq.remainingTokens ?? (limit - used));
            const pct = isUnlimitedToken ? 0 : limit > 0 ? Math.min(100, Math.round((used / limit) * 1000) / 10) : 0;
            const barWidth = isUnlimitedToken ? 0 : used > 0 ? Math.max(3, pct) : 0;

            return (
              <div
                data-testid="pricing-personal-token-card"
                className="bg-white rounded-2xl p-4 sm:p-5 border border-slate-200/90 shadow-sm flex flex-col sm:flex-row sm:items-center justify-between gap-4"
              >
                <div className="flex items-center gap-3 min-w-0">
                  <div className="w-10 h-10 rounded-xl bg-gradient-to-br from-amber-50 to-rose-50 border border-amber-200/80 text-amber-600 flex items-center justify-center shrink-0">
                    <Cpu className="w-5 h-5" />
                  </div>
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-xs font-extrabold text-slate-900">
                        Lượt Token Cá Nhân ({subscriptionInfo?.plan_name || currentPlanCode})
                      </span>
                      <span className="text-[11px] font-bold px-2 py-0.5 rounded-full bg-amber-50 text-amber-700 border border-amber-200 tabular-nums">
                        {isUnlimitedToken ? 'Còn lại: Vô hạn token' : `Còn lại: ${remaining.toLocaleString('vi-VN')} token`}
                      </span>
                    </div>
                    <div className="text-[11px] text-slate-500 mt-0.5 tabular-nums">
                      Đã sử dụng <strong className="text-slate-800">{used.toLocaleString('vi-VN')}</strong> /{' '}
                      {isUnlimitedToken ? 'Vô hạn token' : `${limit.toLocaleString('vi-VN')} token (${pct}%)`}
                      {!tq && ' • Đang đồng bộ từ máy chủ'}
                    </div>
                  </div>
                </div>

                {/* Short Horizontal Yellow-to-Red Usage Progress Chart */}
                <div className="w-full sm:w-64 shrink-0 space-y-1.5">
                  <div className="flex items-center justify-between text-[10px] font-bold text-slate-500 tabular-nums">
                    <span>Đã dùng</span>
                    <span className={pct >= 85 ? 'text-rose-600 font-extrabold' : 'text-amber-700'}>
                      {pct}%
                    </span>
                  </div>
                  <div className="h-3 w-full rounded-full bg-slate-100 border border-slate-200/80 overflow-hidden p-0.5">
                    <div
                      className="h-full rounded-full bg-gradient-to-r from-amber-400 via-orange-500 to-rose-600 transition-all duration-500"
                      style={{ width: `${barWidth}%` }}
                      title={`Đã dùng ${used.toLocaleString('vi-VN')} / ${limit.toLocaleString('vi-VN')} token (${pct}%)`}
                    />
                  </div>
                </div>
              </div>
            );
          })()}
            </>
          )}
        </div>
      </div>
    </div>
  );
};
