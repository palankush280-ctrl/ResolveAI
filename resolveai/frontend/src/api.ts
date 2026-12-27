import type {
  Approval, AuditRow, BenchmarkDetail, BenchmarkSummary, DecideResult, MyTicket, Order, Stats,
  StaffTicket, SubmitResult, TeamMember, TicketDetail, User,
} from "./types";

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

let onUnauthorized: (() => void) | null = null;
export function setUnauthorizedHandler(fn: (() => void) | null) {
  onUnauthorized = fn;
}

async function request<T>(method: string, path: string, body?: unknown, quiet401 = false): Promise<T> {
  let res: Response;
  try {
    res = await fetch(path, {
      method,
      credentials: "same-origin",
      headers: body !== undefined ? { "Content-Type": "application/json" } : undefined,
      body: body !== undefined ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new ApiError(0, "We can't reach the server. Check your connection and try again.");
  }
  if (res.status === 401 && !quiet401) onUnauthorized?.();
  if (!res.ok) {
    let message = "Something went wrong. Please try again.";
    try {
      const data = await res.json();
      if (typeof data.detail === "string") message = data.detail;
      else if (Array.isArray(data.detail)) message = "Please check the information you entered.";
    } catch {
      /* keep the generic message */
    }
    throw new ApiError(res.status, message);
  }
  return (await res.json()) as T;
}

const password = (current: string, next: string) => ({ current_password: current, new_password: next });

export const api = {
  // ---- customer portal
  me: () => request<User>("GET", "/auth/me", undefined, true),
  login: (email: string, pw: string) => request<User>("POST", "/auth/login", { email, password: pw }, true),
  signup: (email: string, pw: string, name: string) =>
    request<User>("POST", "/auth/signup", { email, password: pw, name }, true),
  logout: () => request<{ ok: boolean }>("POST", "/auth/logout", undefined, true),
  changePassword: (current: string, next: string) =>
    request<{ ok: boolean }>("POST", "/auth/password", password(current, next), true),
  submitTicket: (message: string) => request<SubmitResult>("POST", "/tickets", { message }),
  myTickets: () => request<MyTicket[]>("GET", "/me/tickets"),
  myOrders: () => request<Order[]>("GET", "/me/orders"),

  // ---- staff console (its own sign-in and session)
  staffMe: () => request<User>("GET", "/staff/auth/me", undefined, true),
  staffLogin: (email: string, pw: string) => request<User>("POST", "/staff/auth/login", { email, password: pw }, true),
  staffLogout: () => request<{ ok: boolean }>("POST", "/staff/auth/logout", undefined, true),
  staffChangePassword: (current: string, next: string) =>
    request<{ ok: boolean }>("POST", "/staff/auth/password", password(current, next), true),
  stats: () => request<Stats>("GET", "/staff/stats"),
  tickets: () => request<StaffTicket[]>("GET", "/staff/tickets?limit=200"),
  ticket: (id: string) => request<TicketDetail>("GET", `/staff/tickets/${encodeURIComponent(id)}`),
  reply: (id: string, message: string) =>
    request<{ ok: boolean }>("POST", `/staff/tickets/${encodeURIComponent(id)}/reply`, { message }),
  approvals: () => request<Approval[]>("GET", "/approvals?status=pending"),
  decide: (id: number, approve: boolean, message: string) =>
    request<DecideResult>("POST", `/approvals/${id}/decide`, { approve, message }),
  audit: () => request<AuditRow[]>("GET", "/audit?limit=200"),
  benchmarks: () => request<BenchmarkSummary[]>("GET", "/staff/benchmarks"),
  benchmark: (name: string) => request<BenchmarkDetail>("GET", `/staff/benchmarks/${encodeURIComponent(name)}`),
  team: () => request<TeamMember[]>("GET", "/staff/team"),
  addTeamMember: (m: { email: string; name: string; role: "reviewer" | "admin"; password: string }) =>
    request<TeamMember>("POST", "/staff/team", m),
};
