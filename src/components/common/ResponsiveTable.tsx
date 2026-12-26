import React, { useEffect, useRef, useState } from 'react';

export interface ResponsiveTableProps {
  children: React.ReactNode;
  className?: string;
  innerClassName?: string;
}

/**
 * Wrapper cho bảng dữ liệu hỗ trợ cuộn ngang mượt kèm bóng chỉ báo khi tràn.
 */
export const ResponsiveTable: React.FC<ResponsiveTableProps> = ({
  children,
  className = '',
  innerClassName = '',
}) => {
  const scrollRef = useRef<HTMLDivElement | null>(null);
  const [canScrollRight, setCanScrollRight] = useState(false);

  useEffect(() => {
    const el = scrollRef.current;
    if (!el) return;
    const update = () => {
      setCanScrollRight(el.scrollWidth - el.clientWidth - el.scrollLeft > 4);
    };
    update();
    el.addEventListener('scroll', update, { passive: true });
    window.addEventListener('resize', update);
    return () => {
      el.removeEventListener('scroll', update);
      window.removeEventListener('resize', update);
    };
  }, [children]);

  return (
    <div className={`relative border border-slate-200 rounded-2xl bg-white ${className}`}>
      <div
        ref={scrollRef}
        className={`w-full overflow-x-auto rounded-2xl ${innerClassName}`}
      >
        {children}
      </div>
      {canScrollRight && (
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-y-0 right-0 w-6 rounded-r-2xl bg-gradient-to-l from-slate-900/10 to-transparent"
        />
      )}
    </div>
  );
};

export default ResponsiveTable;
