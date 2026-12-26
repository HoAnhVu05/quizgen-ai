import React, { useRef, useEffect } from 'react';
import { createPortal } from 'react-dom';
import { CornerDownLeft, Search, X } from 'lucide-react';
import { AccessibleModal } from '../common/AccessibleModal';
import { ScreenId } from '../../types';
import { NavCommand } from './spotlightCommands';

interface SpotlightCommandModalProps {
  isOpen: boolean;
  searchValue: string;
  selectedIndex: number;
  commands: NavCommand[];
  currentScreen: ScreenId;
  onSearchChange: (v: string) => void;
  onSelectedIndexChange: (idx: number) => void;
  onSelectCommand: (cmd: NavCommand) => void;
  onClose: () => void;
}

export const SpotlightCommandModal: React.FC<SpotlightCommandModalProps> = ({
  isOpen,
  searchValue,
  selectedIndex,
  commands,
  currentScreen,
  onSearchChange,
  onSelectedIndexChange,
  onSelectCommand,
  onClose,
}) => {
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (isOpen) {
      window.setTimeout(() => inputRef.current?.focus(), 20);
    }
  }, [isOpen]);

  if (!isOpen || typeof document === 'undefined') return null;

  return createPortal(
    <AccessibleModal
      isOpen={isOpen}
      onClose={onClose}
      ariaLabel="Tìm kiếm nhanh chức năng hệ thống"
      zIndexClass="z-[270]"
      overlayClassName="items-start pt-16 sm:pt-24 bg-slate-900/55"
      panelClassName="max-w-2xl w-full bg-white rounded-3xl shadow-2xl border border-slate-200 overflow-hidden flex flex-col max-h-[75vh]"
    >
      <div className="p-4 border-b border-slate-100 flex items-center gap-3 bg-white">
        <Search className="w-5 h-5 text-[#008689] shrink-0" />
        <input
          data-testid="topheader-spotlight-search-input"
          ref={inputRef}
          type="text"
          value={searchValue}
          onChange={(e) => {
            onSearchChange(e.target.value);
            onSelectedIndexChange(0);
          }}
          onKeyDown={(e) => {
            if (e.key === 'ArrowDown') {
              e.preventDefault();
              onSelectedIndexChange((selectedIndex + 1) % Math.max(1, commands.length));
            } else if (e.key === 'ArrowUp') {
              e.preventDefault();
              onSelectedIndexChange((selectedIndex - 1 + commands.length) % Math.max(1, commands.length));
            } else if (e.key === 'Enter' && commands[selectedIndex]) {
              e.preventDefault();
              onSelectCommand(commands[selectedIndex]);
            }
          }}
          placeholder="Tìm trang hoặc chức năng: thư viện, sinh đề, đối soát, nhóm, xuất bản..."
          className="flex-1 text-sm text-slate-900 placeholder-slate-400 outline-none bg-transparent font-medium"
        />
        {searchValue && (
          <button
            type="button"
            data-testid="topheader-spotlight-clear-btn"
            onClick={() => {
              onSearchChange('');
              inputRef.current?.focus();
            }}
            title="Xóa từ khóa tìm kiếm"
            className="p-1 rounded-full hover:bg-slate-100 text-slate-500 hover:text-slate-700 cursor-pointer transition-colors"
          >
            <X className="w-4 h-4" />
          </button>
        )}
        <button
          type="button"
          data-testid="topheader-spotlight-close-btn"
          onClick={onClose}
          title="Đóng thanh tìm kiếm (ESC)"
          className="flex items-center gap-1 px-2.5 py-1 text-xs font-semibold bg-slate-100 hover:bg-rose-50 hover:text-[#da1c2d] border border-slate-200 text-slate-600 rounded-xl transition-colors cursor-pointer"
        >
          <X className="w-3.5 h-3.5" />
          <span>ESC</span>
        </button>
      </div>

      <div className="flex-1 overflow-y-auto p-3 space-y-1 divide-y divide-slate-100">
        {commands.length === 0 ? (
          <div className="p-10 text-center text-slate-500 space-y-2">
            <Search className="w-8 h-8 mx-auto text-slate-300" />
            <p className="font-bold text-sm text-slate-700">Không tìm thấy chức năng phù hợp</p>
            <p className="text-xs">Thử từ khóa: &quot;thư viện&quot;, &quot;sinh đề&quot;, &quot;đối soát&quot;, &quot;nhóm&quot;, &quot;xuất đề&quot;...</p>
          </div>
        ) : (
          commands.map((cmd, idx) => {
            const Icon = cmd.icon;
            const isSelected = idx === selectedIndex;
            const isCurrent = cmd.screenId === currentScreen;
            return (
              <div
                key={cmd.id}
                onClick={() => onSelectCommand(cmd)}
                onMouseEnter={() => onSelectedIndexChange(idx)}
                className={`p-3 rounded-2xl cursor-pointer transition-colors flex items-center justify-between gap-3 ${
                  isSelected ? 'bg-teal-50 text-teal-950 ring-1 ring-teal-200' : 'hover:bg-slate-50 text-slate-700'
                }`}
              >
                <div className="flex items-center gap-3 min-w-0">
                  <div className={`w-9 h-9 rounded-xl flex items-center justify-center shrink-0 ${cmd.iconBg} ${cmd.iconColor}`}>
                    <Icon className="w-4 h-4" />
                  </div>
                  <div className="min-w-0">
                    <div className="flex items-center gap-2">
                      {cmd.stepTag && (
                        <span className="px-2 py-0.5 rounded-md text-xs font-semibold bg-slate-100 text-slate-600 shrink-0">
                          {cmd.stepTag}
                        </span>
                      )}
                      <h4 className="font-semibold text-xs sm:text-sm text-slate-900 truncate">{cmd.title}</h4>
                      {isCurrent && (
                        <span className="px-2 py-0.5 rounded-full text-xs font-medium bg-emerald-100 text-emerald-800 shrink-0">
                          Đang mở
                        </span>
                      )}
                    </div>
                    <p className="text-xs text-slate-500 truncate mt-0.5">{cmd.description}</p>
                  </div>
                </div>
                <div className="flex items-center gap-2 shrink-0">
                  {cmd.categoryLabel && (
                    <span className="hidden sm:inline-block px-2 py-0.5 rounded-md bg-slate-100 text-slate-500 font-mono text-[10px]">
                      {cmd.categoryLabel}
                    </span>
                  )}
                  <div className={`p-1.5 rounded-xl shrink-0 ${isSelected ? 'bg-teal-600 text-white' : 'text-slate-300'}`}>
                    <CornerDownLeft className="w-3.5 h-3.5" />
                  </div>
                </div>
              </div>
            );
          })
        )}
      </div>

      <div className="px-4 py-2.5 bg-slate-50 border-t border-slate-100 flex items-center justify-between text-xs text-slate-500">
        <span>QuizGen AI Spotlight • {commands.length} kết quả</span>
        <span className="flex items-center gap-1.5">
          <span>Dùng</span>
          <kbd className="px-1.5 py-0.5 bg-white border border-slate-200 rounded font-mono text-xs">↑</kbd>
          <kbd className="px-1.5 py-0.5 bg-white border border-slate-200 rounded font-mono text-xs">↓</kbd>
          <span>để chọn,</span>
          <kbd className="px-1.5 py-0.5 bg-white border border-slate-200 rounded font-mono text-xs">Enter</kbd>
          <span>để mở</span>
        </span>
      </div>
    </AccessibleModal>,
    document.body
  );
};
