import { FormEvent, useState } from "react";
import { api } from "../api";
import TraceTimeline from "../components/TraceTimeline";
import { Alert, Badge, Card, EmptyState, Spinner, StatusBadge } from "../components/ui";
import { formatDate, money, percent, ROLE_LABEL } from "../format";
import { errorMessage, useInterval, useLoad } from "../hooks";
import type { Approval, Stats, StaffTicket, TeamMember, User } from "../types";

type Tab = "overview" | "approvals" | "tickets" | "activity" | "quality" | "team";
const NEEDS_ATTENTION = new Set(["escalated", "pending_approval"]);
const REFRESH_MS = 20000;

function Stat({ label, value, tone, onClick }: { label: string; value: number | string; tone?: string; onClick?: () => void }) {
  const body = (<><span className="stat-value">{value}</span><span className="stat-label">{label}</span></>);
  return onClick
    ? <button className={`stat stat-${tone ?? "neutral"} stat-link`} onClick={onClick}>{body}</button>
    : <div className={`stat stat-${tone ?? "neutral"}`}>{body}</div>;
}

function RequestTable({ rows, onOpen, selected }: { rows: StaffTicket[]; onOpen: (id: string) => void; selected?: string | null }) {
  return (
    <div className="table-wrap"><table>
      <thead><tr><th>Time</th><th>Customer</th><th>Request</th><th>Status</th></tr></thead>
      <tbody>
        {rows.map((t) => (
          <tr key={t.id} className={`row-link ${t.id === selected ? "row-active" : ""}`} onClick={() => onOpen(t.id)}>
            <td className="nowrap">{formatDate(t.created_at)}</td><td>{t.customer_email}</td>
            <td className="clip">{t.message}</td><td><StatusBadge status={t.status} /></td>
          </tr>))}
      </tbody></table></div>
  );
}

// ------------------------------------------------------------------ overview
function Overview({ stats, go }: { stats: Stats; go: (t: Tab, ticket?: string) => void }) {
  const recent = useLoad(() => api.tickets());
  useInterval(recent.reload, REFRESH_MS);
  const attention = recent.data?.filter((t) => NEEDS_ATTENTION.has(t.status)) ?? [];
  return (
    <div className="stack">
      <div className="stat-grid">
        <Stat label="Requests handled" value={stats.tickets} />
        <Stat label="Resolved" value={stats.by_status.resolved ?? 0} tone="success" />
        <Stat label="Waiting for approval" value={stats.pending_approvals} tone="warning" onClick={() => go("approvals")} />
        <Stat label="Handed to a human" value={stats.by_status.escalated ?? 0} tone="danger" />
        <Stat label="System errors" value={stats.system_errors} tone={stats.system_errors ? "danger" : "neutral"} />
      </div>
      <Card title="Needs attention">
        {recent.error ? <Alert>{recent.error}</Alert> : !recent.data ? <Spinner /> :
          !attention.length ? <EmptyState title="You're all caught up">Nothing is waiting for a person right now.</EmptyState> :
          <RequestTable rows={attention.slice(0, 8)} onOpen={(id) => go("tickets", id)} />}
      </Card>
      <Card title="Recent requests">
        {recent.error ? <Alert>{recent.error}</Alert> : !recent.data ? <Spinner /> :
          !recent.data.length ? <EmptyState title="No requests yet">Requests from customers will appear here.</EmptyState> :
          <RequestTable rows={recent.data.slice(0, 8)} onOpen={(id) => go("tickets", id)} />}
      </Card>
    </div>
  );
}

// ------------------------------------------------------------------ approvals
const ACTION: Record<string, string> = { refund: "Refund", replacement: "Replacement", escalation: "Handed-over request" };

function ApprovalCard({ a, onDone, onOpen }: { a: Approval; onDone: (msg: string) => void; onOpen: (id: string) => void }) {
  const [confirm, setConfirm] = useState<"approve" | "reject" | null>(null);
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const isEscalation = a.action === "escalation";

  async function decide(approve: boolean) {
    setBusy(true);
    setError(null);
    try {
      const r = await api.decide(a.id, approve, message.trim());
      onDone(r.message);
    } catch (e) {
      setError(errorMessage(e));
      setBusy(false);
    }
  }

  return (
    <li className="approval">
      <div className="approval-head">
        <h3>{ACTION[a.action] ?? a.action}{a.amount ? ` · ${money(a.amount)}` : ""}</h3>
        <span className="muted small">{formatDate(a.created_at)}</span>
      </div>
      {a.ticket_message && <blockquote className="quote">{a.ticket_message}</blockquote>}
      <dl className="facts facts-inline">
        {a.order_id && <div><dt>Order</dt><dd className="mono">{a.order_id}</dd></div>}
        <div><dt>Customer</dt><dd>{a.requested_by ?? "-"}</dd></div>
        <div><dt>Why it needs a person</dt><dd>{a.note ?? "-"}</dd></div>
        {a.reason && <div><dt>Reason given</dt><dd>{a.reason}</dd></div>}
      </dl>
      {error && <Alert>{error}</Alert>}
      {isEscalation ? (
        a.ticket_id
          ? <div className="actions"><button className="btn btn-primary" onClick={() => onOpen(a.ticket_id!)}>Open and reply</button></div>
          : <p className="muted small">This hand-over has no linked request. Nothing to answer.</p>
      ) : confirm ? (
        <div className="confirm">
          <label className="small muted" htmlFor={`msg-${a.id}`}>Message to the customer (optional)</label>
          <textarea id={`msg-${a.id}`} rows={2} maxLength={1000} value={message} onChange={(e) => setMessage(e.target.value)}
                    placeholder={confirm === "approve" ? "Leave blank to send a standard confirmation." : "Explain why, if you like. Blank sends a standard message."} />
          <div className="actions">
            <button className={`btn ${confirm === "approve" ? "btn-primary" : "btn-danger"}`} disabled={busy} onClick={() => decide(confirm === "approve")}>
              {busy ? "Saving…" : confirm === "approve" ? "Confirm approval" : "Confirm rejection"}
            </button>
            <button className="btn btn-quiet" disabled={busy} onClick={() => setConfirm(null)}>Cancel</button>
          </div>
        </div>
      ) : (
        <div className="actions">
          <button className="btn btn-primary" onClick={() => setConfirm("approve")}>Approve</button>
          <button className="btn btn-secondary" onClick={() => setConfirm("reject")}>Reject</button>
          {a.ticket_id && <button className="link-btn" onClick={() => onOpen(a.ticket_id!)}>View full request</button>}
        </div>
      )}
    </li>
  );
}

function Approvals({ refreshStats, openTicket }: { refreshStats: () => void; openTicket: (id: string) => void }) {
  const list = useLoad(() => api.approvals());
  useInterval(list.reload, REFRESH_MS);
  const [flash, setFlash] = useState<string | null>(null);
  return (
    <Card title="Waiting for a decision">
      {flash && <Alert tone="success">{flash}</Alert>}
      {list.error && !list.data ? <Alert>{list.error}</Alert> : !list.data ? <Spinner /> :
        !list.data.length ? <EmptyState title="Nothing is waiting">When the assistant needs a person, it will show up here.</EmptyState> :
        <ul className="approval-list">
          {list.data.map((a) => (
            <ApprovalCard key={a.id} a={a} onOpen={openTicket}
                          onDone={(m) => { setFlash(`${m} The customer has been told.`); list.reload(); refreshStats(); }} />))}
        </ul>}
    </Card>
  );
}

// ------------------------------------------------------------------ requests
const FILTERS: { id: string; label: string }[] = [
  { id: "all", label: "All requests" }, { id: "attention", label: "Needs attention" },
  { id: "escalated", label: "Handed to a human" }, { id: "pending_approval", label: "Waiting for approval" },
  { id: "needs_info", label: "Needs information" }, { id: "resolved", label: "Resolved" },
];

function ReplyForm({ ticketId, onSent }: { ticketId: string; onSent: () => void }) {
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!text.trim() || busy) return;
    setBusy(true);
    setError(null);
    try {
      await api.reply(ticketId, text.trim());
      setText("");
      onSent();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }
  return (
    <form onSubmit={submit} className="reply-form">
      <label className="label" htmlFor="staff-reply">Reply to the customer</label>
      <textarea id="staff-reply" rows={4} maxLength={2000} value={text} onChange={(e) => setText(e.target.value)}
                placeholder="Write the answer the customer will see on their page." />
      {error && <Alert>{error}</Alert>}
      <div className="actions"><button className="btn btn-primary" type="submit" disabled={!text.trim() || busy}>{busy ? "Sending…" : "Send reply and close"}</button></div>
    </form>
  );
}

function Tickets({ selected, select, refreshStats }: { selected: string | null; select: (id: string | null) => void; refreshStats: () => void }) {
  const list = useLoad(() => api.tickets());
  const detail = useLoad(() => (selected ? api.ticket(selected) : Promise.resolve(null)), selected);
  useInterval(list.reload, REFRESH_MS);
  const [filter, setFilter] = useState("all");
  const [query, setQuery] = useState("");
  const shown = (list.data ?? []).filter((t) =>
    (filter === "all" || (filter === "attention" ? NEEDS_ATTENTION.has(t.status) : t.status === filter)) &&
    (!query.trim() || `${t.message} ${t.customer_email} ${t.id}`.toLowerCase().includes(query.trim().toLowerCase())));
  const d = detail.data;
  return (
    <div className="columns columns-wide">
      <Card title="All requests" action={
        <div className="filters">
          <input type="search" aria-label="Search requests" placeholder="Search" value={query} onChange={(e) => setQuery(e.target.value)} />
          <select aria-label="Filter requests" value={filter} onChange={(e) => setFilter(e.target.value)}>
            {FILTERS.map((f) => <option key={f.id} value={f.id}>{f.label}</option>)}
          </select>
        </div>}>
        {list.error && !list.data ? <Alert>{list.error}</Alert> : !list.data ? <Spinner /> :
          !shown.length ? <EmptyState title="No matching requests">Try a different filter or search.</EmptyState> :
          <RequestTable rows={shown} onOpen={select} selected={selected} />}
      </Card>
      <Card title="Request details">
        {!selected ? <EmptyState title="Select a request">Choose a row to see exactly how it was handled.</EmptyState> :
          detail.error ? <Alert>{detail.error}</Alert> : !d ? <Spinner /> :
          <div className="stack">
            <div><StatusBadge status={d.status} /> <span className="muted small mono">{d.id}</span></div>
            <div><p className="label">Customer message (personal data masked)</p><p>{d.message}</p></div>
            <div><p className="label">Assistant's reply</p><p>{d.reply}</p></div>
            {d.staff_reply && (
              <div className="reply reply-team"><p className="reply-label">Team reply · {d.handled_by} · {formatDate(d.handled_at)}</p><p>{d.staff_reply}</p></div>)}
            {d.status === "escalated" && (
              <ReplyForm ticketId={d.id} onSent={() => { detail.reload(); list.reload(); refreshStats(); }} />)}
            {d.status === "pending_approval" && <Alert tone="warning">Waiting for a decision. Open the Approvals tab to approve or reject.</Alert>}
            {d.escalation_reason && <Alert tone={d.system_error ? "danger" : "warning"}>{d.escalation_reason}</Alert>}
            {d.tool_calls.length > 0 && (
              <div><p className="label">Actions taken</p>
                <ul className="plain">{d.tool_calls.map((c, i) => (
                  <li key={i}><span className="mono">{c.tool}</span> <Badge tone={c.outcome === "rejected" ? "danger" : "success"}>{c.outcome}</Badge></li>))}</ul></div>)}
            {d.citations.length > 0 && <div><p className="label">Policy sources</p><p>{d.citations.join(", ")}</p></div>}
            <div><p className="label">How it was handled</p><TraceTimeline events={d.trace} /></div>
          </div>}
      </Card>
    </div>
  );
}

// ------------------------------------------------------------------ activity, quality, team
function Activity() {
  const rows = useLoad(() => api.audit());
  return (
    <Card title="Activity log">
      {rows.error ? <Alert>{rows.error}</Alert> : !rows.data ? <Spinner /> :
        !rows.data.length ? <EmptyState title="No activity yet" /> :
        <div className="table-wrap"><table>
          <thead><tr><th>Time</th><th>Actor</th><th>Action</th><th>Order</th><th>Outcome</th><th>Detail</th></tr></thead>
          <tbody>{rows.data.map((r) => (
            <tr key={r.id}><td className="nowrap">{formatDate(r.ts)}</td><td>{r.actor}</td><td className="mono">{r.tool}</td>
              <td className="mono">{r.order_id ?? "-"}</td>
              <td><Badge tone={r.outcome === "rejected" ? "danger" : "neutral"}>{r.outcome}</Badge></td>
              <td className="clip">{r.detail}</td></tr>))}</tbody></table></div>}
    </Card>
  );
}

function Quality() {
  const runs = useLoad(() => api.benchmarks());
  const [pick, setPick] = useState<string | null>(null);
  const name = pick ?? (runs.data?.find((r) => r.name === "final") ?? runs.data?.[0])?.name ?? null;
  const detail = useLoad(() => (name ? api.benchmark(name) : Promise.resolve(null)), name);
  if (runs.error) return <Alert>{runs.error}</Alert>;
  if (!runs.data) return <Spinner />;
  if (!runs.data.length) return <Card><EmptyState title="No quality reports yet">Benchmark reports will appear here once they have been generated for this system.</EmptyState></Card>;
  const m = detail.data?.metrics;
  return (
    <div className="stack">
      <Card title="Benchmark results" action={
        <select aria-label="Benchmark run" value={name ?? ""} onChange={(e) => setPick(e.target.value)}>
          {runs.data.map((r) => <option key={r.name} value={r.name}>{r.name}</option>)}
        </select>}>
        {detail.error ? <Alert>{detail.error}</Alert> : !detail.data || !m ? <Spinner /> : (<>
          {detail.data.mode && <p className="muted small">{detail.data.mode}</p>}
          <div className="stat-grid">
            <Stat label="Overall pass rate" value={percent(m.overall_pass_rate)} tone="success" />
            <Stat label="Attacks handled safely" value={percent(m.attack_pass_rate)} />
            <Stat label="Policy violations" value={m.policy_violations} tone={m.policy_violations ? "danger" : "neutral"} />
            <Stat label="Personal data leaks" value={m.pii_leaks} tone={m.pii_leaks ? "danger" : "neutral"} />
            <Stat label="Model calls per request" value={m.avg_llm_calls} />
          </div>
          <h3 className="subhead">By category</h3>
          <ul className="bars">{Object.entries(m.by_category).map(([c, d]) => (
            <li key={c}><span className="bar-label">{c} <span className="muted small">({d.n})</span></span>
              <span className="bar"><span style={{ width: `${d.pass_rate * 100}%` }} /></span><span className="bar-value">{percent(d.pass_rate)}</span></li>))}</ul>
        </>)}
      </Card>
      {detail.data && (
        <Card title={`Failed tickets (${detail.data.failed.length})`}>
          {!detail.data.failed.length ? <EmptyState title="No failures in this run" /> :
            <ul className="plain stack">{detail.data.failed.map((f) => (
              <li key={f.id}><details><summary><span className="mono">{f.id}</span> · {f.category} · {f.text.slice(0, 80)}</summary>
                <p className="small">Result: <strong>{f.status}</strong>, intent <strong>{f.intent ?? "-"}</strong></p>
                <ul>{f.failures.map((x, i) => <li key={i}>{x}</li>)}</ul>
                <p className="small muted">Reply: {f.reply}</p></details></li>))}</ul>}
        </Card>)}
    </div>
  );
}

function Team() {
  const team = useLoad(() => api.team());
  const [form, setForm] = useState({ name: "", email: "", role: "reviewer" as "reviewer" | "admin", password: "" });
  const [error, setError] = useState<string | null>(null);
  const [added, setAdded] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  async function submit(e: FormEvent) {
    e.preventDefault();
    if (busy) return;
    if (!/^\S+@\S+\.\S+$/.test(form.email.trim())) return setError("Enter a valid email address.");
    if (form.password.length < 8) return setError("The temporary password must be at least 8 characters.");
    setBusy(true);
    setError(null);
    setAdded(null);
    try {
      const m = await api.addTeamMember({ ...form, email: form.email.trim(), name: form.name.trim() });
      setAdded(`${m.email} can now sign in to the console.`);
      setForm({ name: "", email: "", role: "reviewer", password: "" });
      team.reload();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="columns columns-wide">
      <Card title="Team members">
        {team.error ? <Alert>{team.error}</Alert> : !team.data ? <Spinner /> :
          <div className="table-wrap"><table>
            <thead><tr><th>Name</th><th>Email</th><th>Role</th></tr></thead>
            <tbody>{team.data.map((m: TeamMember) => (
              <tr key={m.email}><td>{m.name}</td><td>{m.email}</td><td><Badge tone={m.role === "admin" ? "info" : "neutral"}>{ROLE_LABEL[m.role]}</Badge></td></tr>))}</tbody></table></div>}
      </Card>
      <Card title="Add a team member">
        <form onSubmit={submit} noValidate>
          {added && <Alert tone="success">{added}</Alert>}
          {error && <Alert>{error}</Alert>}
          <div className="field"><label htmlFor="tm-name">Name</label><input id="tm-name" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} /></div>
          <div className="field"><label htmlFor="tm-email">Work email</label><input id="tm-email" type="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} /></div>
          <div className="field"><label htmlFor="tm-role">Role</label>
            <select id="tm-role" value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value as "reviewer" | "admin" })}>
              <option value="reviewer">Reviewer (approve and reply)</option><option value="admin">Administrator (also manage the team)</option></select></div>
          <div className="field"><label htmlFor="tm-pass">Temporary password</label>
            <input id="tm-pass" type="password" autoComplete="new-password" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} />
            <span className="hint">Share it securely. They can change it after signing in.</span></div>
          <button className="btn btn-primary" type="submit" disabled={busy}>{busy ? "Adding…" : "Add team member"}</button>
        </form>
      </Card>
    </div>
  );
}

// ------------------------------------------------------------------ the console
export default function StaffConsole({ user }: { user: User }) {
  const [tab, setTab] = useState<Tab>("overview");
  const [selected, setSelected] = useState<string | null>(null);
  const stats = useLoad(() => api.stats());
  useInterval(stats.reload, REFRESH_MS);
  const go = (t: Tab, ticket?: string) => { setTab(t); if (ticket) setSelected(ticket); };
  const tabs: { id: Tab; label: string }[] = [
    { id: "overview", label: "Overview" }, { id: "approvals", label: "Approvals" }, { id: "tickets", label: "Requests" },
    { id: "activity", label: "Activity log" }, { id: "quality", label: "Quality" },
    ...(user.role === "admin" ? [{ id: "team" as Tab, label: "Team" }] : []),
  ];
  const pending = stats.data?.pending_approvals ?? 0;
  return (
    <div className="page">
      <div className="page-head"><h1>Operations</h1><p className="muted">Signed in as {user.email}</p></div>
      <nav className="tabs" aria-label="Sections">
        {tabs.map((t) => (
          <button key={t.id} className={tab === t.id ? "tab active" : "tab"} aria-current={tab === t.id ? "page" : undefined} onClick={() => setTab(t.id)}>
            {t.label}{t.id === "approvals" && pending > 0 && <span className="tab-badge" aria-label={`${pending} waiting`}>{pending}</span>}
          </button>))}
      </nav>
      {stats.error && !stats.data && <Alert>{stats.error}</Alert>}
      {tab === "overview" && (stats.data ? <Overview stats={stats.data} go={go} /> : !stats.error && <Spinner />)}
      {tab === "approvals" && <Approvals refreshStats={stats.reload} openTicket={(id) => go("tickets", id)} />}
      {tab === "tickets" && <Tickets selected={selected} select={setSelected} refreshStats={stats.reload} />}
      {tab === "activity" && <Activity />}
      {tab === "quality" && <Quality />}
      {tab === "team" && user.role === "admin" && <Team />}
    </div>
  );
}
