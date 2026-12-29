import React, { useEffect, useState } from 'react';
import {
  AlertCircle,
  ArrowLeft,
  CheckCircle2,
  ChevronDown,
  Eye,
  EyeOff,
  Loader2,
  Phone,
} from 'lucide-react';
import FinCrewLogo from './FinCrewLogo';
import { api, buildApiUrl } from '../api/client';
import { COUNTRY_CODES } from '../constants/avatars';

export default function LoginForm({
  onSwitchToRegister,
  onLoginSuccess,
  initialNotice = '',
  onClearInitialNotice,
}) {
  const [loginMode, setLoginMode] = useState('email'); // 'email' | 'phone' | 'forgot_password'
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);

  // Forgot-password new password fields
  const [newPassword, setNewPassword] = useState('');
  const [confirmNewPassword, setConfirmNewPassword] = useState('');
  const [showNewPassword, setShowNewPassword] = useState(false);
  const [showConfirmNewPassword, setShowConfirmNewPassword] = useState(false);

  // OTP state shared cleanly per mode
  const [countryCode, setCountryCode] = useState('+91');
  const [phoneNumber, setPhoneNumber] = useState('');
  const [otpStep, setOtpStep] = useState('enter_target'); // 'enter_target' | 'enter_otp'
  const [otpCode, setOtpCode] = useState('');
  const [maskedTarget, setMaskedTarget] = useState('');
  const [cooldownSec, setCooldownSec] = useState(0);
  const [unregisteredContact, setUnregisteredContact] = useState(false);

  const [loading, setLoading] = useState(false);
  const [errorMessage, setErrorMessage] = useState('');
  const [successMessage, setSuccessMessage] = useState(initialNotice || '');
  const [otpStatus, setOtpStatus] = useState(null);

  useEffect(() => {
    if (initialNotice) {
      setSuccessMessage(initialNotice);
      setEmail('');
      setPassword('');
    }
  }, [initialNotice]);

  const selectedCountry =
    COUNTRY_CODES.find((c) => c.code === countryCode) || COUNTRY_CODES[0];

  useEffect(() => {
    let active = true;
    const loadOtpStatus = async () => {
      try {
        const data = await api.getOtpStatus();
        if (active) setOtpStatus(data);
      } catch {
        if (active) setOtpStatus(null);
      }
    };
    loadOtpStatus();
    return () => {
      active = false;
    };
  }, []);

  const emailOtpConfigured = otpStatus?.email?.configured === true;
  const smsOtpConfigured = otpStatus?.sms?.configured === true;

  useEffect(() => {
    if (cooldownSec <= 0) return undefined;
    const t = setInterval(() => {
      setCooldownSec((prev) => Math.max(0, prev - 1));
    }, 1000);
    return () => clearInterval(t);
  }, [cooldownSec]);

  const switchMode = (mode) => {
    setLoginMode(mode);
    setOtpStep('enter_target');
    setOtpCode('');
    setMaskedTarget('');
    setCooldownSec(0);
    setErrorMessage('');
    setSuccessMessage('');
    if (onClearInitialNotice) onClearInitialNotice();
    setUnregisteredContact(false);
    setNewPassword('');
    setConfirmNewPassword('');
    setShowNewPassword(false);
    setShowConfirmNewPassword(false);
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setErrorMessage('');
    setSuccessMessage('');
    setUnregisteredContact(false);

    if (!email.trim()) {
      setErrorMessage('Please enter your email address.');
      return;
    }
    if (!password) {
      setErrorMessage('Please enter your password.');
      return;
    }

    setLoading(true);
    try {
      const response = await fetch(buildApiUrl('/api/auth/login'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          email: email.trim().toLowerCase(),
          password,
        }),
      });

      const data = await response.json().catch(() => ({}));

      if (!response.ok) {
        let errorDetail =
          response.status >= 500
            ? `Backend server error (HTTP ${response.status}). Please verify FinCrew backend and database status.`
            : 'Invalid email or password.';
        if (typeof data.detail === 'string') {
          errorDetail = data.detail;
        } else if (Array.isArray(data.detail)) {
          errorDetail = data.detail.map((err) => err.msg || err.message).join(', ');
        }
        setErrorMessage(errorDetail);
        return;
      }

      if (onLoginSuccess) {
        onLoginSuccess(data.access_token, data.user);
      }
    } catch {
      setErrorMessage('Network connection error. Is the FinCrew backend running?');
    } finally {
      setLoading(false);
    }
  };

  const handleSendPhoneOtp = async (e) => {
    if (e) e.preventDefault();
    setErrorMessage('');
    setUnregisteredContact(false);

    if (!phoneNumber.trim()) {
      setErrorMessage('Please enter your registered mobile number.');
      return;
    }

    setLoading(true);
    try {
      const res = await api.sendPhoneLoginOtp(countryCode, phoneNumber.trim());
      setMaskedTarget(res.masked_phone || `${countryCode}${phoneNumber.trim()}`);
      setCooldownSec(res.resend_cooldown_seconds || 60);
      setOtpStep('enter_otp');
      setOtpCode('');
    } catch (err) {
      if (err.status === 404) {
        setUnregisteredContact(true);
      }
      setErrorMessage(err.message || 'Unable to send OTP to this phone number.');
    } finally {
      setLoading(false);
    }
  };

  const handleVerifyPhoneOtp = async (e) => {
    e.preventDefault();
    setErrorMessage('');

    if (!/^\d{6}$/.test(otpCode.trim())) {
      setErrorMessage('Please enter the 6-digit OTP code.');
      return;
    }

    setLoading(true);
    try {
      const data = await api.verifyPhoneLoginOtp(
        countryCode,
        phoneNumber.trim(),
        otpCode.trim()
      );
      if (onLoginSuccess) {
        onLoginSuccess(data.access_token, data.user);
      }
    } catch (err) {
      setErrorMessage(err.message || 'Invalid or expired verification code.');
    } finally {
      setLoading(false);
    }
  };

  const handleSendPasswordResetOtp = async (e) => {
    if (e) e.preventDefault();
    setErrorMessage('');
    setSuccessMessage('');
    setUnregisteredContact(false);

    const cleanedEmail = email.trim().toLowerCase();
    if (!cleanedEmail || !cleanedEmail.includes('@')) {
      setErrorMessage('Please enter your registered email address.');
      return;
    }

    setLoading(true);
    try {
      const res = await api.sendPasswordResetOtp(cleanedEmail);
      setMaskedTarget(res.masked_email || cleanedEmail);
      setCooldownSec(res.resend_cooldown_seconds || 60);
      setOtpStep('enter_otp');
      setOtpCode('');
    } catch (err) {
      if (err.status === 404) {
        setUnregisteredContact(true);
      }
      setErrorMessage(err.message || 'Unable to send password reset code.');
    } finally {
      setLoading(false);
    }
  };

  const handleConfirmPasswordReset = async (e) => {
    e.preventDefault();
    setErrorMessage('');
    setSuccessMessage('');

    if (!/^\d{6}$/.test(otpCode.trim())) {
      setErrorMessage('Please enter the 6-digit verification code.');
      return;
    }
    if (newPassword.length < 8) {
      setErrorMessage('New password must be at least 8 characters long.');
      return;
    }
    if (newPassword !== confirmNewPassword) {
      setErrorMessage('Passwords do not match.');
      return;
    }

    setLoading(true);
    try {
      const res = await api.confirmPasswordReset({
        email,
        otp: otpCode,
        newPassword,
        confirmPassword: confirmNewPassword,
      });
      switchMode('email');
      setPassword('');
      setSuccessMessage(
        res?.message || 'Your password has been updated. Please log in with your new password.'
      );
    } catch (err) {
      setErrorMessage(err.message || 'Unable to reset password.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="w-full flex flex-col items-center">
      {/* FinCrew Logo Badge & Wordmark */}
      <div className="mb-4 sm:mb-5">
        <FinCrewLogo size="md" />
      </div>

      {/* Heading */}
      <h1 className="text-[26px] sm:text-[32px] leading-tight font-extrabold text-[#111827] text-center mb-5 sm:mb-6 tracking-tight whitespace-nowrap">
        {loginMode === 'phone'
          ? 'Phone Sign In'
          : loginMode === 'forgot_password'
          ? 'Reset password'
          : 'Welcome back'}
      </h1>

      {/* Success Banner */}
      {successMessage && (
        <div className="w-full mb-4 p-3 rounded-2xl bg-[#f4fce8] border border-[#9bd946]/60 flex items-start gap-2.5 text-xs text-[#1f4631] animate-fadeIn">
          <CheckCircle2 className="w-4 h-4 text-[#1f4631] shrink-0 mt-0.5" />
          <span>{successMessage}</span>
        </div>
      )}

      {/* Error Banner */}
      {errorMessage && (
        <div className="w-full mb-4 p-3 rounded-2xl bg-red-50 border border-red-200 flex flex-col gap-2 text-xs text-red-700 animate-fadeIn">
          <div className="flex items-start gap-2.5">
            <AlertCircle className="w-4 h-4 text-red-500 shrink-0 mt-0.5" />
            <span>{errorMessage}</span>
          </div>
          {unregisteredContact && onSwitchToRegister && (
            <button
              type="button"
              onClick={onSwitchToRegister}
              className="self-start ml-6 font-bold text-[#1f4631] underline cursor-pointer"
            >
              Create a FinCrew account →
            </button>
          )}
        </div>
      )}

      {loginMode === 'email' && (
        <>
          <form onSubmit={handleSubmit} className="w-full space-y-3.5" noValidate>
            <div>
              <label htmlFor="login-email" className="sr-only">Email address</label>
              <input
                id="login-email"
                type="email"
                placeholder="Email address"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                disabled={loading}
                className="w-full h-11 sm:h-12 px-5 rounded-full border border-gray-200/90 bg-white text-[15px] text-[#111827] placeholder-gray-400 focus:outline-none focus:border-[#9bd946] focus:ring-2 focus:ring-[#9bd946]/25 transition-all shadow-sm disabled:opacity-50"
                required
              />
            </div>

            <div className="space-y-1.5">
              <div className="relative">
                <label htmlFor="login-password" className="sr-only">Password</label>
                <input
                  id="login-password"
                  type={showPassword ? 'text' : 'password'}
                  placeholder="Password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  disabled={loading}
                  className="w-full h-11 sm:h-12 pl-5 pr-12 rounded-full border border-gray-200/90 bg-white text-[15px] text-[#111827] placeholder-gray-400 focus:outline-none focus:border-[#9bd946] focus:ring-2 focus:ring-[#9bd946]/25 transition-all shadow-sm disabled:opacity-50"
                  required
                />
                <button
                  type="button"
                  onClick={() => setShowPassword(!showPassword)}
                  className="absolute right-4 top-1/2 -translate-y-1/2 text-gray-400 hover:text-gray-600 transition p-1 cursor-pointer"
                  tabIndex={-1}
                  aria-label={showPassword ? 'Hide password' : 'Show password'}
                >
                  {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                </button>
              </div>

              {emailOtpConfigured && (
                <div className="flex justify-end px-1">
                  <button
                    type="button"
                    onClick={() => switchMode('forgot_password')}
                    className="text-xs font-semibold text-[#1f4631] hover:text-[#111827] hover:underline underline-offset-2 transition cursor-pointer"
                  >
                    Forgot password?
                  </button>
                </div>
              )}
            </div>

            <div className="pt-1">
              <button
                type="submit"
                disabled={loading}
                className="w-full h-11 sm:h-12 rounded-full bg-[#9bd946] hover:bg-[#8ec93b] active:scale-[0.99] font-bold text-[#111827] text-[15px] sm:text-[16px] transition-all shadow-md shadow-[#9bd946]/30 flex items-center justify-center gap-2 cursor-pointer disabled:opacity-70 disabled:cursor-not-allowed"
              >
                {loading ? (
                  <>
                    <Loader2 className="w-4 h-4 animate-spin text-[#111827]" />
                    <span>Signing in...</span>
                  </>
                ) : (
                  <span>Log in</span>
                )}
              </button>
            </div>
          </form>

          {smsOtpConfigured && (
            <>
              <div className="w-full my-4 flex items-center gap-3">
                <div className="h-px flex-1 bg-gray-200" />
                <span className="text-[11px] font-bold uppercase tracking-wider text-gray-400">or</span>
                <div className="h-px flex-1 bg-gray-200" />
              </div>

              <div className="w-full">
                <button
                  type="button"
                  onClick={() => switchMode('phone')}
                  className="w-full h-11 sm:h-12 rounded-full border border-gray-200 bg-white hover:bg-gray-50 text-[#111827] font-bold text-sm flex items-center justify-center gap-2 shadow-xs transition cursor-pointer"
                >
                  <Phone className="w-4 h-4 text-[#1f4631]" />
                  <span>Continue with Phone Number</span>
                </button>
              </div>
            </>
          )}
        </>
      )}

      {loginMode === 'forgot_password' && (
        <div className="w-full space-y-4">
          {otpStep === 'enter_target' ? (
            <form onSubmit={handleSendPasswordResetOtp} className="w-full space-y-3.5" noValidate>
              <p className="text-xs text-gray-500 text-center">
                Enter your registered email address and we will send a 6-digit verification code to reset your password.
              </p>
              <div>
                <label htmlFor="forgot-password-email" className="sr-only">Email address</label>
                <input
                  id="forgot-password-email"
                  type="email"
                  placeholder="Registered email address"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  disabled={loading}
                  className="w-full h-11 sm:h-12 px-5 rounded-full border border-gray-200/90 bg-white text-[15px] text-[#111827] placeholder-gray-400 focus:outline-none focus:border-[#9bd946] focus:ring-2 focus:ring-[#9bd946]/25 shadow-sm disabled:opacity-50"
                  required
                />
              </div>
              <button
                type="submit"
                disabled={loading}
                className="w-full h-11 sm:h-12 rounded-full bg-[#9bd946] hover:bg-[#8ec93b] active:scale-[0.99] font-bold text-[#111827] text-[15px] transition-all shadow-md shadow-[#9bd946]/30 flex items-center justify-center gap-2 cursor-pointer disabled:opacity-70"
              >
                {loading ? (
                  <>
                    <Loader2 className="w-4 h-4 animate-spin text-[#111827]" />
                    <span>Sending code...</span>
                  </>
                ) : (
                  <span>Send Reset Code</span>
                )}
              </button>
            </form>
          ) : (
            <form onSubmit={handleConfirmPasswordReset} className="w-full space-y-3.5" noValidate>
              <div className="text-xs text-gray-600 text-center">
                Enter the 6-digit verification code sent to{' '}
                <strong className="text-[#111827]">{maskedTarget}</strong>
              </div>
              <input
                id="forgot-password-otp"
                type="text"
                inputMode="numeric"
                maxLength={6}
                placeholder="Enter 6-digit OTP"
                value={otpCode}
                onChange={(e) => setOtpCode(e.target.value.replace(/\D/g, '').slice(0, 6))}
                disabled={loading}
                className="w-full h-11 sm:h-12 px-5 rounded-full border border-gray-200/90 bg-white text-center font-mono font-bold tracking-[0.25em] text-[16px] text-[#111827] placeholder-gray-400 placeholder:tracking-normal focus:outline-none focus:border-[#9bd946] focus:ring-2 focus:ring-[#9bd946]/25 shadow-sm"
                required
              />

              <div className="relative">
                <label htmlFor="forgot-new-password" className="sr-only">New password</label>
                <input
                  id="forgot-new-password"
                  type={showNewPassword ? 'text' : 'password'}
                  placeholder="New password"
                  value={newPassword}
                  onChange={(e) => setNewPassword(e.target.value)}
                  disabled={loading}
                  className="w-full h-11 sm:h-12 pl-5 pr-12 rounded-full border border-gray-200/90 bg-white text-[15px] text-[#111827] placeholder-gray-400 focus:outline-none focus:border-[#9bd946] focus:ring-2 focus:ring-[#9bd946]/25 transition-all shadow-sm disabled:opacity-50"
                  required
                />
                <button
                  type="button"
                  onClick={() => setShowNewPassword(!showNewPassword)}
                  className="absolute right-4 top-1/2 -translate-y-1/2 text-gray-400 hover:text-gray-600 transition p-1 cursor-pointer"
                  tabIndex={-1}
                  aria-label={showNewPassword ? 'Hide password' : 'Show password'}
                >
                  {showNewPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                </button>
              </div>

              <div className="relative">
                <label htmlFor="forgot-confirm-password" className="sr-only">Confirm new password</label>
                <input
                  id="forgot-confirm-password"
                  type={showConfirmNewPassword ? 'text' : 'password'}
                  placeholder="Confirm new password"
                  value={confirmNewPassword}
                  onChange={(e) => setConfirmNewPassword(e.target.value)}
                  disabled={loading}
                  className="w-full h-11 sm:h-12 pl-5 pr-12 rounded-full border border-gray-200/90 bg-white text-[15px] text-[#111827] placeholder-gray-400 focus:outline-none focus:border-[#9bd946] focus:ring-2 focus:ring-[#9bd946]/25 transition-all shadow-sm disabled:opacity-50"
                  required
                />
                <button
                  type="button"
                  onClick={() => setShowConfirmNewPassword(!showConfirmNewPassword)}
                  className="absolute right-4 top-1/2 -translate-y-1/2 text-gray-400 hover:text-gray-600 transition p-1 cursor-pointer"
                  tabIndex={-1}
                  aria-label={showConfirmNewPassword ? 'Hide password' : 'Show password'}
                >
                  {showConfirmNewPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                </button>
              </div>

              <button
                type="submit"
                disabled={loading || otpCode.length !== 6}
                className="w-full h-11 sm:h-12 rounded-full bg-[#9bd946] hover:bg-[#8ec93b] font-bold text-[#111827] text-[15px] transition-all shadow-md shadow-[#9bd946]/30 flex items-center justify-center gap-2 cursor-pointer disabled:opacity-70"
              >
                {loading ? (
                  <>
                    <Loader2 className="w-4 h-4 animate-spin text-[#111827]" />
                    <span>Updating password...</span>
                  </>
                ) : (
                  <span>Update password</span>
                )}
              </button>

              <div className="flex items-center justify-between text-xs px-1">
                <button
                  type="button"
                  onClick={() => {
                    setOtpStep('enter_target');
                    setOtpCode('');
                    setErrorMessage('');
                  }}
                  className="text-gray-500 hover:text-[#111827] font-semibold cursor-pointer"
                >
                  Change email
                </button>
                <button
                  type="button"
                  onClick={() => handleSendPasswordResetOtp()}
                  disabled={loading || cooldownSec > 0}
                  className="font-bold text-[#1f4631] hover:underline disabled:opacity-40 cursor-pointer"
                >
                  {cooldownSec > 0 ? `Resend in ${cooldownSec}s` : 'Resend OTP'}
                </button>
              </div>
            </form>
          )}

          <button
            type="button"
            onClick={() => switchMode('email')}
            className="w-full py-2 text-xs font-bold text-[#4b5563] hover:text-[#111827] flex items-center justify-center gap-1.5 cursor-pointer"
          >
            <ArrowLeft className="w-3.5 h-3.5" />
            <span>Back to Email &amp; Password Login</span>
          </button>
        </div>
      )}

      {loginMode === 'phone' && (
        <div className="w-full space-y-4">
          {otpStep === 'enter_target' ? (
            <form onSubmit={handleSendPhoneOtp} className="w-full space-y-4" noValidate>
              <div className="flex items-stretch gap-2">
                <div className="relative h-11 sm:h-12 shrink-0 rounded-full border border-gray-200/90 bg-white shadow-sm focus-within:border-[#9bd946] focus-within:ring-2 focus-within:ring-[#9bd946]/25 transition-all">
                  <div className="h-full pl-4 pr-3.5 flex items-center justify-center gap-2 pointer-events-none select-none">
                    <span className="text-[13px] font-bold text-[#111827] whitespace-nowrap">
                      {selectedCountry.shortLabel}
                    </span>
                    <ChevronDown className="w-3.5 h-3.5 text-gray-500 shrink-0" />
                  </div>
                  <select
                    aria-label="Country code"
                    value={countryCode}
                    onChange={(e) => setCountryCode(e.target.value)}
                    disabled={loading}
                    className="appearance-none absolute inset-0 w-full h-full opacity-0 cursor-pointer disabled:cursor-not-allowed"
                  >
                    {COUNTRY_CODES.map((c) => (
                      <option key={c.code} value={c.code}>
                        {c.label}
                      </option>
                    ))}
                  </select>
                </div>

                <input
                  id="login-phone"
                  type="tel"
                  placeholder="Mobile number"
                  value={phoneNumber}
                  onChange={(e) => setPhoneNumber(e.target.value)}
                  disabled={loading}
                  className="flex-1 min-w-0 h-11 sm:h-12 px-4 sm:px-5 rounded-full border border-gray-200/90 bg-white text-[15px] text-[#111827] placeholder-gray-400 focus:outline-none focus:border-[#9bd946] focus:ring-2 focus:ring-[#9bd946]/25 transition-all shadow-sm disabled:opacity-50"
                  required
                />
              </div>

              <button
                type="submit"
                disabled={loading}
                className="w-full h-11 sm:h-12 rounded-full bg-[#9bd946] hover:bg-[#8ec93b] active:scale-[0.99] font-bold text-[#111827] text-[15px] transition-all shadow-md shadow-[#9bd946]/30 flex items-center justify-center gap-2 cursor-pointer disabled:opacity-70"
              >
                {loading ? (
                  <>
                    <Loader2 className="w-4 h-4 animate-spin text-[#111827]" />
                    <span>Sending OTP...</span>
                  </>
                ) : (
                  <span>Continue</span>
                )}
              </button>
            </form>
          ) : (
            <form onSubmit={handleVerifyPhoneOtp} className="w-full space-y-3.5" noValidate>
              <div className="text-xs text-gray-600 text-center">
                Enter the 6-digit verification code sent to{' '}
                <strong className="text-[#111827]">{maskedTarget}</strong>
              </div>
              <input
                id="login-phone-otp"
                type="text"
                inputMode="numeric"
                maxLength={6}
                placeholder="Enter 6-digit OTP"
                value={otpCode}
                onChange={(e) => setOtpCode(e.target.value.replace(/\D/g, '').slice(0, 6))}
                disabled={loading}
                className="w-full h-11 sm:h-12 px-5 rounded-full border border-gray-200/90 bg-white text-center font-mono font-bold tracking-[0.25em] text-[16px] text-[#111827] placeholder-gray-400 placeholder:tracking-normal focus:outline-none focus:border-[#9bd946] focus:ring-2 focus:ring-[#9bd946]/25 shadow-sm"
                required
              />
              <button
                type="submit"
                disabled={loading || otpCode.length !== 6}
                className="w-full h-11 sm:h-12 rounded-full bg-[#9bd946] hover:bg-[#8ec93b] font-bold text-[#111827] text-[15px] transition-all shadow-md shadow-[#9bd946]/30 flex items-center justify-center gap-2 cursor-pointer disabled:opacity-70"
              >
                {loading ? (
                  <>
                    <Loader2 className="w-4 h-4 animate-spin text-[#111827]" />
                    <span>Verifying...</span>
                  </>
                ) : (
                  <span>Verify &amp; Log in</span>
                )}
              </button>

              <div className="flex items-center justify-between text-xs px-1">
                <button
                  type="button"
                  onClick={() => {
                    setOtpStep('enter_target');
                    setOtpCode('');
                    setErrorMessage('');
                  }}
                  className="text-gray-500 hover:text-[#111827] font-semibold cursor-pointer"
                >
                  Change number
                </button>
                <button
                  type="button"
                  onClick={() => handleSendPhoneOtp()}
                  disabled={loading || cooldownSec > 0}
                  className="font-bold text-[#1f4631] hover:underline disabled:opacity-40 cursor-pointer"
                >
                  {cooldownSec > 0 ? `Resend in ${cooldownSec}s` : 'Resend OTP'}
                </button>
              </div>
            </form>
          )}

          <button
            type="button"
            onClick={() => switchMode('email')}
            className="w-full py-2 text-xs font-bold text-[#4b5563] hover:text-[#111827] flex items-center justify-center gap-1.5 cursor-pointer"
          >
            <ArrowLeft className="w-3.5 h-3.5" />
            <span>Back to Email &amp; Password Login</span>
          </button>
        </div>
      )}

      {/* Navigation Link to Registration */}
      <div className="mt-5 sm:mt-6 text-center text-sm text-[#4b5563] whitespace-nowrap">
        Don&apos;t have an account?{' '}
        <button
          type="button"
          onClick={onSwitchToRegister}
          className="font-bold text-[#1f4631] hover:text-[#9bd946] transition underline-offset-2 hover:underline cursor-pointer ml-0.5"
        >
          Create account
        </button>
      </div>
    </div>
  );
}
