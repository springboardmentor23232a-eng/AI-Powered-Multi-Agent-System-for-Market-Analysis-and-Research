import { useState } from "react";
import { Link, Navigate, useNavigate } from "react-router-dom";
import { ErrorMessage } from "../components/ui.jsx";
import { useAuth } from "../context/AuthContext.jsx";
import { errorMessage } from "../services/api.js";
import { AuthShell } from "./Login.jsx";

export default function Register() {
  const { user, register } = useAuth();
  const navigate = useNavigate();
  const [form, setForm] = useState({ full_name: "", email: "", password: "" });
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  if (user) return <Navigate to="/" replace />;

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true); setError(null);
    try { await register(form); navigate("/", { replace: true }); }
    catch (err) { setError(errorMessage(err)); }
    finally { setBusy(false); }
  };
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value });

  return (
    <AuthShell title="Create your account" footer={<>Already registered? <Link className="font-medium text-brand-500" to="/login">Sign in</Link></>}>
      <form onSubmit={submit} className="space-y-4">
        <ErrorMessage message={error} />
        <div><label className="mb-1 block text-sm font-medium">Full name</label><input className="input" required minLength={2} value={form.full_name} onChange={set("full_name")} /></div>
        <div><label className="mb-1 block text-sm font-medium">Email</label><input className="input" type="email" required value={form.email} onChange={set("email")} /></div>
        <div><label className="mb-1 block text-sm font-medium">Password</label>
          <input className="input" type="password" required minLength={8} maxLength={72} value={form.password} onChange={set("password")} />
          <p className="mt-1 text-xs text-slate-500">At least 8 characters.</p></div>
        <button className="btn-primary w-full" disabled={busy}>{busy ? "Creating…" : "Create account"}</button>
      </form>
    </AuthShell>
  );
}
