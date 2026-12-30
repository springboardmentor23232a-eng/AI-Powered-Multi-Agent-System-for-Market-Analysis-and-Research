import { describe, expect, it } from 'vitest';
import {
  coerceMarket,
  coercePeriod,
  MARKET_OPTIONS,
  PERIOD_OPTIONS,
} from './index';

describe('coerceMarket', () => {
  it('passes through valid market values', () => {
    expect(coerceMarket('NASDAQ')).toBe('NASDAQ');
    expect(coerceMarket('NYSE')).toBe('NYSE');
    expect(coerceMarket('NSE')).toBe('NSE');
    expect(coerceMarket('BSE')).toBe('BSE');
    expect(coerceMarket('US')).toBe('US');
  });

  it('coerces unsupported or malformed values to the fallback', () => {
    expect(coerceMarket('LSE')).toBe('US');
    expect(coerceMarket('')).toBe('US');
    expect(coerceMarket(null)).toBe('US');
  });

  it('honours a custom fallback', () => {
    expect(coerceMarket('bogus', 'NASDAQ')).toBe('NASDAQ');
  });
});

describe('coercePeriod', () => {
  it('passes through valid period values', () => {
    for (const period of ['1mo', '3mo', '6mo', '1y', '2y', '5y'] as const) {
      expect(coercePeriod(period)).toBe(period);
    }
  });

  it('coerces unsupported values to the fallback', () => {
    expect(coercePeriod('7y')).toBe('1y');
    expect(coercePeriod('')).toBe('1y');
    expect(coercePeriod(undefined)).toBe('1y');
  });

  it('honours a custom fallback', () => {
    expect(coercePeriod('nope', '6mo')).toBe('6mo');
  });
});

describe('option constants', () => {
  it('exposes all required markets including Indian exchanges NSE and BSE', () => {
    expect(MARKET_OPTIONS).toContain('NSE');
    expect(MARKET_OPTIONS).toContain('BSE');
    expect(MARKET_OPTIONS).toContain('NYSE');
    expect(MARKET_OPTIONS).toContain('NASDAQ');
  });

  it('exposes the required analysis periods', () => {
    expect(PERIOD_OPTIONS).toContain('1mo');
    expect(PERIOD_OPTIONS).toContain('5y');
    expect(PERIOD_OPTIONS.length).toBeGreaterThanOrEqual(5);
  });
});
