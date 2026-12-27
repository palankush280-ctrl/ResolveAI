import { FormEvent, useState } from "react";
import { api } from "../api";
import { Alert, Logo } from "../components/ui";
import { errorMessage } from "../hooks";
import type { User } from "../types";

export default function StaffLogin({ notice, onSignedIn }: { notice?: string | null; onSignedIn: (u: User) => void }) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (busy) return;
    if (!/^\S+@\S+\.\S+$/.test(email.trim())) return setError("Enter your work email address.");
    if (!password) return setError("Enter your password.");
    setBusy(true);
    setError(null);
    try {
      onSignedIn(await api.staffLogin(email.trim(), password));
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="staff-auth">
      <div className="staff-card">
        <div className="staff-brand"><Logo size={34} /><div><h1>ResolveAI</h1><p>Staff console</p></div></div>
        <p className="muted auth-sub">Sign in to review approvals and answer requests. Access is for authorised team members only.</p>
        {notice && !error && <Alert tone="info">{notice}</Alert>}
        {error && <Alert>{error}</Alert>}
        <form onSubmit={submit} noValidate>
          <div className="field"><label htmlFor="staff-email">Work email</label>
            <input id="staff-email" type="email" autoComplete="username" value={email} onChange={(e) => setEmail(e.target.value)} /></div>
          <div className="field"><label htmlFor="staff-password">Password</label>
            <input id="staff-password" type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} /></div>
          <button className="btn btn-primary btn-block" type="submit" disabled={busy}>{busy ? "Please wait…" : "Sign in"}</button>
        </form>
        <p className="auth-switch muted small">Looking for support? <a href="/">Go to the customer portal</a></p>
      </div>
    </div>
  );
}
