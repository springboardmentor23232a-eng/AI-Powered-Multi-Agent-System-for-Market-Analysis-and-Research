import React, { useState } from 'react';
import {
  SlidersHorizontal,
  X,
  RotateCcw,
  Check,
  BookmarkCheck,
} from 'lucide-react';

const PERIOD_OPTIONS = [
  { value: '1mo', label: '1 Month' },
  { value: '3mo', label: '3 Months' },
  { value: '6mo', label: '6 Months (Default)' },
  { value: '1y', label: '1 Year' },
  { value: '2y', label: '2 Years' },
  { value: '5y', label: '5 Years' },
  { value: 'max', label: 'Maximum' },
];

const DEFAULT_INDICATOR_CONFIG = {
  period: '6mo',
  smaWindow: 20,
  emaWindow: 20,
  rsiWindow: 14,
  macdFast: 12,
  macdSlow: 26,
  macdSignal: 9,
  volatilityWindow: 20,
};

export default function IndicatorConfigModal({
  isOpen,
  onClose,
  currentConfig = {},
  initialParams = {},
  onApply,
  onSave,
  onSavePreferences,
}) {
  const [config, setConfig] = useState(() => ({
    ...DEFAULT_INDICATOR_CONFIG,
    ...currentConfig,
    ...initialParams,
  }));

  const [errors, setErrors] = useState({});
  const [savedFeedback, setSavedFeedback] = useState(false);

  if (!isOpen) return null;

  const handleChange = (field, value) => {
    setConfig((prev) => ({ ...prev, [field]: value }));
    setErrors((prev) => ({ ...prev, [field]: null }));
    setSavedFeedback(false);
  };

  const validate = () => {
    const errs = {};
    const sma = parseInt(config.smaWindow, 10);
    const ema = parseInt(config.emaWindow, 10);
    const rsi = parseInt(config.rsiWindow, 10);
    const fast = parseInt(config.macdFast, 10);
    const slow = parseInt(config.macdSlow, 10);
    const sig = parseInt(config.macdSignal, 10);
    const vol = parseInt(config.volatilityWindow, 10);

    if (Number.isNaN(sma) || sma < 2) errs.smaWindow = 'Must be an integer >= 2';
    if (Number.isNaN(ema) || ema < 2) errs.emaWindow = 'Must be an integer >= 2';
    if (Number.isNaN(rsi) || rsi < 2) errs.rsiWindow = 'Must be an integer >= 2';
    if (Number.isNaN(fast) || fast < 2) errs.macdFast = 'Must be an integer >= 2';
    if (Number.isNaN(slow) || slow < 3) errs.macdSlow = 'Must be an integer >= 3';
    if (!Number.isNaN(fast) && !Number.isNaN(slow) && fast >= slow) {
      errs.macdSlow = `Slow EMA (${slow}) must be strictly greater than Fast EMA (${fast})`;
    }
    if (Number.isNaN(sig) || sig < 2) errs.macdSignal = 'Must be an integer >= 2';
    if (Number.isNaN(vol) || vol < 2) errs.volatilityWindow = 'Must be an integer >= 2';

    setErrors(errs);
    return Object.keys(errs).length === 0;
  };

  const handleApply = (e) => {
    if (e && e.preventDefault) e.preventDefault();
    if (!validate()) return;

    const validated = {
      period: config.period,
      smaWindow: parseInt(config.smaWindow, 10),
      emaWindow: parseInt(config.emaWindow, 10),
      rsiWindow: parseInt(config.rsiWindow, 10),
      macdFast: parseInt(config.macdFast, 10),
      macdSlow: parseInt(config.macdSlow, 10),
      macdSignal: parseInt(config.macdSignal, 10),
      volatilityWindow: parseInt(config.volatilityWindow, 10),
    };

    const cb = onApply || onSave;
    if (cb) {
      cb(validated);
    }
    onClose();
  };

  const handleReset = () => {
    setConfig(DEFAULT_INDICATOR_CONFIG);
    setErrors({});
  };

  const handleSaveAsDefault = () => {
    if (!validate()) return;
    try {
      localStorage.setItem('sai_technical_analysis_prefs', JSON.stringify(config));
      setSavedFeedback(true);
      if (onSavePreferences) {
        onSavePreferences(config);
      }
      setTimeout(() => setSavedFeedback(false), 3000);
    } catch {
      // Ignored
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/80 backdrop-blur-sm animate-fade-in">
      <div className="glass-card w-full max-w-xl p-6 border border-white/[0.1] bg-[#0c0c14] rounded-2xl shadow-2xl flex flex-col gap-5 max-h-[90vh] overflow-y-auto">
        {/* Header */}
        <div className="flex items-center justify-between pb-4 border-b border-white/[0.06]">
          <div className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-cyan-500/10 text-cyan-400 border border-cyan-500/20">
              <SlidersHorizontal className="h-4 w-4" />
            </div>
            <div>
              <h3 className="text-base font-bold text-white tracking-tight">
                Indicator Configuration
              </h3>
              <p className="text-xs text-zinc-400 font-mono">
                Adjust window sizes, periods, and parameters across Tasks 1–6
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 rounded-lg text-zinc-400 hover:text-white hover:bg-white/[0.05]"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        {/* Form Body */}
        <form onSubmit={handleApply} className="space-y-4">
          {/* Analysis Period */}
          <div>
            <label className="block text-xs font-mono font-semibold text-zinc-300 uppercase tracking-wider mb-1.5">
              Historical Analysis Period
            </label>
            <select
              value={config.period}
              onChange={(e) => handleChange('period', e.target.value)}
              className="w-full px-3 py-2 text-xs font-mono bg-black/50 border border-white/[0.1] rounded-xl text-white focus:outline-none focus:border-cyan-400"
            >
              {PERIOD_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value} className="bg-zinc-900 text-white">
                  {opt.label}
                </option>
              ))}
            </select>
          </div>

          {/* Grid of Indicator Windows */}
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 pt-2 border-t border-white/[0.06]">
            {/* SMA Window */}
            <div>
              <label className="block text-xs font-mono text-zinc-300 mb-1">
                SMA Window <span className="text-zinc-500">(sessions, min 2)</span>
              </label>
              <input
                type="number"
                min="2"
                max="500"
                value={config.smaWindow}
                onChange={(e) => handleChange('smaWindow', e.target.value)}
                className={`w-full px-3 py-2 text-xs font-mono bg-black/50 border rounded-xl text-white focus:outline-none ${
                  errors.smaWindow ? 'border-rose-500 focus:border-rose-400' : 'border-white/[0.1] focus:border-cyan-400'
                }`}
              />
              {errors.smaWindow && <p className="text-[10px] text-rose-400 font-mono mt-1">{errors.smaWindow}</p>}
            </div>

            {/* EMA Window */}
            <div>
              <label className="block text-xs font-mono text-zinc-300 mb-1">
                EMA Window <span className="text-zinc-500">(sessions, min 2)</span>
              </label>
              <input
                type="number"
                min="2"
                max="500"
                value={config.emaWindow}
                onChange={(e) => handleChange('emaWindow', e.target.value)}
                className={`w-full px-3 py-2 text-xs font-mono bg-black/50 border rounded-xl text-white focus:outline-none ${
                  errors.emaWindow ? 'border-rose-500 focus:border-rose-400' : 'border-white/[0.1] focus:border-cyan-400'
                }`}
              />
              {errors.emaWindow && <p className="text-[10px] text-rose-400 font-mono mt-1">{errors.emaWindow}</p>}
            </div>

            {/* RSI Window */}
            <div>
              <label className="block text-xs font-mono text-zinc-300 mb-1">
                RSI Period <span className="text-zinc-500">(sessions, min 2)</span>
              </label>
              <input
                type="number"
                min="2"
                max="100"
                value={config.rsiWindow}
                onChange={(e) => handleChange('rsiWindow', e.target.value)}
                className={`w-full px-3 py-2 text-xs font-mono bg-black/50 border rounded-xl text-white focus:outline-none ${
                  errors.rsiWindow ? 'border-rose-500 focus:border-rose-400' : 'border-white/[0.1] focus:border-cyan-400'
                }`}
              />
              {errors.rsiWindow && <p className="text-[10px] text-rose-400 font-mono mt-1">{errors.rsiWindow}</p>}
            </div>

            {/* Historical Volatility Window */}
            <div>
              <label className="block text-xs font-mono text-zinc-300 mb-1">
                Volatility Rolling Window <span className="text-zinc-500">(days, min 2)</span>
              </label>
              <input
                type="number"
                min="2"
                max="252"
                value={config.volatilityWindow}
                onChange={(e) => handleChange('volatilityWindow', e.target.value)}
                className={`w-full px-3 py-2 text-xs font-mono bg-black/50 border rounded-xl text-white focus:outline-none ${
                  errors.volatilityWindow ? 'border-rose-500 focus:border-rose-400' : 'border-white/[0.1] focus:border-cyan-400'
                }`}
              />
              {errors.volatilityWindow && <p className="text-[10px] text-rose-400 font-mono mt-1">{errors.volatilityWindow}</p>}
            </div>
          </div>

          {/* MACD Parameters Group */}
          <div className="pt-3 border-t border-white/[0.06]">
            <span className="block text-xs font-mono font-semibold text-zinc-300 uppercase tracking-wider mb-2">
              MACD Oscillator Parameters
            </span>
            <div className="grid grid-cols-3 gap-3">
              <div>
                <label className="block text-[11px] font-mono text-zinc-400 mb-1">Fast EMA</label>
                <input
                  type="number"
                  min="2"
                  value={config.macdFast}
                  onChange={(e) => handleChange('macdFast', e.target.value)}
                  className={`w-full px-2.5 py-1.5 text-xs font-mono bg-black/50 border rounded-lg text-white focus:outline-none ${
                    errors.macdFast ? 'border-rose-500' : 'border-white/[0.1] focus:border-cyan-400'
                  }`}
                />
                {errors.macdFast && <p className="text-[9px] text-rose-400 font-mono mt-0.5">{errors.macdFast}</p>}
              </div>

              <div>
                <label className="block text-[11px] font-mono text-zinc-400 mb-1">Slow EMA</label>
                <input
                  type="number"
                  min="3"
                  value={config.macdSlow}
                  onChange={(e) => handleChange('macdSlow', e.target.value)}
                  className={`w-full px-2.5 py-1.5 text-xs font-mono bg-black/50 border rounded-lg text-white focus:outline-none ${
                    errors.macdSlow ? 'border-rose-500' : 'border-white/[0.1] focus:border-cyan-400'
                  }`}
                />
                {errors.macdSlow && <p className="text-[9px] text-rose-400 font-mono mt-0.5">{errors.macdSlow}</p>}
              </div>

              <div>
                <label className="block text-[11px] font-mono text-zinc-400 mb-1">Signal EMA</label>
                <input
                  type="number"
                  min="2"
                  value={config.macdSignal}
                  onChange={(e) => handleChange('macdSignal', e.target.value)}
                  className={`w-full px-2.5 py-1.5 text-xs font-mono bg-black/50 border rounded-lg text-white focus:outline-none ${
                    errors.macdSignal ? 'border-rose-500' : 'border-white/[0.1] focus:border-cyan-400'
                  }`}
                />
                {errors.macdSignal && <p className="text-[9px] text-rose-400 font-mono mt-0.5">{errors.macdSignal}</p>}
              </div>
            </div>
          </div>

          {/* Actions & Defaults */}
          <div className="pt-4 border-t border-white/[0.06] flex flex-col sm:flex-row items-center justify-between gap-3">
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={handleReset}
                className="flex items-center gap-1.5 px-3 py-1.5 text-xs font-mono text-zinc-400 hover:text-white rounded-xl hover:bg-white/[0.05] transition-colors"
              >
                <RotateCcw className="h-3.5 w-3.5" />
                <span>Reset Defaults</span>
              </button>

              <button
                type="button"
                onClick={handleSaveAsDefault}
                className="flex items-center gap-1.5 px-3 py-1.5 text-xs font-mono text-zinc-300 hover:text-white rounded-xl border border-white/[0.08] hover:bg-white/[0.05] transition-colors"
                title="Save preferences to browser storage"
              >
                {savedFeedback ? <BookmarkCheck className="h-3.5 w-3.5 text-emerald-400" /> : <Check className="h-3.5 w-3.5" />}
                <span>{savedFeedback ? 'Saved!' : 'Save as Default'}</span>
              </button>
            </div>

            <div className="flex items-center gap-2 w-full sm:w-auto">
              <button
                type="button"
                onClick={onClose}
                className="btn-secondary py-2 px-4 text-xs font-mono w-1/2 sm:w-auto"
              >
                Cancel
              </button>
              <button
                type="submit"
                className="btn-primary py-2 px-4 text-xs font-mono bg-cyan-500 hover:bg-cyan-400 text-black font-semibold rounded-xl w-1/2 sm:w-auto"
              >
                Apply Parameters
              </button>
            </div>
          </div>
        </form>
      </div>
    </div>
  );
}
