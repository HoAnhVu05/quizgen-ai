import React, { useEffect, useState } from 'react';
import { MessageSquare, Users } from 'lucide-react';
import { AdminForumTab } from './AdminForumTab';
import { AdminQGroupTab } from './AdminQGroupTab';

export interface AdminCommunityTabProps {
  initialSubTab?: 'forum' | 'qgroup';
  actorEmail?: string;
  actorName?: string;
  onShowToast?: (type: 'success' | 'error' | 'warning' | 'info', title: string, message: string) => void;
}

export const AdminCommunityTab: React.FC<AdminCommunityTabProps> = ({
  initialSubTab = 'forum',
  actorEmail,
  actorName,
  onShowToast,
}) => {
  const [subTab, setSubTab] = useState<'forum' | 'qgroup'>(initialSubTab);
  const [headerActionsSlot, setHeaderActionsSlot] = useState<HTMLDivElement | null>(null);

  useEffect(() => {
    setSubTab(initialSubTab);
  }, [initialSubTab]);

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="bg-white border border-slate-200 rounded-2xl p-1.5 inline-flex items-center gap-1.5 shadow-sm max-w-full overflow-x-auto">
          <button
            type="button"
            data-testid="admin-community-tab-forum-btn"
            onClick={() => setSubTab('forum')}
            className={`px-4 py-2 rounded-xl text-xs font-extrabold inline-flex items-center gap-2 transition-all cursor-pointer ${
              subTab === 'forum'
                ? 'bg-[#008689] text-white shadow-sm'
                : 'text-slate-600 hover:bg-slate-50 hover:text-slate-900'
            }`}
          >
            <MessageSquare className="w-3.5 h-3.5" />
            <span>Quản lý Diễn đàn</span>
          </button>
          <button
            type="button"
            data-testid="admin-community-tab-qgroup-btn"
            onClick={() => setSubTab('qgroup')}
            className={`px-4 py-2 rounded-xl text-xs font-extrabold inline-flex items-center gap-2 transition-all cursor-pointer ${
              subTab === 'qgroup'
                ? 'bg-[#008689] text-white shadow-sm'
                : 'text-slate-600 hover:bg-slate-50 hover:text-slate-900'
            }`}
          >
            <Users className="w-3.5 h-3.5" />
            <span>Quản lý Q-Group</span>
          </button>
        </div>

        <div ref={setHeaderActionsSlot} className="flex items-center gap-1.5 shrink-0" />
      </div>

      {subTab === 'forum' ? (
        <AdminForumTab
          actorEmail={actorEmail}
          actorName={actorName}
          onShowToast={onShowToast}
          headerActionsSlot={headerActionsSlot}
        />
      ) : (
        <AdminQGroupTab
          actorEmail={actorEmail}
          actorName={actorName}
          onShowToast={onShowToast}
          headerActionsSlot={headerActionsSlot}
        />
      )}
    </div>
  );
};
