import React, { useState } from 'react';
import { Wrench } from 'lucide-react';

export interface ModuleMaintenanceNoticeProps {
  moduleName: string;
  compact?: boolean;
  actionSlot?: React.ReactNode;
}

export const ModuleMaintenanceNotice: React.FC<ModuleMaintenanceNoticeProps> = ({
  moduleName,
  compact = false,
  actionSlot,
}) => {
  const [imgFailed, setImgFailed] = useState(false);

  return (
    <div
      className={`w-full flex flex-col items-center justify-center text-center ${
        compact ? 'px-5 py-6 space-y-3.5' : 'px-6 py-10 space-y-4'
      }`}
    >
      <div
        className={`relative rounded-3xl bg-white border border-slate-100 shadow-sm flex items-center justify-center overflow-hidden ${
          compact ? 'w-36 h-36 p-2' : 'w-52 h-52 p-3'
        }`}
      >
        {!imgFailed ? (
          <img
            src="/assets/robot-maintenance.jpg"
            alt="Robot đang sửa chữa và nâng cấp hệ thống"
            onError={() => setImgFailed(true)}
            className="w-full h-full object-contain"
          />
        ) : (
          <div className="w-16 h-16 rounded-2xl bg-amber-50 text-amber-600 flex items-center justify-center">
            <Wrench className="w-8 h-8" />
          </div>
        )}
      </div>

      <div className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-amber-50 border border-amber-200/80 text-amber-700 text-[11px] font-bold">
        <Wrench className="w-3.5 h-3.5 text-amber-600" />
        <span>Đang sửa chữa &amp; nâng cấp</span>
      </div>

      <div className="max-w-md space-y-1.5">
        <h3 className={`font-extrabold text-slate-900 leading-snug ${compact ? 'text-sm' : 'text-base sm:text-lg'}`}>
          Phần {moduleName} hiện tại đang tạm khóa để sửa chữa và nâng cấp, xin lỗi vì đã làm gián đoạn sử dụng!!!
        </h3>
        <p className="text-xs text-slate-500 leading-relaxed">
          Đội ngũ kỹ thuật đang hoàn thiện nâng cấp phân hệ này để mang lại trải nghiệm ổn định hơn. Kính mong Thầy/Cô quay lại sau ít phút.
        </p>
      </div>

      {actionSlot && <div className="pt-1">{actionSlot}</div>}
    </div>
  );
};

export default ModuleMaintenanceNotice;
