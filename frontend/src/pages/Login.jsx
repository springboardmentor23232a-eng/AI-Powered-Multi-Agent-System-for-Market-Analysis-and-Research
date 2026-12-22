import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { GoogleLogin } from "@react-oauth/google";
import API from "../services/api";
import "./Login.css";

function Login() {
  const navigate = useNavigate();

  const [formData, setFormData] = useState({
    email: "",
    password: "",
  });

  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  function handleChange(event) {
    const { name, value } = event.target;

    setFormData((previousData) => ({
      ...previousData,
      [name]: value,
    }));

    setError("");
  }

  async function handleSubmit(event) {
    event.preventDefault();
    setError("");

    try {
      setLoading(true);

      const response = await API.post("/auth/login", formData);

      sessionStorage.setItem("access_token", response.data.access_token);

      navigate("/dashboard");
    } catch (err) {
      const detail = err.response?.data?.detail;

      setError(
        typeof detail === "string"
          ? detail
          : "Login failed. Please check your email and password.",
      );
    } finally {
      setLoading(false);
    }
  }

  async function handleGoogleSuccess(credentialResponse) {
    if (!credentialResponse.credential) {
      setError("Google authentication failed. Please try again.");
      return;
    }

    try {
      setError("");
      setLoading(true);

      const response = await API.post("/auth/google", {
        credential: credentialResponse.credential,
      });

      sessionStorage.setItem("access_token", response.data.access_token);

      navigate("/dashboard");
    } catch (err) {
      const detail = err.response?.data?.detail;

      setError(
        typeof detail === "string"
          ? detail
          : "Google login failed. Please try again.",
      );
    } finally {
      setLoading(false);
    }
  }

  function handleGoogleError() {
    setError("Google authentication failed. Please try again.");
  }

  function handleAppleLogin() {
    setError(
      "Sign in with Apple is coming soon. Please use Google or email login for now.",
    );
  }

  return (
    <div className="login-page">
      {/* LEFT BRANDING SECTION */}
      <section className="login-brand-panel">
        <Link to="/" className="login-brand">
          <span className="brand-icon">M</span>

          <span>
            MarketMind<span className="brand-highlight"> AI</span>
          </span>
        </Link>

        <div className="login-brand-content">
          <span className="login-brand-eyebrow">
            YOUR INTELLIGENT MARKET COMPANION
          </span>

          <h1>
            Understand markets.
            <span> Discover opportunities.</span>
          </h1>

          <p>
            Bring stock research, financial analysis, market news and AI-powered
            predictions together in one intelligent investment research
            platform.
          </p>

          <div className="login-brand-features">
            <div className="login-brand-feature">
              <span className="feature-check">✓</span>
              Advanced technical analysis
            </div>

            <div className="login-brand-feature">
              <span className="feature-check">✓</span>
              AI-powered financial research
            </div>

            <div className="login-brand-feature">
              <span className="feature-check">✓</span>
              Intelligent news and sentiment analysis
            </div>
          </div>
        </div>

        <div className="login-brand-bottom">
          <span className="brand-status-dot"></span>
          Powered by Artificial Intelligence
        </div>

        <div className="login-decoration login-decoration-one"></div>
        <div className="login-decoration login-decoration-two"></div>
      </section>

      {/* RIGHT LOGIN SECTION */}
      <section className="login-form-panel">
        <div className="login-form-wrapper">
          {/* MOBILE BRAND */}
          <div className="login-mobile-brand">
            <span className="brand-icon">M</span>

            <span>
              MarketMind<span className="brand-highlight"> AI</span>
            </span>
          </div>

          {/* HEADING */}
          <div className="login-heading">
            <span className="login-form-eyebrow">WELCOME BACK</span>

            <h2>Sign in to your account</h2>

            <p>Continue your financial research journey with MarketMind AI.</p>
          </div>

          {/* SOCIAL LOGIN */}
          <div className="login-social-section">
            <div className="login-google-wrapper">
              <GoogleLogin
                onSuccess={handleGoogleSuccess}
                onError={handleGoogleError}
                theme="filled_black"
                shape="rectangular"
                size="large"
                text="continue_with"
                width="100%"
              />
            </div>

            <button
              type="button"
              className="login-apple-button"
              onClick={handleAppleLogin}
              disabled={loading}
            >
              <span className="login-apple-icon">●</span>
              Continue with Apple
              <span className="apple-coming-soon">Soon</span>
            </button>
          </div>

          {/* DIVIDER */}
          <div className="login-divider">
            <span>OR CONTINUE WITH EMAIL</span>
          </div>

          {/* LOGIN FORM */}
          <form onSubmit={handleSubmit} className="login-form">
            {/* EMAIL */}
            <div className="login-input-group">
              <label htmlFor="login-email">Email Address</label>

              <input
                id="login-email"
                type="email"
                name="email"
                placeholder="Enter your email address"
                value={formData.email}
                onChange={handleChange}
                autoComplete="email"
                required
              />
            </div>

            {/* PASSWORD */}
            <div className="login-input-group">
              <label htmlFor="login-password">Password</label>

              <div className="login-password-wrapper">
                <input
                  id="login-password"
                  type={showPassword ? "text" : "password"}
                  name="password"
                  placeholder="Enter your password"
                  value={formData.password}
                  onChange={handleChange}
                  autoComplete="current-password"
                  required
                />

                <button
                  type="button"
                  className="login-password-toggle"
                  onClick={() => setShowPassword(!showPassword)}
                  aria-label={showPassword ? "Hide password" : "Show password"}
                >
                  {showPassword ? "HIDE" : "SHOW"}
                </button>
              </div>
            </div>

            {/* ERROR MESSAGE */}
            {error && (
              <div className="login-alert" role="alert">
                <span>!</span>
                {error}
              </div>
            )}

            {/* SUBMIT BUTTON */}
            <button
              type="submit"
              className="login-submit-button"
              disabled={loading}
            >
              {loading ? (
                <>
                  <span className="login-spinner"></span>
                  Signing in...
                </>
              ) : (
                <>
                  Sign In
                  <span className="login-button-arrow">→</span>
                </>
              )}
            </button>
          </form>

          {/* REGISTER LINK */}
          <div className="login-register-link">
            Don't have an account?
            <Link to="/register"> Create Account</Link>
          </div>

          {/* FOOTER */}
          <div className="login-legal">
            MarketMind AI provides AI-powered market research and analytical
            insights. Predictions are not guaranteed investment outcomes.
          </div>
        </div>
      </section>
    </div>
  );
}

export default Login;
