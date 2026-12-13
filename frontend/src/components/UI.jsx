import React, { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { AlertTriangle, Check, CheckCircle2, ChevronDown, Copy, Info, Maximize2, WrapText, X } from 'lucide-react';

/**
 * Standardised PageHeader for consistent typography and spacing across all 9 views.
 */
export function PageHeader({ title, count, subtitle, badge, actions }) {
  return (
    <div className="flex flex-wrap items-start justify-between gap-4">
      <div className="space-y-1 min-w-0">
        <div className="flex flex-wrap items-center gap-2.5">
          <h2 className="font-display text-[24px] sm:text-[28px] font-semibold tracking-tight text-[#F4F4F5]">
            {title}{' '}
            {count !== undefined && count !== null && (
              <span className="font-mono text-[20px] font-medium text-[#FFB020]">({count})</span>
            )}
          </h2>
          {badge}
        </div>
        {subtitle && <p className="text-[13.5px] sm:text-[14px] text-[#A1A1AA] leading-relaxed">{subtitle}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2 shrink-0">{actions}</div>}
    </div>
  );
}

/**
 * Standardised SectionHeading for cards and sub-workspaces.
 */
export function SectionHeading({ title, subtitle, action, className = '' }) {
  return (
    <div className={`flex flex-wrap items-start justify-between gap-3 ${className}`}>
      <div className="space-y-0.5 min-w-0">
        <h3 className="font-display text-[17px] sm:text-[18px] font-semibold text-[#F4F4F5] leading-snug">{title}</h3>
        {subtitle && <p className="text-[12.5px] text-[#A1A1AA] leading-relaxed">{subtitle}</p>}
      </div>
      {action && <div className="shrink-0">{action}</div>}
    </div>
  );
}

/**
 * Reusable accessible EmptyState container.
 */
export function EmptyState({ icon: Icon, title, description, action }) {
  return (
    <div className="glass-panel p-8 sm:p-10 text-center space-y-2.5 flex flex-col items-center justify-center">
      {Icon && (
        <div className="p-3 rounded-xl bg-white/[0.04] border border-white/10 text-[#A1A1AA]">
          <Icon className="w-5 h-5" />
        </div>
      )}
      <div className="font-display text-[16px] font-semibold text-[#F4F4F5]">{title}</div>
      {description && <p className="text-[13px] text-[#A1A1AA] max-w-lg leading-relaxed">{description}</p>}
      {action && <div className="pt-1">{action}</div>}
    </div>
  );
}

/**
 * Reusable dismissible NoticeBanner for error, success, warning, and info alerts.
 */
export function NoticeBanner({ type = 'info', message, onDismiss, actionLabel, onAction }) {
  if (!message) return null;
  const styles = {
    error: 'bg-[#EF4444]/10 border-[#EF4444]/40 text-[#EF4444]',
    success: 'bg-[#22C55E]/10 border-[#22C55E]/40 text-[#22C55E]',
    warning: 'bg-[#FFB020]/10 border-[#FFB020]/35 text-[#FFD580]',
    info: 'bg-white/[0.04] border-white/15 text-[#F4F4F5]',
  };
  const Icon = type === 'success' ? CheckCircle2 : type === 'error' || type === 'warning' ? AlertTriangle : Info;

  return (
    <div className={`px-4 py-3 rounded-xl border text-[13px] flex flex-wrap items-center justify-between gap-3 ${styles[type] || styles.info}`}>
      <div className="flex items-start gap-2.5 min-w-0">
        <Icon className="w-4 h-4 shrink-0 mt-0.5" />
        <span className="leading-snug break-words">{message}</span>
      </div>
      <div className="flex items-center gap-2 shrink-0">
        {onAction && actionLabel && (
          <button
            type="button"
            onClick={onAction}
            className="px-2.5 py-1 rounded-lg bg-[#111114] border border-white/15 text-[12px] text-[#F4F4F5] hover:border-[#FFB020]/50"
          >
            {actionLabel}
          </button>
        )}
        {onDismiss && (
          <button type="button" onClick={onDismiss} className="text-[12px] underline opacity-85 hover:opacity-100">
            Dismiss
          </button>
        )}
      </div>
    </div>
  );
}

/**
 * Portal-powered accessible glassmorphism dropdown replacing native <select>.
 * Eliminates backdrop-filter/overflow stacking context traps across cards, modals, and tables,
 * auto-flips upward when near the bottom viewport boundary, and supports full keyboard navigation.
 */
export function SteelSelect({ value, onChange, options, disabled = false, label, className = '' }) {
  const [open, setOpen] = useState(false);
  const [highlightIdx, setHighlightIdx] = useState(0);
  const [coords, setCoords] = useState({ top: 0, left: 0, width: 220, placement: 'bottom', maxHeight: 256 });
  const triggerRef = useRef(null);
  const menuRef = useRef(null);

  const updatePosition = useCallback(() => {
    const el = triggerRef.current;
    if (!el) return;
    const rect = el.getBoundingClientRect();
    const vw = window.innerWidth;
    const vh = window.innerHeight;
    const spaceBelow = vh - rect.bottom - 10;
    const spaceAbove = rect.top - 10;
    const estimatedHeight = Math.min(options.length * 38 + 14, 260);
    const flipUp = spaceBelow < Math.min(estimatedHeight, 175) && spaceAbove > spaceBelow;
    const maxHeight = Math.max(120, Math.min(260, flipUp ? spaceAbove - 8 : spaceBelow - 8));
    const desiredWidth = Math.max(rect.width, 210);
    const width = Math.min(desiredWidth, vw - 24, 380);
    const left = Math.max(12, Math.min(rect.left, vw - width - 12));
    const top = flipUp ? rect.top - 6 : rect.bottom + 6;
    setCoords({ top, left, width, placement: flipUp ? 'top' : 'bottom', maxHeight });
  }, [options.length]);

  useLayoutEffect(() => {
    if (!open) return;
    updatePosition();
    const curIdx = Math.max(0, options.findIndex((o) => String(o.value) === String(value)));
    setHighlightIdx(curIdx);
  }, [open, options, value, updatePosition]);

  useEffect(() => {
    if (!open) return;
    const onDocMouseDown = (e) => {
      if (
        triggerRef.current?.contains(e.target) ||
        menuRef.current?.contains(e.target)
      ) {
        return;
      }
      setOpen(false);
    };
    const onResizeOrScroll = () => updatePosition();
    document.addEventListener('mousedown', onDocMouseDown);
    window.addEventListener('resize', onResizeOrScroll);
    window.addEventListener('scroll', onResizeOrScroll, true);
    return () => {
      document.removeEventListener('mousedown', onDocMouseDown);
      window.removeEventListener('resize', onResizeOrScroll);
      window.removeEventListener('scroll', onResizeOrScroll, true);
    };
  }, [open, updatePosition]);

  const handleKeyDown = (e) => {
    if (disabled) return;
    if (!open && (e.key === 'ArrowDown' || e.key === 'ArrowUp' || e.key === 'Enter' || e.key === ' ')) {
      e.preventDefault();
      setOpen(true);
      return;
    }
    if (!open) return;
    if (e.key === 'Escape') {
      e.preventDefault();
      setOpen(false);
      triggerRef.current?.focus();
    } else if (e.key === 'ArrowDown') {
      e.preventDefault();
      setHighlightIdx((i) => Math.min(options.length - 1, i + 1));
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      setHighlightIdx((i) => Math.max(0, i - 1));
    } else if (e.key === 'Home') {
      e.preventDefault();
      setHighlightIdx(0);
    } else if (e.key === 'End') {
      e.preventDefault();
      setHighlightIdx(options.length - 1);
    } else if (e.key === 'Enter' || e.key === ' ') {
      e.preventDefault();
      const opt = options[highlightIdx];
      if (opt) {
        onChange(opt.value);
        setOpen(false);
        triggerRef.current?.focus();
      }
    }
  };

  const selected = options.find((o) => String(o.value) === String(value)) || options[0];
  const triggerText = selected ? selected.shortLabel || selected.label : 'Select...';

  return (
    <div className={`relative min-w-0 ${className}`}>
      {label && <label className="block text-[12px] font-medium text-[#A1A1AA] mb-1.5">{label}</label>}
      <button
        ref={triggerRef}
        type="button"
        disabled={disabled}
        onClick={() => !disabled && setOpen((o) => !o)}
        onKeyDown={handleKeyDown}
        aria-haspopup="listbox"
        aria-expanded={open}
        title={disabled ? `${selected?.label || ''} (Disabled in current mode)` : selected?.label}
        className="w-full h-[38px] flex items-center justify-between gap-2 bg-[#111114]/95 border border-white/10 hover:border-[#FFB020]/50 focus:outline-none focus:ring-2 focus:ring-[#FFB020]/45 rounded-lg px-3 text-[13px] text-[#F4F4F5] transition-all duration-150 disabled:opacity-45 disabled:cursor-not-allowed text-left"
      >
        <span className="truncate">{triggerText}</span>
        <ChevronDown
          className={`w-4 h-4 text-[#A1A1AA] shrink-0 transition-transform duration-150 ${open ? 'rotate-180 text-[#FFB020]' : ''}`}
        />
      </button>

      {open &&
        typeof document !== 'undefined' &&
        createPortal(
          <div
            ref={menuRef}
            role="listbox"
            style={{
              position: 'fixed',
              left: `${coords.left}px`,
              top: `${coords.top}px`,
              minWidth: `${coords.width}px`,
              maxWidth: '380px',
              maxHeight: `${coords.maxHeight}px`,
              transform: coords.placement === 'top' ? 'translateY(-100%)' : 'none',
              zIndex: 80,
            }}
            className="glass-popover overflow-y-auto rounded-xl py-1.5"
          >
            {options.map((opt, idx) => {
              const isSel = String(opt.value) === String(value);
              const isHi = idx === highlightIdx;
              return (
                <button
                  key={String(opt.value)}
                  type="button"
                  role="option"
                  aria-selected={isSel}
                  onMouseEnter={() => setHighlightIdx(idx)}
                  onClick={() => {
                    onChange(opt.value);
                    setOpen(false);
                    triggerRef.current?.focus();
                  }}
                  className={`w-full text-left px-3.5 py-2 text-[13px] flex items-center justify-between gap-3 transition-colors ${
                    isSel
                      ? 'bg-[#FFB020]/15 text-[#FFD580] font-medium'
                      : isHi
                      ? 'bg-white/[0.07] text-[#F4F4F5]'
                      : 'text-[#F4F4F5] hover:bg-white/5'
                  }`}
                >
                  <span className="whitespace-normal break-words leading-snug">{opt.label}</span>
                  {isSel && <Check className="w-4 h-4 shrink-0 text-[#FFB020]" />}
                </button>
              );
            })}
          </div>,
          document.body
        )}
    </div>
  );
}

/**
 * Glassmorphism JSON viewer with syntax highlighting, Copy JSON, Word Wrap toggle, and Portal Expand Modal.
 */
export function JsonViewer({ data, maxHeight = 'h-72', title = 'JSON Payload' }) {
  const [wrap, setWrap] = useState(true);
  const [copied, setCopied] = useState(false);
  const [expanded, setExpanded] = useState(false);

  const jsonStr = typeof data === 'string' ? data : JSON.stringify(data, null, 2);

  useEffect(() => {
    if (!expanded) return;
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    const onKey = (e) => {
      if (e.key === 'Escape') setExpanded(false);
    };
    document.addEventListener('keydown', onKey);
    return () => {
      document.body.style.overflow = prevOverflow;
      document.removeEventListener('keydown', onKey);
    };
  }, [expanded]);

  const handleCopy = () => {
    navigator.clipboard.writeText(jsonStr);
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  };

  const highlightLine = (line, idx) => {
    const m = line.match(/^(\s*)"([^"]+)":\s*(.*)$/);
    if (!m) {
      return (
        <div key={idx} className="leading-6">
          <span className="text-zinc-400">{line}</span>
        </div>
      );
    }
    const [, indent, key, rest] = m;
    let valColor = 'text-zinc-200';
    if (rest.startsWith('"')) valColor = 'text-[#22C55E]';
    else if (rest.startsWith('null')) valColor = 'text-[#71717A] italic';
    else if (/^(true|false|\d)/.test(rest)) valColor = 'text-[#FFB020]';

    return (
      <div key={idx} className="leading-6">
        <span>{indent}</span>
        <span className="text-[#FFD580]">"{key}"</span>
        <span className="text-zinc-500">: </span>
        <span className={valColor}>{rest}</span>
      </div>
    );
  };

  const renderPre = (clsHeight) => (
    <pre
      className={`bg-[#09090B]/95 border border-white/10 rounded-xl p-3.5 text-[12px] font-mono overflow-auto ${clsHeight} ${
        wrap ? 'whitespace-pre-wrap break-words' : 'whitespace-pre'
      }`}
    >
      {jsonStr.split('\n').map(highlightLine)}
    </pre>
  );

  return (
    <div className="space-y-2">
      <div className="flex items-center justify-end gap-1.5 min-h-[28px]">
        <button
          type="button"
          onClick={() => setWrap((w) => !w)}
          className={`h-[28px] px-2.5 rounded-md border text-[11px] flex items-center gap-1 transition-colors shrink-0 ${
            wrap
              ? 'border-[#FFB020]/40 bg-[#FFB020]/10 text-[#FFD580]'
              : 'border-white/10 bg-[#111114] text-[#A1A1AA] hover:text-white'
          }`}
        >
          <WrapText className="w-3 h-3" /> {wrap ? 'Wrap On' : 'Wrap Off'}
        </button>
        <button
          type="button"
          onClick={handleCopy}
          className="h-[28px] px-2.5 rounded-md border border-white/10 bg-[#111114] text-[11px] text-[#A1A1AA] hover:text-white flex items-center gap-1 transition-colors shrink-0"
        >
          {copied ? <Check className="w-3 h-3 text-[#22C55E]" /> : <Copy className="w-3 h-3" />}
          {copied ? 'Copied' : 'Copy JSON'}
        </button>
        <button
          type="button"
          onClick={() => setExpanded(true)}
          className="h-[28px] px-2.5 rounded-md border border-white/10 bg-[#111114] text-[11px] text-[#A1A1AA] hover:text-white flex items-center gap-1 transition-colors shrink-0"
        >
          <Maximize2 className="w-3 h-3" /> Expand
        </button>
      </div>

      {renderPre(maxHeight)}

      {expanded &&
        typeof document !== 'undefined' &&
        createPortal(
          <div
            className="fixed inset-0 z-[90] bg-black/75 backdrop-blur-md flex items-center justify-center p-4 sm:p-6"
            onClick={(e) => {
              if (e.target === e.currentTarget) setExpanded(false);
            }}
          >
            <div className="glass-elevated w-full max-w-4xl max-h-[85vh] flex flex-col p-5 space-y-3">
              <div className="flex items-center justify-between border-b border-white/10 pb-3">
                <h4 className="font-display text-base font-semibold text-[#FFB020]">{title}</h4>
                <button
                  type="button"
                  aria-label="Close expanded JSON"
                  onClick={() => setExpanded(false)}
                  className="p-1.5 rounded-lg border border-white/10 text-[#A1A1AA] hover:text-white"
                >
                  <X className="w-4 h-4" />
                </button>
              </div>
              <div className="flex-1 min-h-0 overflow-auto">{renderPre('max-h-[68vh]')}</div>
            </div>
          </div>,
          document.body
        )}
    </div>
  );
}

export function SkeletonGrid({ count = 6 }) {
  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4 animate-pulse">
      {Array.from({ length: count }).map((_, i) => (
        <div key={i} className="glass-panel p-5 h-32 space-y-3">
          <div className="h-3.5 w-28 bg-white/10 rounded" />
          <div className="h-8 w-20 bg-white/15 rounded" />
          <div className="h-3 w-40 bg-white/5 rounded" />
        </div>
      ))}
    </div>
  );
}

export function ConfirmModal({ open, title, message, confirmLabel = 'Confirm', danger = true, onConfirm, onCancel }) {
  useEffect(() => {
    if (!open) return;
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    const onKey = (e) => {
      if (e.key === 'Escape' && onCancel) onCancel();
    };
    document.addEventListener('keydown', onKey);
    return () => {
      document.body.style.overflow = prevOverflow;
      document.removeEventListener('keydown', onKey);
    };
  }, [open, onCancel]);

  if (!open || typeof document === 'undefined') return null;
  return createPortal(
    <div
      className="fixed inset-0 z-[90] bg-black/75 backdrop-blur-md flex items-center justify-center p-4"
      onClick={(e) => {
        if (e.target === e.currentTarget && onCancel) onCancel();
      }}
    >
      <div className="glass-elevated max-w-md w-full p-6 space-y-4 border-[#FFB020]/30">
        <div className="flex items-start gap-3">
          <AlertTriangle className={`w-5 h-5 shrink-0 mt-0.5 ${danger ? 'text-[#EF4444]' : 'text-[#FFB020]'}`} />
          <div className="space-y-1.5">
            <h4 className="font-display text-base font-semibold text-[#F4F4F5]">{title}</h4>
            <p className="text-[13px] text-[#A1A1AA] leading-relaxed">{message}</p>
          </div>
        </div>
        <div className="flex justify-end gap-2.5 pt-3 border-t border-white/10">
          <button
            type="button"
            onClick={onCancel}
            className="px-3.5 py-2 rounded-lg border border-white/10 bg-[#111114] text-[13px] text-[#F4F4F5] hover:bg-white/5 transition-colors"
          >
            Cancel
          </button>
          <button
            type="button"
            onClick={onConfirm}
            className={`px-3.5 py-2 rounded-lg text-[13px] font-semibold transition-colors ${
              danger
                ? 'bg-[#EF4444] text-white hover:bg-red-600'
                : 'bg-[#FFB020] text-[#09090B] hover:bg-[#D97706]'
            }`}
          >
            {confirmLabel}
          </button>
        </div>
      </div>
    </div>,
    document.body
  );
}
