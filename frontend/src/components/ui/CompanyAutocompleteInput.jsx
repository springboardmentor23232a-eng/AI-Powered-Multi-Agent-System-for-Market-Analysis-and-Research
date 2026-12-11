import React, { useState, useEffect, useRef, useCallback } from 'react';
import { createPortal } from 'react-dom';
import { AlertCircle, Search } from 'lucide-react';
import Spinner from './Spinner';
import { useCompanySearch } from '../../hooks/useCompanySearch';

/**
 * Shared high-contrast stock suggestion row used by both CompanyAutocompleteInput
 * and TerminalCommandBar so visual design stays uniform across the application.
 */
export function StockSuggestionRow({
  item,
  isHighlighted = false,
  onSelect,
  onMouseEnter,
  itemRef,
}) {
  const exchangeLabel = item.exchange || item.market || '';
  const metaParts = [item.sector, item.country].filter(Boolean);

  return (
    <button
      ref={itemRef}
      type="button"
      role="option"
      aria-selected={isHighlighted}
      onMouseDown={(e) => {
        // Keep focus stability & avoid input blur racing ahead of click
        e.preventDefault();
      }}
      onClick={() => onSelect(item)}
      onMouseEnter={onMouseEnter}
      className={`w-full flex items-center justify-between gap-3 px-3.5 py-2.5 text-left transition-colors border-b border-slate-100 last:border-b-0 ${
        isHighlighted
          ? 'bg-blue-100/90 border-l-4 border-l-blue-600'
          : 'bg-[#FFFFFF] hover:bg-blue-50 border-l-4 border-l-transparent'
      }`}
    >
      <div className="flex items-center gap-3 min-w-0">
        <div
          className={`flex h-8 w-8 items-center justify-center rounded-lg font-mono font-bold text-xs shrink-0 ${
            isHighlighted
              ? 'bg-blue-600 text-white'
              : 'bg-blue-50 text-blue-700 border border-blue-200'
          }`}
        >
          {(item.ticker || '?').slice(0, 2)}
        </div>

        <div className="min-w-0">
          <div className="text-sm font-semibold text-[#1E293B] truncate">
            {item.company_name || item.ticker}
          </div>
          <div className="flex items-center gap-1.5 flex-wrap mt-0.5">
            <span className="font-mono text-xs font-bold text-[#0F172A]">
              {item.ticker}
            </span>
            {exchangeLabel && (
              <span
                className={`text-[10px] font-mono font-semibold px-1.5 py-0.5 rounded border ${
                  isHighlighted
                    ? 'bg-white text-blue-800 border-blue-300'
                    : 'bg-slate-100 text-[#334155] border-slate-200'
                }`}
              >
                {exchangeLabel}
              </span>
            )}
            {metaParts.length > 0 && (
              <span className="text-xs text-[#64748B] truncate max-w-[220px]">
                • {metaParts[0]}
              </span>
            )}
          </div>
        </div>
      </div>

      {item.currency && (
        <span className="text-[11px] font-mono font-semibold text-[#64748B] shrink-0">
          {item.currency}
        </span>
      )}
    </button>
  );
}

/**
 * Reusable Company & Ticker Autocomplete Input for SAI ANALYSIS agents.
 * Renders its suggestion list via React Portal at z-[9999] so charts, cards,
 * tabs, and overflow containers never clip or obscure the dropdown.
 */
export default function CompanyAutocompleteInput({
  value = '',
  onChange = () => {},
  onSelect,
  onSubmit,
  id,
  placeholder = 'Search company or ticker (e.g. Infosys, AAPL)',
  ariaLabel = 'Search company or stock ticker',
  disabled = false,
  uppercase = false,
  inputClassName = 'input-base py-2 px-3 text-xs font-mono',
  wrapperClassName = 'relative',
  showSearchIcon = false,
  minDropdownWidth = 390,
}) {
  const [isOpen, setIsOpen] = useState(false);
  const [highlightedIndex, setHighlightedIndex] = useState(0);
  const [coords, setCoords] = useState(null);

  const wrapperRef = useRef(null);
  const inputRef = useRef(null);
  const dropdownRef = useRef(null);
  const optionRefs = useRef([]);

  const { results, searching, searchError, hasSearched, isEligible } = useCompanySearch(value, {
    minLength: 2,
    debounceMs: 250,
    enabled: !disabled,
  });

  const showDropdown =
    isOpen && isEligible && (searching || Boolean(searchError) || results.length > 0 || hasSearched);

  const updatePosition = useCallback(() => {
    if (!wrapperRef.current || typeof window === 'undefined') return;
    const rect = wrapperRef.current.getBoundingClientRect();
    const vw = window.innerWidth;
    const vh = window.innerHeight;
    const width = Math.min(Math.max(rect.width, minDropdownWidth), vw - 24);
    const left = Math.max(12, Math.min(rect.left, vw - width - 12));
    const spaceBelow = vh - rect.bottom - 12;
    const openUp = spaceBelow < 220 && rect.top > spaceBelow;
    const top = openUp ? Math.max(12, rect.top - 346) : rect.bottom + 6;
    const maxHeight = openUp ? Math.min(340, rect.top - 18) : Math.min(340, Math.max(180, spaceBelow));
    setCoords({ top, left, width, maxHeight });
  }, [minDropdownWidth]);

  useEffect(() => {
    if (!showDropdown) return undefined;
    const rafId = requestAnimationFrame(updatePosition);
    const handleReposition = () => updatePosition();
    window.addEventListener('scroll', handleReposition, true);
    window.addEventListener('resize', handleReposition);
    return () => {
      cancelAnimationFrame(rafId);
      window.removeEventListener('scroll', handleReposition, true);
      window.removeEventListener('resize', handleReposition);
    };
  }, [showDropdown, updatePosition, results.length]);

  useEffect(() => {
    const handleOutsideClick = (e) => {
      const inWrapper = wrapperRef.current?.contains(e.target);
      const inDropdown = dropdownRef.current?.contains(e.target);
      if (!inWrapper && !inDropdown) {
        setIsOpen(false);
      }
    };
    document.addEventListener('mousedown', handleOutsideClick);
    return () => document.removeEventListener('mousedown', handleOutsideClick);
  }, []);

  const activeIdx = results.length > 0 ? Math.min(highlightedIndex, results.length - 1) : -1;

  useEffect(() => {
    if (showDropdown && activeIdx >= 0 && optionRefs.current[activeIdx]) {
      optionRefs.current[activeIdx].scrollIntoView({ block: 'nearest' });
    }
  }, [activeIdx, showDropdown]);

  const handleChoose = (item) => {
    if (!item) return;
    setIsOpen(false);
    setHighlightedIndex(0);
    onChange(item.ticker);
    if (onSelect) {
      onSelect(item);
    }
  };

  const handleKeyDown = (e) => {
    if (e.key === 'ArrowDown') {
      e.preventDefault();
      if (!isOpen) {
        setIsOpen(true);
        setHighlightedIndex(0);
      } else if (results.length > 0) {
        setHighlightedIndex((prev) => (prev + 1) % results.length);
      }
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      if (!isOpen) {
        setIsOpen(true);
        setHighlightedIndex(Math.max(0, results.length - 1));
      } else if (results.length > 0) {
        setHighlightedIndex((prev) => (prev - 1 + results.length) % results.length);
      }
    } else if (e.key === 'Enter') {
      if (isOpen && results.length > 0 && activeIdx >= 0 && results[activeIdx]) {
        e.preventDefault();
        handleChoose(results[activeIdx]);
      } else {
        setIsOpen(false);
        if (onSubmit) {
          onSubmit(value);
        }
      }
    } else if (e.key === 'Escape') {
      setIsOpen(false);
    }
  };

  return (
    <div ref={wrapperRef} className={wrapperClassName}>
      <div className="relative flex items-center">
        {showSearchIcon && (
          <Search className="pointer-events-none absolute left-3 h-3.5 w-3.5 text-[#64748B]" aria-hidden="true" />
        )}
        <input
          ref={inputRef}
          id={id}
          type="text"
          role="combobox"
          aria-autocomplete="list"
          aria-expanded={showDropdown}
          aria-label={ariaLabel}
          autoComplete="off"
          value={value}
          disabled={disabled}
          onChange={(e) => {
            const raw = e.target.value;
            const next = uppercase && !raw.includes(' ') ? raw.toUpperCase() : raw;
            onChange(next);
            setIsOpen(true);
            setHighlightedIndex(0);
          }}
          onFocus={() => {
            if ((value || '').trim().length >= 2) {
              setIsOpen(true);
            }
          }}
          onKeyDown={handleKeyDown}
          placeholder={placeholder}
          className={`${inputClassName} ${showSearchIcon ? 'pl-8 pr-7' : 'pr-7'}`}
        />
        {searching && (
          <span className="pointer-events-none absolute right-2.5 flex items-center">
            <Spinner className="h-3.5 w-3.5 text-blue-600" />
          </span>
        )}
      </div>

      {showDropdown &&
        coords &&
        typeof document !== 'undefined' &&
        createPortal(
          <div
            ref={dropdownRef}
            role="listbox"
            aria-label="Company search suggestions"
            style={{
              position: 'fixed',
              top: `${coords.top}px`,
              left: `${coords.left}px`,
              width: `${coords.width}px`,
              maxHeight: `${coords.maxHeight}px`,
            }}
            className="z-[9999] overflow-y-auto rounded-2xl bg-[#FFFFFF] border border-slate-200 shadow-[0_14px_34px_rgba(15,23,42,0.16),0_2px_8px_rgba(15,23,42,0.06)] text-[#1E293B]"
          >
            {searching && results.length === 0 && (
              <div className="px-4 py-3.5 flex items-center gap-2.5 text-xs font-medium text-[#475569] bg-[#FFFFFF]">
                <Spinner className="h-3.5 w-3.5 text-blue-600" />
                <span>Searching companies &amp; tickers...</span>
              </div>
            )}

            {searchError && (
              <div className="px-4 py-3 flex items-center gap-2 text-xs font-medium text-red-800 bg-red-50 border-b border-red-200">
                <AlertCircle className="h-4 w-4 text-red-700 shrink-0" />
                <span>{searchError}</span>
              </div>
            )}

            {results.length > 0 && (
              <div>
                <div className="px-3.5 py-2 bg-[#F8FAFC] border-b border-slate-200 text-[10px] font-mono font-semibold uppercase tracking-wider text-[#64748B] flex items-center justify-between gap-2">
                  <span className="whitespace-nowrap">Matches ({results.length})</span>
                  <span className="whitespace-nowrap hidden sm:inline">↑↓ Navigate • Enter Select</span>
                </div>
                {results.map((item, idx) => (
                  <StockSuggestionRow
                    key={`${item.ticker}-${idx}`}
                    item={item}
                    isHighlighted={activeIdx === idx}
                    onSelect={handleChoose}
                    onMouseEnter={() => setHighlightedIndex(idx)}
                    itemRef={(el) => {
                      optionRefs.current[idx] = el;
                    }}
                  />
                ))}
              </div>
            )}

            {!searching && !searchError && hasSearched && results.length === 0 && (
              <div className="px-4 py-4 text-center bg-[#FFFFFF]">
                <p className="text-xs font-semibold text-[#1E293B]">
                  No companies or tickers found matching &ldquo;{value.trim()}&rdquo;
                </p>
                <p className="text-[11px] text-[#64748B] mt-1">
                  Press Enter to search the entered symbol directly.
                </p>
              </div>
            )}
          </div>,
          document.body
        )}
    </div>
  );
}
