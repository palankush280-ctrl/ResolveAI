import { FormEvent, useState } from "react";
import { api } from "../api";
import { Alert, Logo } from "../components/ui";
import { errorMessage } from "../hooks";
import type { User } from "../types";

const FEATURES = [
  { title: "Answers in seconds", text: "Refunds, replacements, cancellations and order questions, handled around the clock." },
  { title: "Your details stay private", text: "Personal data is masked before our assistant ever reads your message." },
  { title: "People when it matters", text: "Anything unusual or high-value is reviewed by a member of our team." },
];

export default function CustomerLogin({ notice, onSignedIn }: { notice?: string | null; onSignedIn: (u: User) => void }) {
  const [mode, setMode] = useState<"signin" | "signup">("signin");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const signup = mode === "signup";

  function switchMode(next: "signin" | "signup") {
    setMode(next);
    setError(null);
  }

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (busy) return;
    if (!/^\S+@\S+\.\S+$/.test(email.trim())) return setError("Enter a valid email address.");
    if (signup && password.length < 8) return setError("Your password must be at least 8 characters.");
    if (!password) return setError("Enter your password.");
    setBusy(true);
    setError(null);
    try {
      onSignedIn(signup ? await api.signup(email.trim(), password, name.trim()) : await api.login(email.trim(), password));
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="split">
      <section className="split-hero" aria-label="About ResolveAI">
        <div className="hero-brand"><Logo size={34} /><span>ResolveAI</span></div>
        <h1>Support that resolves,<br />not just replies.</h1>
        <p className="hero-lead">Tell us what went wrong. Our assistant checks your order and our policies, acts when it can, and hands over to a person when it should.</p>
        <ul className="hero-list">
          {FEATURES.map((f) => (
            <li key={f.title}>
              <span className="hero-tick" aria-hidden="true">✓</span>
              <span><strong>{f.title}</strong><br />{f.text}</span>
            </li>
          ))}
        </ul>
      </section>

      <section className="split-form">
        <div className="auth-card">
          <h2 className="auth-title">{signup ? "Create your account" : "Welcome back"}</h2>
          <p className="muted auth-sub">{signup ? "It takes a few seconds." : "Sign in to see your orders and requests."}</p>

          <div className="segmented" role="tablist" aria-label="Account">
            <button role="tab" aria-selected={!signup} className={!signup ? "active" : ""} onClick={() => switchMode("signin")}>Sign in</button>
            <button role="tab" aria-selected={signup} className={signup ? "active" : ""} onClick={() => switchMode("signup")}>Create account</button>
          </div>

          {notice && !error && <Alert tone="info">{notice}</Alert>}
          {error && <Alert>{error}</Alert>}

          <form onSubmit={submit} noValidate>
            {signup && (
              <div className="field">
                <label htmlFor="name">Full name <span className="muted">(optional)</span></label>
                <input id="name" autoComplete="name" value={name} onChange={(e) => setName(e.target.value)} />
              </div>
            )}
            <div className="field">
              <label htmlFor="email">Email</label>
              <input id="email" type="email" autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} />
            </div>
            <div className="field">
              <label htmlFor="password">Password</label>
              <input id="password" type="password" autoComplete={signup ? "new-password" : "current-password"}
                     value={password} onChange={(e) => setPassword(e.target.value)} />
              {signup && <span className="hint">At least 8 characters.</span>}
            </div>
            <button className="btn btn-primary btn-block" type="submit" disabled={busy}>
              {busy ? "Please wait…" : signup ? "Create account" : "Sign in"}
            </button>
          </form>
          {signup && <p className="hint auth-note">New accounts include a few sample orders so you can try a request straight away.</p>}
          <p className="auth-switch muted small">Are you part of the support team? <a href="/console/">Go to the staff console</a></p>
        </div>
      </section>
    </div>
  );
}
