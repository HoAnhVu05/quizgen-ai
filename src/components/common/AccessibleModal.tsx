import React, { useEffect, useId, useRef } from 'react';

export interface AccessibleModalProps {
  isOpen: boolean;
  onClose: () => void;
  title?: React.ReactNode;
  ariaLabel?: string;
  disableDismiss?: boolean;
  overlayClassName?: string;
  panelClassName?: string;
  zIndexClass?: string;
  dataTestId?: string;
  children: React.ReactNode;
}

const FOCUSABLE_SELECTOR = [
  'a[href]',
  'button:not([disabled])',
  'textarea:not([disabled])',
  'input:not([disabled])',
  'select:not([disabled])',
  '[tabindex]:not([tabindex="-1"])',
].join(', ');

const openModalStack: string[] = [];

export const AccessibleModal: React.FC<AccessibleModalProps> = ({
  isOpen,
  onClose,
  title,
  ariaLabel,
  disableDismiss = false,
  overlayClassName = '',
  panelClassName = '',
  zIndexClass = 'z-modal',
  dataTestId,
  children,
}) => {
  const modalId = useId();
  const titleId = useId();
  const panelRef = useRef<HTMLDivElement | null>(null);
  const previousFocusRef = useRef<HTMLElement | null>(null);
  const onCloseRef = useRef(onClose);

  useEffect(() => {
    onCloseRef.current = onClose;
  }, [onClose]);

  useEffect(() => {
    if (!isOpen) return;
    openModalStack.push(modalId);
    previousFocusRef.current = document.activeElement as HTMLElement | null;
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';

    const focusTimer = window.setTimeout(() => {
      if (openModalStack[openModalStack.length - 1] !== modalId) return;
      const panel = panelRef.current;
      if (!panel) return;
      const focusable = panel.querySelectorAll<HTMLElement>(FOCUSABLE_SELECTOR);
      if (focusable.length > 0 && !panel.contains(document.activeElement)) {
        focusable[0].focus();
      } else if (!panel.contains(document.activeElement)) {
        panel.focus();
      }
    }, 10);

    const onKeyDown = (e: KeyboardEvent) => {
      if (openModalStack[openModalStack.length - 1] !== modalId) return;
      if (e.key === 'Escape' && !disableDismiss) {
        e.stopPropagation();
        onCloseRef.current();
        return;
      }
      if (e.key !== 'Tab') return;
      const panel = panelRef.current;
      if (!panel) return;
      const focusable = Array.from(panel.querySelectorAll<HTMLElement>(FOCUSABLE_SELECTOR)).filter(
        (el) => el.offsetParent !== null
      );
      if (focusable.length === 0) return;
      const first = focusable[0];
      const last = focusable[focusable.length - 1];
      if (e.shiftKey && document.activeElement === first) {
        e.preventDefault();
        last.focus();
      } else if (!e.shiftKey && document.activeElement === last) {
        e.preventDefault();
        first.focus();
      }
    };

    window.addEventListener('keydown', onKeyDown);
    return () => {
      const idx = openModalStack.lastIndexOf(modalId);
      if (idx >= 0) openModalStack.splice(idx, 1);
      window.clearTimeout(focusTimer);
      window.removeEventListener('keydown', onKeyDown);
      if (openModalStack.length === 0) {
        document.body.style.overflow = prevOverflow;
      }
      previousFocusRef.current?.focus?.();
    };
  }, [isOpen, disableDismiss, modalId]);

  if (!isOpen) return null;

  return (
    <div
      data-testid={dataTestId}
      className={`fixed inset-0 ${zIndexClass} flex items-center justify-center bg-slate-950/60 backdrop-blur-sm p-3 sm:p-4 animate-in fade-in duration-150 ${overlayClassName}`}
      onMouseDown={(e) => {
        if (!disableDismiss && e.target === e.currentTarget) {
          onClose();
        }
      }}
    >
      <div
        ref={panelRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby={title ? titleId : undefined}
        aria-label={!title ? ariaLabel || 'Hộp thoại' : undefined}
        tabIndex={-1}
        className={`relative outline-none animate-in zoom-in-95 duration-150 ${panelClassName}`}
      >
        {title && (
          <h2 id={titleId} className="sr-only">
            {title}
          </h2>
        )}
        {children}
      </div>
    </div>
  );
};

export default AccessibleModal;
