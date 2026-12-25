import { BarChart3 } from "lucide-react";
import { useState } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import { ErrorMessage } from "../components/ui.jsx";
import { useAuth } from "../context/AuthContext.jsx";
import { errorMessage } from "../services/api.js";

export function AuthShell({ title, children, footer }) {
  return (
    <div className="grid min-h-screen place-items-center bg-navy-900 p-4">
      <div className="w-full max-w-md rounded-2xl bg-white p-8 shadow-xl dark:bg-slate-900">
        <div className="mb-6 flex items-center gap-3">
          <div className="rounded-lg bg-teal-500/15 p-2 text-teal-500"><BarChart3 className="h-6 w-6" /></div>
          <div><p className="font-bold leading-tight">Stock Research Analyst</p><p className="text-xs text-slate-500">{title}</p></div>
        </div>
        {children}
        <p className="mt-6 text-center text-sm text-slate-500">{footer}</p>
      </div>
    </div>
  );
}

export default function Login() {
  const { user, login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [form, setForm] = useState({ email: "", password: "" });
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  if (user) return <Navigate to="/" replace />;

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true); setError(null);
    try { await login(form.email, form.password); navigate(location.state?.from?.pathname || "/", { replace: true }); }
    catch (err) { setError(errorMessage(err)); }
    finally { setBusy(false); }
  };

  return (
    <AuthShell title="Sign in to your account" footer={<>New here? <Link className="font-medium text-brand-500" to="/register">Create an account</Link></>}>
      <form onSubmit={submit} className="space-y-4">
        <ErrorMessage message={error} />
        <div><label className="mb-1 block text-sm font-medium">Email</label>
          <input className="input" type="email" required autoComplete="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} /></div>
        <div><label className="mb-1 block text-sm font-medium">Password</label>
          <input className="input" type="password" required autoComplete="current-password" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} /></div>
        <button className="btn-primary w-full" disabled={busy}>{busy ? "Signing in…" : "Sign in"}</button>
      </form>
    </AuthShell>
  );
}
