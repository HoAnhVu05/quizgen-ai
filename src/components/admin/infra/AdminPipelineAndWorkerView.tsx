import React, { useState } from 'react';
import { Activity, Cpu } from 'lucide-react';
import { AdminPipelineTab } from '../AdminPipelineTab';
import { AdminWorkerPanel } from './AdminWorkerPanel';

export interface AdminPipelineAndWorkerViewProps {
  pipelineTasks: any[];
  pipelineSummary: any;
  isLoadingPipelines: boolean;
  fetchLivePipelines: (silent?: boolean) => Promise<void>;
  handleRetryPipeline: (task: any) => Promise<void>;
  handleCancelPipeline: (task: any) => Promise<void>;
  isRetryingTaskId: string | null;
  isCancelingTaskId: string | null;
  onOpenLibrary?: () => void;
  onShowToast?: (type: 'success' | 'error' | 'warning' | 'info', title: string, message: string) => void;
}

export const AdminPipelineAndWorkerView: React.FC<AdminPipelineAndWorkerViewProps> = ({
  pipelineTasks,
  pipelineSummary,
  isLoadingPipelines,
  fetchLivePipelines,
  handleRetryPipeline,
  handleCancelPipeline,
  isRetryingTaskId,
  isCancelingTaskId,
  onOpenLibrary,
  onShowToast,
}) => {
  const [subView, setSubView] = useState<'queue' | 'worker'>('queue');

  return (
    <div className="space-y-4">
      <div className="inline-flex items-center p-1 rounded-xl bg-white border border-slate-200 shadow-sm">
        <button
          type="button"
          data-testid="admin-infra-queue-pill-btn"
          onClick={() => setSubView('queue')}
          className={`inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg text-xs font-bold transition-colors cursor-pointer ${
            subView === 'queue'
              ? 'bg-[#008689] text-white shadow-sm'
              : 'text-slate-600 hover:bg-slate-50'
          }`}
        >
          <Activity className="w-3.5 h-3.5" />
          <span>Hàng đợi xử lý trực tiếp</span>
          {(pipelineSummary?.activePipelines || 0) > 0 && (
            <span className={`px-1.5 py-0.5 rounded-full text-[10px] font-mono ${subView === 'queue' ? 'bg-white/20 text-white' : 'bg-teal-50 text-[#008689]'}`}>
              {pipelineSummary.activePipelines}
            </span>
          )}
        </button>
        <button
          type="button"
          data-testid="admin-infra-worker-pill-btn"
          onClick={() => setSubView('worker')}
          className={`inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg text-xs font-bold transition-colors cursor-pointer ${
            subView === 'worker'
              ? 'bg-[#008689] text-white shadow-sm'
              : 'text-slate-600 hover:bg-slate-50'
          }`}
        >
          <Cpu className="w-3.5 h-3.5" />
          <span>Cụm Worker GPU</span>
        </button>
      </div>

      {subView === 'queue' ? (
        <AdminPipelineTab
          pipelineTasks={pipelineTasks}
          pipelineSummary={pipelineSummary}
          isLoadingPipelines={isLoadingPipelines}
          fetchLivePipelines={fetchLivePipelines}
          handleRetryPipeline={handleRetryPipeline}
          handleCancelPipeline={handleCancelPipeline}
          isRetryingTaskId={isRetryingTaskId}
          isCancelingTaskId={isCancelingTaskId}
          onOpenLibrary={onOpenLibrary}
        />
      ) : (
        <AdminWorkerPanel onShowToast={onShowToast} />
      )}
    </div>
  );
};

export default AdminPipelineAndWorkerView;
