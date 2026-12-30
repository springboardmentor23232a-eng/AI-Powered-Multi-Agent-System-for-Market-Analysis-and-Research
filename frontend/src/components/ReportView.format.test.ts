import '@testing-library/jest-dom/vitest';
import { describe, expect, it } from 'vitest';
import { formatSnapshotValue } from './ReportView';

describe('formatSnapshotValue metric unit labelling', () => {
  it('renders ratio ROE as an explicit percentage (142.26% for 1.4226)', () => {
    expect(formatSnapshotValue('roe', 1.4226)).toBe('142.26%');
  });

  it('renders profit margin ratios as percentages', () => {
    expect(formatSnapshotValue('profit_margin', 0.2513)).toBe('25.13%');
  });

  it('renders pre-computed percentage fields with a percent sign', () => {
    expect(formatSnapshotValue('roe_pct', 142.26)).toBe('142.26%');
    expect(formatSnapshotValue('profit_margin_pct', 25.13)).toBe('25.13%');
    expect(formatSnapshotValue('historical_volatility_pct', 25.52)).toBe('25.52%');
  });

  it('renders multiples with an x unit', () => {
    expect(formatSnapshotValue('pe_ratio', 38.2405)).toBe('38.24x');
    expect(formatSnapshotValue('pb_ratio', 44.5221)).toBe('44.52x');
    expect(formatSnapshotValue('debt_to_equity', 1.4512)).toBe('1.45x');
  });

  it('renders liquidity volume with a shares unit', () => {
    expect(formatSnapshotValue('avg_volume_20d', 52432100)).toBe('52,432,100 shares');
  });

  it('renders the risk score on its 0-100 scale', () => {
    expect(formatSnapshotValue('rule_based_risk_score', 30)).toBe('30 / 100');
  });

  it('labels unavailable values explicitly', () => {
    expect(formatSnapshotValue('roe', null)).toBe('Unavailable');
    expect(formatSnapshotValue('pe_ratio', undefined)).toBe('Unavailable');
  });
});
