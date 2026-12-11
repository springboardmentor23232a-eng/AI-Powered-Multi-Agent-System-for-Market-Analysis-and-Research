/**
 * TerminalCommandBar.jsx
 * Universal Command Bar & Global Omnisearch for SAI ANALYSIS.
 *
 * Capabilities:
 * - Multi-exchange stock search & real-time autocomplete (NSE, BSE, NASDAQ, NYSE)
 * - Platform workspace navigation (Terminal Overview, Watchlist, Archive)
 * - AI Agent quick-launch routing (Dataset Validation, Fundamental Analysis, Roadmap Agents)
 * - Keyboard navigation (Ctrl+K / Cmd+K focus, Arrow keys, Enter to execute, Escape to dismiss)
 * - Analysis period and market exchange controls
 * - User Preferences modal launcher
 */

import React, { useState, useEffect, useRef, useCallback, useMemo } from 'react';
import {
  Search,
  Sliders,
  TrendingUp,
  LayoutDashboard,
  Cpu,
  Command,
} from 'lucide-react';
import Spinner from '../ui/Spinner';
import { StockSuggestionRow } from '../ui/CompanyAutocompleteInput';
import { useCompanySearch } from '../../hooks/useCompanySearch';
import {
  getAllPlatformWorkspaces,
  AGENT_REGISTRY,
} from '../../config/agentRegistry';

const QUICK_TICKERS = [
  { ticker: 'INFY.NS', name: 'Infosys Limited', market: 'NSE' },
  { ticker: 'TCS.NS', name: 'Tata Consultancy Services', market: 'NSE' },
  { ticker: 'AAPL', name: 'Apple Inc.', market: 'NASDAQ' },
  { ticker: 'MSFT', name: 'Microsoft Corporation', market: 'NASDAQ' },
  { ticker: 'NVDA', name: 'NVIDIA Corporation', market: 'NASDAQ' },
  { ticker: 'RELIANCE.NS', name: 'Reliance Industries', market: 'NSE' },
];

const PERIODS = ['1d', '5d', '1mo', '6mo', '1y', '5y'];
const MARKETS = ['NSE', 'BSE', 'NASDAQ', 'NYSE'];

export default function TerminalCommandBar({
  searchQuery = '',
  setSearchQuery = () => {},
  onSelectStock = () => {},
  onRunResearch = () => {},
  selectedStock = null,
  activeStock = null,
  market = 'NSE',
  setMarket = () => {},
  period = '1mo',
  setPeriod = () => {},
  loading = false,
  onOpenPreferences = () => {},
  onSelectWorkspace = () => {},
}) {
  const [isOpen, setIsOpen] = useState(false);
  const [selectedIndex, setSelectedIndex] = useState(0);

  const inputRef = useRef(null);
  const dropdownRef = useRef(null);

  const {
    results: searchResults,
    searching,
    searchError,
    hasSearched,
  } = useCompanySearch(searchQuery, { minLength: 2, debounceMs: 250, enabled: isOpen });

  const workspaces = useMemo(() => getAllPlatformWorkspaces(), []);

  // Global Ctrl+K / Cmd+K keyboard shortcut
  useEffect(() => {
    const handleKeyDown = (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        inputRef.current?.focus();
        setIsOpen(true);
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, []);

  // Close dropdown on outside click
  useEffect(() => {
    const handleClickOutside = (e) => {
      if (
        inputRef.current &&
        !inputRef.current.contains(e.target) &&
        dropdownRef.current &&
        !dropdownRef.current.contains(e.target)
      ) {
        setIsOpen(false);
      }
    };
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, []);

  // Filter workspaces & agents based on search query
  const matchingWorkspaces = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    if (!q) return [];
    return workspaces.filter(
      (w) => w.name.toLowerCase().includes(q) || w.id.toLowerCase().includes(q)
    );
  }, [searchQuery, workspaces]);

  const matchingAgents = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    if (!q) return [];
    return AGENT_REGISTRY.filter(
      (a) =>
        a.name.toLowerCase().includes(q) ||
        a.shortName.toLowerCase().includes(q) ||
        a.module.toLowerCase().includes(q) ||
        a.capabilities.some((c) => c.toLowerCase().includes(q))
    );
  }, [searchQuery]);

  // Flattened items for keyboard arrow navigation
  const navigableItems = useMemo(() => {
    const items = [];
    matchingWorkspaces.forEach((w) => items.push({ type: 'workspace', data: w }));
    matchingAgents.forEach((a) => items.push({ type: 'agent', data: a }));
    searchResults.forEach((s) => items.push({ type: 'stock', data: s }));
    if (!searchQuery.trim() && searchResults.length === 0) {
      QUICK_TICKERS.forEach((qt) => items.push({ type: 'quick_ticker', data: qt }));
    }
    return items;
  }, [matchingWorkspaces, matchingAgents, searchResults, searchQuery]);

  const handleSelectNavigableItem = useCallback(
    (item) => {
      if (!item) return;
      if (item.type === 'workspace') {
        onSelectWorkspace(item.data.id);
        setIsOpen(false);
      } else if (item.type === 'agent') {
        onSelectWorkspace(item.data.id);
        setIsOpen(false);
      } else if (item.type === 'stock') {
        onSelectStock(item.data);
        setIsOpen(false);
      } else if (item.type === 'quick_ticker') {
        onSelectStock({
          ticker: item.data.ticker,
          company_name: item.data.name,
          exchange: item.data.market,
          market: item.data.market,
        });
        setIsOpen(false);
      }
    },
    [onSelectWorkspace, onSelectStock]
  );

  const handleKeyDown = (e) => {
    if (!isOpen && (e.key === 'ArrowDown' || e.key === 'Enter')) {
      setIsOpen(true);
      return;
    }

    if (e.key === 'ArrowDown') {
      e.preventDefault();
      setSelectedIndex((prev) => (prev + 1) % Math.max(1, navigableItems.length));
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      setSelectedIndex((prev) => (prev - 1 + navigableItems.length) % Math.max(1, navigableItems.length));
    } else if (e.key === 'Enter') {
      e.preventDefault();
      if (navigableItems.length > 0 && navigableItems[selectedIndex]) {
        handleSelectNavigableItem(navigableItems[selectedIndex]);
      } else {
        const cleanInput = searchQuery.trim().toUpperCase();
        if (cleanInput) {
          onRunResearch(cleanInput, period, market);
          setIsOpen(false);
        }
      }
    } else if (e.key === 'Escape') {
      setIsOpen(false);
      inputRef.current?.blur();
    }
  };

  const handleFormSubmit = (e) => {
    e.preventDefault();
    const cleanInput = searchQuery.trim().toUpperCase();
    if (cleanInput) {
      onRunResearch(cleanInput, period, market);
      setIsOpen(false);
    }
  };

  return (
    <div className="relative z-40 select-none">
      {/* ── Top Bar Container ── */}
      <div className="bg-[#eef2f7] border-b border-slate-200/80 px-4 py-3 flex flex-col md:flex-row items-center justify-between gap-3 shadow-[0_4px_14px_rgba(180,192,210,0.28)]">
        {/* Left: Global Command Search Input */}
        <form onSubmit={handleFormSubmit} className="relative flex-1 w-full min-w-0">
          <div className="relative flex items-center">
            <Search className="absolute left-3.5 h-4 w-4 text-blue-600 shrink-0" />
            <input
              ref={inputRef}
              type="text"
              value={searchQuery}
              onChange={(e) => {
                setSearchQuery(e.target.value);
                setIsOpen(true);
                setSelectedIndex(0);
              }}
              onFocus={() => setIsOpen(true)}
              onKeyDown={handleKeyDown}
              placeholder="Search stocks (INFY.NS, Apple), or type /workspaces, /agents... (Ctrl+K)"
              className="input-base pl-10 pr-24 py-2 text-xs font-mono"
            />

            <div className="absolute right-2.5 flex items-center gap-1.5 pointer-events-none">
              {searching ? (
                <Spinner className="h-3.5 w-3.5 text-blue-600" />
              ) : (
                <span className="hidden sm:inline-flex items-center gap-0.5 px-1.5 py-0.5 rounded bg-white/70 border border-slate-200 text-[9px] font-mono text-slate-500">
                  <Command className="h-2.5 w-2.5" /> K
                </span>
              )}
            </div>
          </div>
        </form>

        {/* Right: Analytical Controls & Action Triggers */}
        <div className="flex items-center gap-2 shrink-0 w-full md:w-auto justify-between md:justify-end">
          {/* Market Exchange Selector */}
          <div className="flex items-center gap-1 neu-inset px-2.5 py-1.5">
            <span className="text-[10px] font-mono uppercase text-slate-500 hidden sm:inline">Exch</span>
            <select
              value={market}
              onChange={(e) => setMarket(e.target.value)}
              className="bg-transparent text-xs font-mono font-semibold text-slate-800 focus:outline-none cursor-pointer"
            >
              {MARKETS.map((m) => (
                <option key={m} value={m} className="bg-[#eef2f7] text-slate-900">
                  {m}
                </option>
              ))}
            </select>
          </div>

          {/* Timeframe Period Selector */}
          <div className="flex items-center gap-0.5 neu-inset p-1">
            {PERIODS.map((p) => (
              <button
                key={p}
                type="button"
                onClick={() => setPeriod(p)}
                className={`px-2 py-1 rounded-lg text-[10px] font-mono font-semibold transition-all ${
                  period === p
                    ? 'bg-blue-600 text-white shadow-sm'
                    : 'text-slate-600 hover:text-slate-900 hover:bg-white/60'
                }`}
              >
                {p}
              </button>
            ))}
          </div>

          {/* User Preferences Modal Trigger */}
          <button
            type="button"
            onClick={onOpenPreferences}
            className="btn-secondary p-2 rounded-xl"
            title="User Preferences & Risk Profile"
          >
            <Sliders className="h-3.5 w-3.5" />
          </button>

          {/* Execute Research Button */}
          <button
            type="button"
            onClick={() => {
              const cleanInput = searchQuery.trim().toUpperCase() || selectedStock?.ticker || activeStock?.ticker;
              if (cleanInput) {
                onRunResearch(cleanInput, period, market, selectedStock);
                setIsOpen(false);
              }
            }}
            disabled={loading}
            className="btn-primary py-2 px-3 text-xs flex items-center gap-1.5 shrink-0"
          >
            {loading ? <Spinner className="h-3.5 w-3.5" /> : <TrendingUp className="h-3.5 w-3.5" />}
            <span className="hidden sm:inline">Run Research</span>
          </button>
        </div>
      </div>

      {/* ── Omnisearch Results Dropdown ── */}
      {isOpen && (
        <div
          ref={dropdownRef}
          role="listbox"
          aria-label="Global stock and workspace search suggestions"
          className="absolute left-4 right-4 md:left-4 md:right-auto md:w-[640px] top-full mt-2 z-[9999] rounded-2xl bg-[#FFFFFF] border border-slate-200 shadow-[0_16px_38px_rgba(15,23,42,0.16),0_4px_12px_rgba(15,23,42,0.06)] text-[#1E293B] overflow-hidden max-h-[440px] overflow-y-auto"
        >
          {/* Quick Tickers & Benchmarks (When query is empty) */}
          {!searchQuery.trim() && (
            <div className="p-3.5 space-y-3 bg-[#FFFFFF]">
              <div className="px-1 text-[11px] font-mono uppercase text-[#64748B] font-semibold tracking-wider flex items-center justify-between">
                <span>Quick Benchmark Stocks</span>
                <span>↑↓ Navigate • Enter Select</span>
              </div>
              <div className="grid grid-cols-2 sm:grid-cols-3 gap-2">
                {QUICK_TICKERS.map((item, idx) => (
                  <button
                    key={item.ticker}
                    type="button"
                    onClick={() => handleSelectNavigableItem({ type: 'quick_ticker', data: item })}
                    onMouseEnter={() => setSelectedIndex(idx)}
                    className={`p-2.5 rounded-xl text-left transition-colors border ${
                      selectedIndex === idx
                        ? 'bg-blue-100 border-blue-500 shadow-sm'
                        : 'bg-[#F8FAFC] hover:bg-blue-50 border-slate-200'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-1">
                      <span className="font-mono text-xs font-bold text-[#0F172A]">{item.ticker}</span>
                      <span className="text-[10px] font-mono font-semibold px-1.5 py-0.5 rounded bg-white text-[#475569] border border-slate-200">
                        {item.market}
                      </span>
                    </div>
                    <p className="text-xs text-[#64748B] truncate mt-1">{item.name}</p>
                  </button>
                ))}
              </div>

              {/* Quick Workspaces Section */}
              <div className="pt-2.5 border-t border-slate-200">
                <div className="px-1 pb-1.5 text-[11px] font-mono uppercase text-[#64748B] font-semibold tracking-wider">
                  Platform Workspaces
                </div>
                <div className="grid grid-cols-2 sm:grid-cols-3 gap-1">
                  {workspaces.map((ws) => (
                    <button
                      key={ws.id}
                      type="button"
                      onClick={() => {
                        onSelectWorkspace(ws.id);
                        setIsOpen(false);
                      }}
                      className="flex items-center gap-2 p-2 rounded-lg text-left text-xs font-medium text-[#1E293B] hover:text-blue-800 hover:bg-blue-50 transition-colors"
                    >
                      <LayoutDashboard className="h-3.5 w-3.5 text-blue-600 shrink-0" />
                      <span className="truncate">{ws.name}</span>
                    </button>
                  ))}
                </div>
              </div>
            </div>
          )}

          {/* Loading & Error banners inside active query */}
          {searching && searchQuery.trim().length >= 2 && (
            <div className="px-4 py-3 flex items-center gap-2.5 text-xs font-medium text-[#475569] bg-[#F8FAFC] border-b border-slate-200">
              <Spinner className="h-3.5 w-3.5 text-blue-600" />
              <span>Searching live company &amp; ticker directory...</span>
            </div>
          )}

          {searchError && (
            <div className="px-4 py-3 text-xs font-medium text-red-800 bg-red-50 border-b border-red-200">
              {searchError}
            </div>
          )}

          {/* Results: Matching Workspaces */}
          {matchingWorkspaces.length > 0 && (
            <div className="border-b border-slate-200 bg-[#FFFFFF]">
              <div className="px-3.5 py-1.5 bg-[#F8FAFC] border-b border-slate-100 text-[11px] font-mono uppercase text-[#64748B] font-semibold tracking-wider">
                Workspaces ({matchingWorkspaces.length})
              </div>
              {matchingWorkspaces.map((ws, idx) => {
                const isSelected = selectedIndex === idx;
                return (
                  <button
                    key={ws.id}
                    type="button"
                    onClick={() => handleSelectNavigableItem({ type: 'workspace', data: ws })}
                    onMouseEnter={() => setSelectedIndex(idx)}
                    className={`w-full flex items-center justify-between px-3.5 py-2.5 text-xs text-left transition-colors border-b border-slate-100 last:border-b-0 ${
                      isSelected
                        ? 'bg-blue-100/90 border-l-4 border-l-blue-600'
                        : 'bg-[#FFFFFF] hover:bg-blue-50 border-l-4 border-l-transparent'
                    }`}
                  >
                    <div className="flex items-center gap-2.5">
                      <LayoutDashboard className="h-4 w-4 text-blue-600 shrink-0" />
                      <span className="font-semibold text-[#1E293B]">{ws.name}</span>
                    </div>
                    <span className="text-[11px] font-mono font-medium text-[#64748B]">Workspace</span>
                  </button>
                );
              })}
            </div>
          )}

          {/* Results: Matching Agents */}
          {matchingAgents.length > 0 && (
            <div className="border-b border-slate-200 bg-[#FFFFFF]">
              <div className="px-3.5 py-1.5 bg-[#F8FAFC] border-b border-slate-100 text-[11px] font-mono uppercase text-[#64748B] font-semibold tracking-wider">
                AI Agents ({matchingAgents.length})
              </div>
              {matchingAgents.map((ag, idx) => {
                const navIdx = matchingWorkspaces.length + idx;
                const isSelected = selectedIndex === navIdx;
                return (
                  <button
                    key={ag.id}
                    type="button"
                    onClick={() => handleSelectNavigableItem({ type: 'agent', data: ag })}
                    onMouseEnter={() => setSelectedIndex(navIdx)}
                    className={`w-full flex items-center justify-between px-3.5 py-2.5 text-xs text-left transition-colors border-b border-slate-100 last:border-b-0 ${
                      isSelected
                        ? 'bg-blue-100/90 border-l-4 border-l-blue-600'
                        : 'bg-[#FFFFFF] hover:bg-blue-50 border-l-4 border-l-transparent'
                    }`}
                  >
                    <div className="flex items-center gap-2.5 min-w-0">
                      <Cpu className="h-4 w-4 text-blue-600 shrink-0" />
                      <div className="truncate">
                        <span className="font-semibold text-[#1E293B]">{ag.name}</span>
                        <span className="text-[#64748B] ml-1.5 text-[11px] font-mono">({ag.module})</span>
                      </div>
                    </div>
                    <span
                      className={`text-[10px] font-mono uppercase px-2 py-0.5 rounded-full font-semibold border shrink-0 ${
                        ag.status === 'active'
                          ? 'bg-emerald-100 text-emerald-800 border-emerald-300'
                          : 'bg-amber-100 text-amber-900 border-amber-300'
                      }`}
                    >
                      {ag.status === 'active' ? 'Active' : 'Planned'}
                    </span>
                  </button>
                );
              })}
            </div>
          )}

          {/* Results: Matching Stocks */}
          {searchResults.length > 0 && (
            <div className="bg-[#FFFFFF]">
              <div className="px-3.5 py-2 bg-[#F8FAFC] border-b border-slate-200 text-[11px] font-mono uppercase text-[#64748B] font-semibold tracking-wider flex items-center justify-between">
                <span>Company &amp; Stock Matches ({searchResults.length})</span>
                <span>↑↓ Navigate • Enter Select</span>
              </div>
              {searchResults.map((item, idx) => {
                const navIdx = matchingWorkspaces.length + matchingAgents.length + idx;
                return (
                  <StockSuggestionRow
                    key={`${item.ticker}-${idx}`}
                    item={item}
                    isHighlighted={selectedIndex === navIdx}
                    onMouseEnter={() => setSelectedIndex(navIdx)}
                    onSelect={(chosen) => handleSelectNavigableItem({ type: 'stock', data: chosen })}
                  />
                );
              })}
            </div>
          )}

          {/* Empty state when searching and no results found */}
          {searchQuery.trim().length >= 2 &&
            !searching &&
            !searchError &&
            hasSearched &&
            matchingWorkspaces.length === 0 &&
            matchingAgents.length === 0 &&
            searchResults.length === 0 && (
              <div className="p-6 text-center bg-[#FFFFFF]">
                <p className="text-xs font-semibold text-[#1E293B]">
                  No stocks, workspaces, or agents found matching &ldquo;{searchQuery.trim()}&rdquo;.
                </p>
                <p className="mt-1.5 text-[11px] font-mono text-[#64748B]">
                  Press Enter to submit direct ticker query &ldquo;{searchQuery.trim().toUpperCase()}&rdquo;.
                </p>
              </div>
            )}
        </div>
      )}
    </div>
  );
}
