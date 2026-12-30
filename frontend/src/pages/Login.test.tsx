import '@testing-library/jest-dom/vitest';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import axios from 'axios';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import React from 'react';
import { MemoryRouter } from 'react-router-dom';

// Mock the network-facing surface of the shared API module.  extractErrorMessage
// stays real so the login error-handling path is exercised exactly as in production.
vi.mock('../services/api', async (importOriginal) => {
  const actual = await importOriginal<typeof import('../services/api')>();
  return {
    ...actual,
    authApi: {
      login: vi.fn(),
      register: vi.fn(),
      me: vi.fn().mockResolvedValue(null),
    },
  };
});

import { authApi, TOKEN_STORAGE_KEY } from '../services/api';
import { AuthProvider } from '../context/AuthContext';
import { Login } from './Login';

function renderLogin() {
  return render(
    <AuthProvider>
      <MemoryRouter>
        <Login />
      </MemoryRouter>
    </AuthProvider>
  );
}

beforeEach(() => {
  localStorage.removeItem(TOKEN_STORAGE_KEY);
});

afterEach(() => {
  vi.restoreAllMocks();
});

describe('Login screen', () => {
  it('renders the authentication form with email, password, and submit controls', () => {
    renderLogin();

    expect(screen.getByText('Multi-Agent Stock Analyst')).toBeInTheDocument();
    expect(screen.getByText('Email Address')).toBeInTheDocument();
    expect(screen.getByText('Password')).toBeInTheDocument();
    expect(screen.getByPlaceholderText('analyst@example.com')).toBeInTheDocument();
    expect(screen.getByPlaceholderText('••••••••')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Sign In/i })).toBeEnabled();
    // No error banner is shown before submission.
    expect(screen.queryByText(/Invalid email or password/i)).toBeNull();
  });

  it('shows the backend error detail when login fails and re-enables the button', async () => {
    const loginSpy = vi.spyOn(authApi, 'login');
    const response = {
      data: { detail: 'Invalid email or password.' },
      status: 401,
      statusText: 'Unauthorized',
      headers: {},
      config: {} as never,
    };
    loginSpy.mockRejectedValueOnce(
      new axios.AxiosError(
        'Request failed with status code 401',
        undefined,
        undefined,
        undefined,
        response as never
      )
    );

    renderLogin();

    const emailInput = screen.getByPlaceholderText('analyst@example.com');
    const passwordInput = screen.getByPlaceholderText('••••••••');
    fireEvent.change(emailInput, { target: { value: 'analyst@example.com' } });
    fireEvent.change(passwordInput, { target: { value: 'WrongPassword1!' } });
    fireEvent.submit(screen.getByRole('button', { name: /Sign In/i }).closest('form')!);

    await waitFor(() => {
      expect(screen.getByText('Invalid email or password.')).toBeInTheDocument();
    });

    await waitFor(() => {
      expect(screen.getByRole('button', { name: /Sign In/i })).toBeEnabled();
    });

    expect(loginSpy).toHaveBeenCalledTimes(1);
    expect(loginSpy).toHaveBeenCalledWith('analyst@example.com', 'WrongPassword1!');
  });
});
