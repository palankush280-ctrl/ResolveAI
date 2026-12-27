import { FormEvent, useRef, useState } from "react";
import { api } from "../api";
import { Alert, Card, EmptyState, Spinner, StatusBadge } from "../components/ui";
import { firstName, formatDate, money } from "../format";
import { errorMessage, useInterval, useLoad } from "../hooks";
import type { MyTicket, User } from "../types";

const MAX = 5000;
const OPEN = new Set(["pending_approval", "escalated"]);
const POLL_MS = 15000;

function RequestItem({ t, latest }: { t: MyTicket; latest: boolean }) {
  return (
    <li className="request">
      <div className="request-head">
        <span className="muted small">{formatDate(t.created_at)}</span>
        <StatusBadge status={t.status} audience="customer" />
      </div>
      <p className="request-message">{t.message}</p>
      <div className={`reply ${latest && !t.staff_reply ? "reply-latest" : ""}`}>
        <p className="reply-label">Reply from the assistant</p>
        <p>{t.reply}</p>
        {t.status === "needs_info" && (
          <p className="hint">Send a new request below that includes this detail, for example your order number and what you would like us to do.</p>
        )}
      </div>
      {t.staff_reply && (
        <div className="reply reply-team">
          <p className="reply-label">Reply from our team{t.handled_at ? ` · ${formatDate(t.handled_at)}` : ""}</p>
          <p>{t.staff_reply}</p>
        </div>
      )}
      {!t.staff_reply && OPEN.has(t.status) && (
        <p className="hint">A member of our team is looking at this. Their reply will appear here, and this page updates by itself.</p>
      )}
      <p className="muted small mono">Reference {t.id}</p>
    </li>
  );
}

export default function CustomerPortal({ user }: { user: User }) {
  const tickets = useLoad(() => api.myTickets());
  const orders = useLoad(() => api.myOrders());
  const [message, setMessage] = useState("");
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const box = useRef<HTMLTextAreaElement>(null);

  const waiting = tickets.data?.some((t) => OPEN.has(t.status)) ?? false;
  useInterval(() => { tickets.reload(); orders.reload(); }, waiting ? POLL_MS : null);

  async function submit(e: FormEvent) {
    e.preventDefault();
    const text = message.trim();
    if (!text || sending) return;
    setSending(true);
    setError(null);
    try {
      await api.submitTicket(text);
      setMessage("");
      tickets.reload();
      orders.reload();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setSending(false);
    }
  }

  function askAbout(id: string) {
    setMessage((m) => (m.trim() ? `${m.trimEnd()} Order ${id}` : `Order ${id}: `));
    box.current?.focus();
  }

  const example = orders.data?.[0]?.id;
  const openCount = tickets.data?.filter((t) => OPEN.has(t.status)).length ?? 0;

  return (
    <div className="page">
      <div className="page-head">
        <h1>Hello, {firstName(user.name)}</h1>
        <p className="muted">Tell us what you need and we will get on it right away.</p>
        <div className="summary">
          <span className="chip-lg"><strong>{tickets.data?.length ?? 0}</strong> requests</span>
          <span className="chip-lg"><strong>{openCount}</strong> with our team</span>
          <span className="chip-lg"><strong>{orders.data?.length ?? 0}</strong> orders</span>
        </div>
      </div>

      <div className="columns">
        <div className="stack">
          <Card title="New request">
            <form onSubmit={submit}>
              <div className="field">
                <label htmlFor="message">How can we help?</label>
                <textarea id="message" ref={box} rows={5} maxLength={MAX} value={message} disabled={sending}
                          onChange={(e) => setMessage(e.target.value)}
                          placeholder={`Describe the problem. Include your order number${example ? ` (for example ${example})` : ""} so we can help faster.`} />
                <div className="field-foot">
                  <span className="hint">Please don't share full card numbers or passwords.</span>
                  <span className="muted small">{message.length}/{MAX}</span>
                </div>
              </div>
              {error && <Alert>{error}</Alert>}
              <div className="actions">
                <button className="btn btn-primary" type="submit" disabled={!message.trim() || sending}>
                  {sending ? "Working on it…" : "Send request"}
                </button>
                {sending && <Spinner label="Our assistant is reviewing your request" />}
              </div>
            </form>
          </Card>

          <Card title="Your requests">
            {tickets.loading && !tickets.data ? <Spinner /> :
              tickets.error && !tickets.data ? <Alert>{tickets.error}</Alert> :
              !tickets.data?.length ? <EmptyState title="No requests yet">Your conversations with support will appear here.</EmptyState> :
              <ul className="request-list">
                {tickets.data.map((t, i) => <RequestItem key={t.id} t={t} latest={i === 0} />)}
              </ul>}
          </Card>
        </div>

        <aside>
          <Card title="Your orders">
            {orders.loading && !orders.data ? <Spinner /> :
              orders.error && !orders.data ? <Alert>{orders.error}</Alert> :
              !orders.data?.length ? <EmptyState title="No orders yet">Orders linked to {user.email} will show up here.</EmptyState> :
              <ul className="order-list">
                {orders.data.map((o) => (
                  <li key={o.id}>
                    <div className="order-main">
                      <p className="order-item">{o.item}</p>
                      <p className="muted small"><span className="mono">{o.id}</span> · {money(o.amount)}</p>
                      <button className="link-btn" onClick={() => askAbout(o.id)} aria-label={`Ask about order ${o.id}`}>Ask about this order</button>
                    </div>
                    <span className={`chip chip-${o.status}`}>{o.status}</span>
                  </li>
                ))}
              </ul>}
          </Card>
        </aside>
      </div>
      <footer className="site-foot">ResolveAI is a prototype. Orders and payments shown here are simulated.</footer>
    </div>
  );
}
