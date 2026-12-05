/**
 * chartUtils.js
 * SVG charting utility functions for Technical Analysis Agent visualizations.
 * Ensures strict handling of null/warm-up values, gap preservation, and axes scaling.
 */

/**
 * Builds an SVG path string for a line series that may contain null or NaN values.
 * Strictly breaks the path when encountering null or invalid points (does not interpolate).
 */
export function buildDiscontinuousLinePath(points) {
  if (!Array.isArray(points) || points.length === 0) return '';

  let d = '';
  let inSegment = false;

  for (let i = 0; i < points.length; i += 1) {
    const pt = points[i];
    const isValid =
      pt &&
      typeof pt.x === 'number' &&
      Number.isFinite(pt.x) &&
      typeof pt.y === 'number' &&
      Number.isFinite(pt.y) &&
      (pt.value === undefined || (pt.value !== null && Number.isFinite(pt.value)));

    if (isValid) {
      if (!inSegment) {
        d += ` M ${pt.x.toFixed(1)},${pt.y.toFixed(1)}`;
        inSegment = true;
      } else {
        d += ` L ${pt.x.toFixed(1)},${pt.y.toFixed(1)}`;
      }
    } else {
      inSegment = false;
    }
  }

  return d.trim();
}

/**
 * Builds an SVG area path down to baseline (bottomY) for valid segments.
 * Strictly creates separate closed area polygons for each contiguous segment without bridging gaps.
 */
export function buildAreaPath(points, bottomY) {
  if (!Array.isArray(points) || points.length === 0) return '';

  let d = '';
  let currentSegment = [];

  const flushSegment = (seg) => {
    if (seg.length === 0) return;
    const firstX = seg[0].x.toFixed(1);
    const lastX = seg[seg.length - 1].x.toFixed(1);
    const lineD = seg.reduce((acc, p, i) => {
      return i === 0 ? `M ${p.x.toFixed(1)},${p.y.toFixed(1)}` : `${acc} L ${p.x.toFixed(1)},${p.y.toFixed(1)}`;
    }, '');
    d += ` ${lineD} L ${lastX},${bottomY.toFixed(1)} L ${firstX},${bottomY.toFixed(1)} Z`;
  };

  for (let i = 0; i < points.length; i += 1) {
    const pt = points[i];
    const isValid =
      pt &&
      typeof pt.x === 'number' &&
      Number.isFinite(pt.x) &&
      typeof pt.y === 'number' &&
      Number.isFinite(pt.y) &&
      (pt.value === undefined || (pt.value !== null && Number.isFinite(pt.value)));

    if (isValid) {
      currentSegment.push(pt);
    } else {
      flushSegment(currentSegment);
      currentSegment = [];
    }
  }
  flushSegment(currentSegment);

  return d.trim();
}

/**
 * Computes Y-axis min, max, and span with optional percentage padding.
 */
export function computeYRange(values, paddingPct = 0.05, minSpan = 1) {
  const numeric = values.filter(
    (v) => typeof v === 'number' && Number.isFinite(v) && !Number.isNaN(v)
  );
  if (numeric.length === 0) {
    return { min: 0, max: 100, span: 100 };
  }

  let min = Math.min(...numeric);
  let max = Math.max(...numeric);

  if (min === max) {
    min -= minSpan / 2;
    max += minSpan / 2;
  }

  const rawSpan = max - min;
  const pad = rawSpan * paddingPct;
  const paddedMin = min - pad;
  const paddedMax = max + pad;

  return {
    min: paddedMin,
    max: paddedMax,
    span: Math.max(paddedMax - paddedMin, minSpan),
  };
}

/**
 * Formats a currency value with symbol and decimal precision.
 */
export function formatCurrencyValue(val, currency = 'USD', decimals = 2) {
  if (val === null || val === undefined || Number.isNaN(val) || !Number.isFinite(val)) {
    return '—';
  }
  const symbol = currency === 'INR' ? '₹' : '$';
  return `${symbol}${val.toLocaleString(undefined, {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  })}`;
}

/**
 * Formats a percentage value.
 */
export function formatPercentageValue(val, decimals = 2) {
  if (val === null || val === undefined || Number.isNaN(val) || !Number.isFinite(val)) {
    return '—';
  }
  const sign = val > 0 ? '+' : '';
  return `${sign}${val.toFixed(decimals)}%`;
}

/**
 * Formats volume numbers into compact units (K, M, B).
 */
export function formatVolumeValue(vol) {
  if (vol === null || vol === undefined || Number.isNaN(vol) || !Number.isFinite(vol)) {
    return '—';
  }
  const abs = Math.abs(vol);
  if (abs >= 1e9) return `${(vol / 1e9).toFixed(2)}B`;
  if (abs >= 1e6) return `${(vol / 1e6).toFixed(2)}M`;
  if (abs >= 1e3) return `${(vol / 1e3).toFixed(1)}K`;
  return vol.toLocaleString();
}

/**
 * Formats date string for concise chart X-axis labels.
 */
export function formatAxisDate(dateStr) {
  if (!dateStr || typeof dateStr !== 'string') return '';
  const parts = dateStr.split('-');
  if (parts.length === 3) {
    const months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
    const mIdx = parseInt(parts[1], 10) - 1;
    if (mIdx >= 0 && mIdx < 12) {
      return `${months[mIdx]} ${parts[2]}`;
    }
  }
  return dateStr;
}
