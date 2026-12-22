import { useState } from "react";
import { Link } from "react-router-dom";
import API from "../services/api";
import "./Register.css";

function Register() {
  const [formData, setFormData] = useState({
    full_name: "",
    email: "",
    password: "",
    confirm_password: "",
  });

  const [showPassword, setShowPassword] = useState(false);
  const [showConfirmPassword, setShowConfirmPassword] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  function handleChange(event) {
    const { name, value } = event.target;

    setFormData((previousData) => ({
      ...previousData,
      [name]: value,
    }));

    setError("");
    setMessage("");
  }

  async function handleSubmit(event) {
    event.preventDefault();

    setError("");
    setMessage("");

    if (formData.password !== formData.confirm_password) {
      setError("Your passwords do not match.");
      return;
    }

    if (formData.password.length < 8) {
      setError("Password must contain at least 8 characters.");
      return;
    }

    try {
      setLoading(true);

      const response = await API.post("/auth/register", {
        full_name: formData.full_name.trim(),
        email: formData.email.trim(),
        password: formData.password,
        confirm_password: formData.confirm_password,
      });

      setMessage(
        response.data?.message || "Your account has been created successfully!",
      );

      setFormData({
        full_name: "",
        email: "",
        password: "",
        confirm_password: "",
      });

      setShowPassword(false);
      setShowConfirmPassword(false);
    } catch (err) {
      console.error("Registration Error:", err);

      const detail = err.response?.data?.detail;

      if (typeof detail === "string") {
        setError(detail);
      } else if (Array.isArray(detail)) {
        setError(detail.map((item) => item.msg || "Invalid input").join(", "));
      } else if (err.response) {
        setError("Registration failed. Please check your details.");
      } else if (err.request) {
        setError(
          "Cannot connect to the server. Please check whether the backend is running.",
        );
      } else {
        setError("An unexpected error occurred.");
      }
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="register-page">
      <section className="register-brand-panel">
        <Link to="/" className="register-brand">
          <span className="brand-icon">M</span>
          <span>
            MarketMind<span className="brand-highlight"> AI</span>
          </span>
        </Link>

        <div className="brand-content">
          <span className="brand-eyebrow">INTELLIGENCE MEETS INVESTING</span>

          <h1>
            Make smarter
            <span> investment decisions.</span>
          </h1>

          <p>
            Discover market opportunities, analyze financial data, and explore
            AI-powered stock research — all in one place.
          </p>

          <div className="brand-features">
            <div className="brand-feature">
              <span className="feature-check">✓</span>
              AI-powered stock research
            </div>

            <div className="brand-feature">
              <span className="feature-check">✓</span>
              Intelligent market insights
            </div>

            <div className="brand-feature">
              <span className="feature-check">✓</span>
              Advanced stock predictions
            </div>
          </div>
        </div>

        <div className="brand-bottom">
          <span className="brand-status-dot"></span>
          AI-Powered Financial Intelligence
        </div>

        <div className="brand-decoration decoration-one"></div>
        <div className="brand-decoration decoration-two"></div>
      </section>

      <section className="register-form-panel">
        <div className="register-form-wrapper">
          <div className="register-mobile-brand">
            <span className="brand-icon">M</span>
            <span>
              MarketMind<span className="brand-highlight"> AI</span>
            </span>
          </div>

          <div className="register-heading">
            <span className="form-eyebrow">GET STARTED</span>

            <h2>Create your account</h2>

            <p>
              Join MarketMind AI and take your stock research experience to the
              next level.
            </p>
          </div>

          <form onSubmit={handleSubmit} className="register-form">
            <div className="register-input-group">
              <label htmlFor="full_name">Full Name</label>

              <input
                id="full_name"
                type="text"
                name="full_name"
                placeholder="Enter your full name"
                value={formData.full_name}
                onChange={handleChange}
                autoComplete="name"
                maxLength={100}
                required
              />
            </div>

            <div className="register-input-group">
              <label htmlFor="email">Email Address</label>

              <input
                id="email"
                type="email"
                name="email"
                placeholder="Enter your email address"
                value={formData.email}
                onChange={handleChange}
                autoComplete="email"
                required
              />
            </div>

            <div className="register-input-group">
              <label htmlFor="password">Password</label>

              <div className="password-input-wrapper">
                <input
                  id="password"
                  type={showPassword ? "text" : "password"}
                  name="password"
                  placeholder="Create a password"
                  value={formData.password}
                  onChange={handleChange}
                  autoComplete="new-password"
                  minLength={8}
                  maxLength={72}
                  required
                />

                <button
                  type="button"
                  className="password-toggle"
                  onClick={() => setShowPassword(!showPassword)}
                  aria-label={showPassword ? "Hide password" : "Show password"}
                >
                  {showPassword ? "HIDE" : "SHOW"}
                </button>
              </div>

              <span className="input-hint">Use at least 8 characters.</span>
            </div>

            <div className="register-input-group">
              <label htmlFor="confirm_password">Confirm Password</label>

              <div className="password-input-wrapper">
                <input
                  id="confirm_password"
                  type={showConfirmPassword ? "text" : "password"}
                  name="confirm_password"
                  placeholder="Confirm your password"
                  value={formData.confirm_password}
                  onChange={handleChange}
                  autoComplete="new-password"
                  maxLength={72}
                  required
                />

                <button
                  type="button"
                  className="password-toggle"
                  onClick={() => setShowConfirmPassword(!showConfirmPassword)}
                  aria-label={
                    showConfirmPassword
                      ? "Hide confirm password"
                      : "Show confirm password"
                  }
                >
                  {showConfirmPassword ? "HIDE" : "SHOW"}
                </button>
              </div>
            </div>

            {error && (
              <div className="register-alert register-error" role="alert">
                <span>!</span>
                {error}
              </div>
            )}

            {message && (
              <div className="register-alert register-success" role="status">
                <span>✓</span>
                {message}
              </div>
            )}

            <button
              type="submit"
              className="register-submit-button"
              disabled={loading}
            >
              {loading ? (
                <>
                  <span className="register-spinner"></span>
                  Creating Account...
                </>
              ) : (
                <>
                  Create Account
                  <span className="button-arrow">→</span>
                </>
              )}
            </button>
          </form>

          <div className="register-login-link">
            Already have an account?
            <Link to="/login"> Sign in</Link>
          </div>

          <div className="register-legal">
            By creating an account, you agree to use MarketMind AI responsibly.
            Market research and predictions are informational, not guaranteed
            investment outcomes.
          </div>
        </div>
      </section>
    </div>
  );
}

export default Register;
