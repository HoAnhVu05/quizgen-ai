import React from 'react';
import { AdminVatReportPanel } from './payments/AdminVatReportPanel';
import { AdminVouchersPanel } from './payments/AdminVouchersPanel';

export interface AdminFinancePowerPanelProps {
  actorEmail?: string;
  onShowToast?: (type: 'success' | 'error' | 'warning' | 'info', title: string, message: string) => void;
}

export const AdminFinancePowerPanel: React.FC<AdminFinancePowerPanelProps> = ({
  actorEmail,
  onShowToast,
}) => (
  <div className="grid grid-cols-1 xl:grid-cols-3 gap-5">
    <div className="xl:col-span-2">
      <AdminVatReportPanel onShowToast={onShowToast} />
    </div>
    <div>
      <AdminVouchersPanel actorEmail={actorEmail} onShowToast={onShowToast} />
    </div>
  </div>
);
