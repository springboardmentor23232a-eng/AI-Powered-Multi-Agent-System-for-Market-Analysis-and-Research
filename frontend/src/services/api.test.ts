import { describe, expect, it } from 'vitest';
import axios from 'axios';
import { extractErrorMessage, TOKEN_STORAGE_KEY } from './api';

describe('extractErrorMessage', () => {
  it('returns the backend detail string from an Axios error response', () => {
    const response = {
      data: { detail: 'Invalid email or password.' },
      status: 401,
      statusText: 'Unauthorized',
      headers: {},
      config: {} as never,
    };
    const err = new axios.AxiosError(
      'Request failed with status code 401',
      undefined,
      undefined,
      undefined,
      response as never
    );
    expect(axios.isAxiosError(err)).toBe(true);
    expect(extractErrorMessage(err)).toBe('Invalid email or password.');
  });

  it('falls back to the Axios network message when no detail is present', () => {
    const err = new axios.AxiosError('Network Error', undefined, undefined, undefined, undefined);
    expect(axios.isAxiosError(err)).toBe(true);
    expect(extractErrorMessage(err)).toBe('Network Error');
  });

  it('returns the message of a plain Error instance', () => {
    expect(extractErrorMessage(new Error('boom'))).toBe('boom');
  });

  it('returns the caller-provided fallback for unknown throwables', () => {
    expect(extractErrorMessage('not an error', 'Fallback message.')).toBe('Fallback message.');
    expect(extractErrorMessage({}, 'Fallback message.')).toBe('Fallback message.');
  });
});

describe('TOKEN_STORAGE_KEY', () => {
  it('uses the expected localStorage key for the JWT', () => {
    expect(TOKEN_STORAGE_KEY).toBe('stock_analyst_jwt_token');
  });
});
