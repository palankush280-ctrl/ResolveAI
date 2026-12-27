import { useEffect, useRef, useState } from "react";
import { initials, ROLE_LABEL } from "../format";
import type { User } from "../types";
import PasswordDialog from "./PasswordDialog";
import { Logo } from "./ui";

interface Props {
  user: User;
  variant: "customer" | "staff";
  onSignOut: () => void;
  onChangePassword: (current: string, next: string) => Promise<unknown>;
}

export default function Header({ user, variant, onSignOut, onChangePassword }: Props) {
  const [open, setOpen] = useState(false);
  const [dialog, setDialog] = useState(false);
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const away = (e: MouseEvent) => ref.current && !ref.current.contains(e.target as Node) && setOpen(false);
    const esc = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    document.addEventListener("mousedown", away);
    document.addEventListener("keydown", esc);
    return () => {
      document.removeEventListener("mousedown", away);
      document.removeEventListener("keydown", esc);
    };
  }, [open]);

  return (
    <header className={`topbar ${variant === "staff" ? "topbar-staff" : ""}`}>
      <div className="topbar-inner">
        <div className="brand">
          <Logo />
          <span className="brand-name">ResolveAI</span>
          {variant === "staff" && <span className="brand-tag">Staff console</span>}
        </div>
        <div className="menu" ref={ref}>
          <button className="menu-trigger" aria-haspopup="menu" aria-expanded={open} onClick={() => setOpen((o) => !o)}>
            <span className="avatar" aria-hidden="true">{initials(user.name)}</span>
            <span className="user-meta">
              <span className="user-name">{user.name}</span>
              {user.name.trim().toLowerCase() !== ROLE_LABEL[user.role].toLowerCase() && <span className="user-role">{ROLE_LABEL[user.role]}</span>}
            </span>
            <svg width="12" height="12" viewBox="0 0 12 12" aria-hidden="true"><path d="M2 4.5l4 4 4-4" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" /></svg>
          </button>
          {open && (
            <div className="menu-panel" role="menu">
              <div className="menu-head"><p>{user.name}</p><p className="muted small">{user.email}</p></div>
              <button role="menuitem" onClick={() => { setOpen(false); setDialog(true); }}>Change password</button>
              <button role="menuitem" onClick={onSignOut}>Sign out</button>
            </div>
          )}
        </div>
      </div>
      {dialog && <PasswordDialog onClose={() => setDialog(false)} onSubmit={onChangePassword} />}
    </header>
  );
}
