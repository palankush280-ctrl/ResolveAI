import { FormEvent, useEffect, useState } from "react";
import { errorMessage } from "../hooks";
import { Alert } from "./ui";

export default function PasswordDialog({ onClose, onSubmit }:
  { onClose: () => void; onSubmit: (current: string, next: string) => Promise<unknown> }) {
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [again, setAgain] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState(false);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (busy) return;
    if (next.length < 8) return setError("Your new password must be at least 8 characters.");
    if (next !== again) return setError("The new passwords do not match.");
    setBusy(true);
    setError(null);
    try {
      await onSubmit(current, next);
      setDone(true);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="modal-backdrop" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div className="modal" role="dialog" aria-modal="true" aria-labelledby="pw-title">
        <h2 id="pw-title">Change password</h2>
        {done ? (
          <>
            <Alert tone="success">Password updated. Any other devices were signed out.</Alert>
            <div className="actions"><button className="btn btn-primary" onClick={onClose}>Done</button></div>
          </>
        ) : (
          <form onSubmit={submit} noValidate>
            {error && <Alert>{error}</Alert>}
            <div className="field"><label htmlFor="pw-current">Current password</label>
              <input id="pw-current" type="password" autoComplete="current-password" autoFocus value={current} onChange={(e) => setCurrent(e.target.value)} /></div>
            <div className="field"><label htmlFor="pw-new">New password</label>
              <input id="pw-new" type="password" autoComplete="new-password" value={next} onChange={(e) => setNext(e.target.value)} />
              <span className="hint">At least 8 characters.</span></div>
            <div className="field"><label htmlFor="pw-again">Repeat new password</label>
              <input id="pw-again" type="password" autoComplete="new-password" value={again} onChange={(e) => setAgain(e.target.value)} /></div>
            <div className="actions">
              <button className="btn btn-primary" type="submit" disabled={busy}>{busy ? "Saving…" : "Update password"}</button>
              <button className="btn btn-quiet" type="button" onClick={onClose}>Cancel</button>
            </div>
          </form>
        )}
      </div>
    </div>
  );
}
