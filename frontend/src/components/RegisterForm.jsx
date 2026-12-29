import React, { useEffect, useState } from 'react';
import {
  AlertCircle,
  ArrowLeft,
  CheckCircle2,
  ChevronDown,
  Eye,
  EyeOff,
  Loader2,
  Mail,
  Phone,
} from 'lucide-react';
import FinCrewLogo from './FinCrewLogo';
import { api } from '../api/client';
import { COUNTRY_CODES } from '../constants/avatars';

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

export default function RegisterForm({ onSwitchToLogin, onRegisterSuccess }) {
  const [step, setStep] = useState('form'); // 'form' | 'verify_otp'

  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [countryCode, setCountryCode] = useState('+91');
  const [phoneNumber, setPhoneNumber] = useState('');
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [showConfirmPassword, setShowConfirmPassword] = useState(false);

  // OTP Verification state
  const [channels, setChannels] = useState([]); // ['email'] | ['sms'] | ['email', 'sms']
  const [maskedEmail, setMaskedEmail] = useState('');
  const [maskedPhone, setMaskedPhone] = useState('');
  const [emailOtp, setEmailOtp] = useState('');
  const [phoneOtp, setPhoneOtp] = useState('');
  const [cooldownSec, setCooldownSec] = useState(0);

  const [loading, setLoading] = useState(false);
  const [fieldErrors, setFieldErrors] = useState({});
  const [errorMessage, setErrorMessage] = useState('');
  const [successMessage, setSuccessMessage] = useState('');
  const [otpStatus, setOtpStatus] = useState(null);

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

  const validateForm = (useSms = smsOtpConfigured) => {
    const errs = {};
    const trimmedName = fullName.trim();
    const trimmedEmail = email.trim();
    const cleanedPhone = useSms ? phoneNumber.replace(/[\s\-()]/g, '').trim() : '';

    if (trimmedName.length < 2) {
      errs.fullName = 'Full name must be at least 2 characters.';
    }

    if (!useSms) {
      if (!trimmedEmail) {
        errs.email = 'Please enter your email address.';
      } else if (!EMAIL_RE.test(trimmedEmail)) {
        errs.email = 'Please enter a valid email address.';
      }
    } else {
      if (!trimmedEmail && !cleanedPhone) {
        errs.contact = 'Provide an email address, a mobile phone number, or both.';
      }
      if (trimmedEmail && !EMAIL_RE.test(trimmedEmail)) {
        errs.email = 'Please enter a valid email address.';
      }
      if (cleanedPhone) {
        if (cleanedPhone.startsWith('+')) {
          if (!/^\+[1-9]\d{6,14}$/.test(cleanedPhone)) {
            errs.phoneNumber = 'Enter a valid international phone number (e.g. +919876543210).';
          }
        } else if (!/^\d{6,14}$/.test(cleanedPhone.replace(/^0+/, ''))) {
          errs.phoneNumber = 'Mobile number must be 6 to 14 digits.';
        }
      }
    }

    if (password.length < 8) {
      errs.password = 'Password must be at least 8 characters long.';
    } else if (!/[A-Z]/.test(password)) {
      errs.password = 'Include at least one uppercase letter.';
    } else if (!/[a-z]/.test(password)) {
      errs.password = 'Include at least one lowercase letter.';
    } else if (!/[0-9]/.test(password)) {
      errs.password = 'Include at least one number.';
    } else if (!/[!@#$%^&*(),.?":{}|<>]/.test(password)) {
      errs.password = 'Include at least one special character.';
    }

    if (!confirmPassword || password !== confirmPassword) {
      errs.confirmPassword = 'Passwords do not match.';
    }

    setFieldErrors(errs);
    return Object.keys(errs).length === 0;
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setErrorMessage('');
    setSuccessMessage('');

    const statusSnapshot =
      otpStatus ??
      (await api
        .getOtpStatus()
        .catch(() => ({ email: { configured: false }, sms: { configured: false } })));
    const emailEnabled = statusSnapshot?.email?.configured === true;
    const smsEnabled = statusSnapshot?.sms?.configured === true;

    if (!validateForm(smsEnabled)) return;

    setLoading(true);
    try {
      // Standard secure Email + Password registration when OTP providers are disabled
      if (!emailEnabled && !(smsEnabled && phoneNumber.trim())) {
        await api.register({
          fullName,
          email,
          password,
          confirmPassword,
        });
        if (onRegisterSuccess) {
          onRegisterSuccess();
        }
        return;
      }

      const data = await api.initiateRegistration({
        fullName,
        email,
        countryCode,
        phoneNumber: smsEnabled ? phoneNumber : '',
        password,
        confirmPassword,
      });

      setChannels(data.verification_channels || []);
      setMaskedEmail(data.masked_email || '');
      setMaskedPhone(data.masked_phone || '');
      setCooldownSec(data.resend_cooldown_seconds || 60);
      setEmailOtp('');
      setPhoneOtp('');
      setStep('verify_otp');
      setSuccessMessage('Verification code sent. Complete OTP verification to activate your account.');
    } catch (err) {
      setErrorMessage(err.message || 'Registration failed. Please check your details.');
    } finally {
      setLoading(false);
    }
  };

  const handleVerifyOtp = async (e) => {
    e.preventDefault();
    setErrorMessage('');
    setSuccessMessage('');

    if (channels.includes('email') && !/^\d{6}$/.test(emailOtp.trim())) {
      setErrorMessage('Please enter the 6-digit verification code sent to your email.');
      return;
    }
    if (channels.includes('sms') && !/^\d{6}$/.test(phoneOtp.trim())) {
      setErrorMessage('Please enter the 6-digit verification code sent to your phone.');
      return;
    }

    setLoading(true);
    try {
      await api.verifyRegistrationOtp({
        email,
        countryCode,
        phoneNumber,
        emailOtp,
        phoneOtp,
      });
      if (onRegisterSuccess) {
        onRegisterSuccess();
      }
    } catch (err) {
      setErrorMessage(err.message || 'Verification failed. Check your code and try again.');
    } finally {
      setLoading(false);
    }
  };

  const handleResendOtp = async () => {
    if (cooldownSec > 0 || loading) return;
    setErrorMessage('');
    setSuccessMessage('');
    setLoading(true);
    try {
      const res = await api.resendRegistrationOtp({
        email,
        countryCode,
        phoneNumber,
      });
      setCooldownSec(res.resend_cooldown_seconds || 60);
      setSuccessMessage('A fresh verification code has been dispatched.');
    } catch (err) {
      setErrorMessage(err.message || 'Unable to resend verification code.');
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

      <h1 className="text-[26px] sm:text-[32px] leading-tight font-extrabold text-[#111827] text-center mb-5 tracking-tight">
        {step === 'verify_otp' ? 'Verify account' : 'Create account'}
      </h1>

      {step === 'verify_otp' && (
        <p className="text-xs sm:text-[13px] text-gray-500 text-center -mt-2 mb-4 max-w-[300px] leading-relaxed">
          Enter the verification code(s) below to activate your FinCrew account.
        </p>
      )}

      {/* Error Banner */}
      {errorMessage && (
        <div className="w-full mb-4 p-3 rounded-2xl bg-red-50 border border-red-200 flex items-start gap-2.5 text-xs text-red-700 animate-fadeIn">
          <AlertCircle className="w-4 h-4 text-red-500 shrink-0 mt-0.5" />
          <span>{errorMessage}</span>
        </div>
      )}

      {/* Success Banner */}
      {successMessage && (
        <div className="w-full mb-4 p-3 rounded-2xl bg-green-50 border border-green-200 flex items-start gap-2 text-xs text-green-700 font-medium animate-fadeIn">
          <CheckCircle2 className="w-4 h-4 text-green-600 shrink-0 mt-0.5" />
          <span>{successMessage}</span>
        </div>
      )}

      {step === 'form' ? (
        <form onSubmit={handleSubmit} className="w-full space-y-3" noValidate>
          {/* Full Name */}
          <div>
            <label htmlFor="reg-fullname" className="sr-only">Full name</label>
            <input
              id="reg-fullname"
              type="text"
              placeholder="Full name"
              value={fullName}
              onChange={(e) => {
                setFullName(e.target.value);
                if (fieldErrors.fullName) setFieldErrors((p) => ({ ...p, fullName: '' }));
              }}
              disabled={loading}
              className={`w-full h-11 sm:h-12 px-5 rounded-full border ${
                fieldErrors.fullName ? 'border-red-300' : 'border-gray-200/90'
              } bg-white text-[15px] text-[#111827] placeholder-gray-400 focus:outline-none focus:border-[#9bd946] focus:ring-2 focus:ring-[#9bd946]/25 transition-all shadow-sm disabled:opacity-50`}
            />
            {fieldErrors.fullName && (
              <p className="text-[11px] text-red-600 font-medium mt-1 pl-4">{fieldErrors.fullName}</p>
            )}
          </div>

          {/* Email Address */}
          <div>
            <label htmlFor="reg-email" className="sr-only">Email address</label>
            <input
              id="reg-email"
              type="email"
              placeholder={smsOtpConfigured ? 'Email address (optional if phone added)' : 'Email address'}
              value={email}
              onChange={(e) => {
                setEmail(e.target.value);
                if (fieldErrors.email || fieldErrors.contact) {
                  setFieldErrors((p) => ({ ...p, email: '', contact: '' }));
                }
              }}
              disabled={loading}
              className={`w-full h-11 sm:h-12 px-5 rounded-full border ${
                fieldErrors.email || fieldErrors.contact ? 'border-red-300' : 'border-gray-200/90'
              } bg-white text-[14px] sm:text-[15px] text-[#111827] placeholder-gray-400 focus:outline-none focus:border-[#9bd946] focus:ring-2 focus:ring-[#9bd946]/25 transition-all shadow-sm disabled:opacity-50`}
              required={!smsOtpConfigured}
            />
            {fieldErrors.email && (
              <p className="text-[11px] text-red-600 font-medium mt-1 pl-4">{fieldErrors.email}</p>
            )}
          </div>

          {/* Mobile Number with Country Code (shown only when SMS OTP provider is enabled) */}
          {smsOtpConfigured && (
            <div>
              <div className="flex items-stretch gap-2">
                <div className="relative h-11 sm:h-12 shrink-0 rounded-full border border-gray-200/90 bg-white shadow-sm focus-within:border-[#9bd946] focus-within:ring-2 focus-within:ring-[#9bd946]/25 transition-all">
                  <div className="h-full pl-4 pr-3.5 flex items-center justify-center gap-2 pointer-events-none select-none">
                    <span className="text-[13px] font-bold text-[#111827] whitespace-nowrap">
                      {selectedCountry.shortLabel}
                    </span>
                    <ChevronDown className="w-3.5 h-3.5 text-gray-500 shrink-0" />
                  </div>
                  <select
                    aria-label="Registration country code"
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
                  id="reg-phone"
                  type="tel"
                  placeholder="Mobile number (optional)"
                  value={phoneNumber}
                  onChange={(e) => {
                    setPhoneNumber(e.target.value);
                    if (fieldErrors.phoneNumber || fieldErrors.contact) {
                      setFieldErrors((p) => ({ ...p, phoneNumber: '', contact: '' }));
                    }
                  }}
                  disabled={loading}
                  className={`flex-1 min-w-0 h-11 sm:h-12 px-4 sm:px-5 rounded-full border ${
                    fieldErrors.phoneNumber || fieldErrors.contact ? 'border-red-300' : 'border-gray-200/90'
                  } bg-white text-[14px] sm:text-[15px] text-[#111827] placeholder-gray-400 focus:outline-none focus:border-[#9bd946] focus:ring-2 focus:ring-[#9bd946]/25 transition-all shadow-sm disabled:opacity-50`}
                />
              </div>
              {(fieldErrors.phoneNumber || fieldErrors.contact) && (
                <p className="text-[11px] text-red-600 font-medium mt-1 pl-4">
                  {fieldErrors.phoneNumber || fieldErrors.contact}
                </p>
              )}
            </div>
          )}

          {/* Password */}
          <div>
            <div className="relative">
              <label htmlFor="reg-password" className="sr-only">Password</label>
              <input
                id="reg-password"
                type={showPassword ? 'text' : 'password'}
                placeholder="Password"
                value={password}
                onChange={(e) => {
                  setPassword(e.target.value);
                  if (fieldErrors.password) setFieldErrors((p) => ({ ...p, password: '' }));
                }}
                disabled={loading}
                className={`w-full h-11 sm:h-12 pl-5 pr-12 rounded-full border ${
                  fieldErrors.password ? 'border-red-300' : 'border-gray-200/90'
                } bg-white text-[15px] text-[#111827] placeholder-gray-400 focus:outline-none focus:border-[#9bd946] focus:ring-2 focus:ring-[#9bd946]/25 transition-all shadow-sm disabled:opacity-50`}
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
            {fieldErrors.password && (
              <p className="text-[11px] text-red-600 font-medium mt-1 pl-4">{fieldErrors.password}</p>
            )}
          </div>

          {/* Confirm Password */}
          <div>
            <div className="relative">
              <label htmlFor="reg-confirm" className="sr-only">Confirm password</label>
              <input
                id="reg-confirm"
                type={showConfirmPassword ? 'text' : 'password'}
                placeholder="Confirm password"
                value={confirmPassword}
                onChange={(e) => {
                  setConfirmPassword(e.target.value);
                  if (fieldErrors.confirmPassword) {
                    setFieldErrors((p) => ({ ...p, confirmPassword: '' }));
                  }
                }}
                disabled={loading}
                className={`w-full h-11 sm:h-12 pl-5 pr-12 rounded-full border ${
                  fieldErrors.confirmPassword ? 'border-red-300' : 'border-gray-200/90'
                } bg-white text-[15px] text-[#111827] placeholder-gray-400 focus:outline-none focus:border-[#9bd946] focus:ring-2 focus:ring-[#9bd946]/25 transition-all shadow-sm disabled:opacity-50`}
              />
              <button
                type="button"
                onClick={() => setShowConfirmPassword(!showConfirmPassword)}
                className="absolute right-4 top-1/2 -translate-y-1/2 text-gray-400 hover:text-gray-600 transition p-1 cursor-pointer"
                tabIndex={-1}
                aria-label={showConfirmPassword ? 'Hide password' : 'Show password'}
              >
                {showConfirmPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
              </button>
            </div>
            {fieldErrors.confirmPassword && (
              <p className="text-[11px] text-red-600 font-medium mt-1 pl-4">
                {fieldErrors.confirmPassword}
              </p>
            )}
          </div>

          <div className="pt-2">
            <button
              type="submit"
              disabled={loading}
              className="w-full h-11 sm:h-12 rounded-full bg-[#9bd946] hover:bg-[#8ec93b] active:scale-[0.99] font-bold text-[#111827] text-[15px] sm:text-[16px] transition-all shadow-md shadow-[#9bd946]/30 flex items-center justify-center gap-2 cursor-pointer disabled:opacity-70 disabled:cursor-not-allowed"
            >
              {loading ? (
                <>
                  <Loader2 className="w-4 h-4 animate-spin text-[#111827]" />
                  <span>{emailOtpConfigured || smsOtpConfigured ? 'Sending verification code...' : 'Creating account...'}</span>
                </>
              ) : (
                <span>Create account</span>
              )}
            </button>
          </div>
        </form>
      ) : (
        <form onSubmit={handleVerifyOtp} className="w-full space-y-4" noValidate>
          {channels.includes('email') && (
            <div className="space-y-1.5">
              <div className="flex items-center gap-1.5 text-xs font-bold text-[#111827] pl-2">
                <Mail className="w-3.5 h-3.5 text-[#1f4631]" />
                <span>Email OTP sent to {maskedEmail}</span>
              </div>
              <input
                id="reg-email-otp"
                type="text"
                inputMode="numeric"
                maxLength={6}
                placeholder="Enter 6-digit email OTP"
                value={emailOtp}
                onChange={(e) => setEmailOtp(e.target.value.replace(/\D/g, '').slice(0, 6))}
                disabled={loading}
                className="w-full h-11 sm:h-12 px-5 rounded-full border border-gray-200/90 bg-white text-center font-mono font-bold tracking-[0.25em] text-[16px] text-[#111827] placeholder-gray-400 placeholder:tracking-normal focus:outline-none focus:border-[#9bd946] focus:ring-2 focus:ring-[#9bd946]/25 shadow-sm"
              />
            </div>
          )}

          {channels.includes('sms') && (
            <div className="space-y-1.5">
              <div className="flex items-center gap-1.5 text-xs font-bold text-[#111827] pl-2">
                <Phone className="w-3.5 h-3.5 text-[#1f4631]" />
                <span>SMS OTP sent to {maskedPhone}</span>
              </div>
              <input
                id="reg-phone-otp"
                type="text"
                inputMode="numeric"
                maxLength={6}
                placeholder="Enter 6-digit SMS OTP"
                value={phoneOtp}
                onChange={(e) => setPhoneOtp(e.target.value.replace(/\D/g, '').slice(0, 6))}
                disabled={loading}
                className="w-full h-11 sm:h-12 px-5 rounded-full border border-gray-200/90 bg-white text-center font-mono font-bold tracking-[0.25em] text-[16px] text-[#111827] placeholder-gray-400 placeholder:tracking-normal focus:outline-none focus:border-[#9bd946] focus:ring-2 focus:ring-[#9bd946]/25 shadow-sm"
              />
            </div>
          )}

          <button
            type="submit"
            disabled={loading}
            className="w-full h-11 sm:h-12 rounded-full bg-[#9bd946] hover:bg-[#8ec93b] active:scale-[0.99] font-bold text-[#111827] text-[15px] transition-all shadow-md shadow-[#9bd946]/30 flex items-center justify-center gap-2 cursor-pointer disabled:opacity-70"
          >
            {loading ? (
              <>
                <Loader2 className="w-4 h-4 animate-spin text-[#111827]" />
                <span>Verifying &amp; activating...</span>
              </>
            ) : (
              <span>Verify &amp; Activate Account</span>
            )}
          </button>

          <div className="flex items-center justify-between text-xs px-1 pt-1">
            <button
              type="button"
              onClick={() => {
                setStep('form');
                setErrorMessage('');
                setSuccessMessage('');
              }}
              className="text-gray-500 hover:text-[#111827] font-semibold flex items-center gap-1 cursor-pointer"
            >
              <ArrowLeft className="w-3.5 h-3.5" />
              <span>Edit details</span>
            </button>
            <button
              type="button"
              onClick={handleResendOtp}
              disabled={loading || cooldownSec > 0}
              className="font-bold text-[#1f4631] hover:underline disabled:opacity-40 cursor-pointer"
            >
              {cooldownSec > 0 ? `Resend in ${cooldownSec}s` : 'Resend OTP'}
            </button>
          </div>
        </form>
      )}

      {/* Navigation Link to Login */}
      <div className="mt-5 sm:mt-6 text-center text-sm text-[#4b5563]">
        Have an account?{' '}
        <button
          type="button"
          onClick={onSwitchToLogin}
          className="font-bold text-[#1f4631] hover:text-[#9bd946] transition underline-offset-2 hover:underline cursor-pointer ml-0.5"
        >
          Log in
        </button>
      </div>
    </div>
  );
}
