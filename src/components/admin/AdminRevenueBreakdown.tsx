import React from 'react';
import { OrderItem, RevenueBreakdownData } from './adminTypes';
import { AdminPaymentsOverviewSection } from './payments/AdminPaymentsOverviewSection';

export interface AdminRevenueBreakdownProps {
  data: RevenueBreakdownData | null;
  orders: OrderItem[];
  isLoading?: boolean;
}

export const AdminRevenueBreakdown: React.FC<AdminRevenueBreakdownProps> = ({
  data,
  orders,
}) => <AdminPaymentsOverviewSection revenueBreakdown={data} orders={orders} />;
