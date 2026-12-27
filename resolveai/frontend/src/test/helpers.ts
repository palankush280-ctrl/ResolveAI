import { vi } from "vitest";
import type { Approval, MyTicket, Stats, StaffTicket, TicketDetail, User } from "../types";

export const customer: User = { email: "aisha@example.com", name: "Aisha Khan", role: "customer" };
export const reviewer: User = { email: "reviewer@resolveai.test", name: "Rita Reviewer", role: "reviewer" };
export const admin: User = { email: "admin@resolveai.test", name: "Alex Admin", role: "admin" };

export const refundApproval: Approval = {
  id: 7, action: "refund", order_id: "A1002", amount: 120, kind: "purchase", reason: "Arrived broken",
  note: "$120.00 is above the $50 auto-approve limit.", status: "pending", requested_by: "ben@example.com",
  created_at: "2026-12-19T13:20:00", ticket_id: "T-lamp", ticket_message: "My lamp A1002 arrived broken",
};
export const escalationApproval: Approval = {
  id: 8, action: "escalation", order_id: null, amount: null, kind: null, reason: "Customer is angry",
  note: "ticket T-9", status: "pending", requested_by: "aisha@example.com", created_at: "2026-12-19T13:25:00",
  ticket_id: "T-9", ticket_message: "This is the worst service ever",
};
export const stats: Stats = { tickets: 12, by_status: { resolved: 9, escalated: 2, pending_approval: 1 }, pending_approvals: 1, system_errors: 0 };

export const staffTicket = (over: Partial<StaffTicket> = {}): StaffTicket => ({
  id: "T-1", customer_email: "ben@example.com", message: "My lamp arrived broken", status: "pending_approval",
  intent: "damaged_item", escalation_reason: null, system_error: null, created_at: "2026-12-19T13:20:00", handled_by: null, ...over,
});
export const detail = (over: Partial<TicketDetail> = {}): TicketDetail => ({
  ...staffTicket(), reply: "Sorry, we are having technical trouble.", steps: 3, tool_calls: [], citations: [],
  trace: [{ node: "guard", order_ids: ["A1001"] }, { node: "escalate", reason: "x" }], staff_reply: null, handled_at: null, ...over,
});
export const myTicket = (over: Partial<MyTicket> = {}): MyTicket => ({
  id: "T-abc123", message: "Order A1001 refund please", reply: "Good news: Refund of $30.00 approved.", status: "resolved",
  created_at: "2026-12-19T13:19:28", staff_reply: null, handled_at: null, ...over,
});
export const order = { id: "A1001", item: "Wireless mouse", amount: 30, status: "delivered", ordered_at: "2026-12-01", delivered_at: "2026-12-05" };

/** Mock the whole API module while keeping the real ApiError class. */
export async function mockApi() {
  const actual = await vi.importActual<typeof import("../api")>("../api");
  const names = ["me", "login", "signup", "logout", "changePassword", "submitTicket", "myTickets", "myOrders",
    "staffMe", "staffLogin", "staffLogout", "staffChangePassword", "stats", "tickets", "ticket", "reply", "approvals",
    "decide", "audit", "benchmarks", "benchmark", "team", "addTeamMember"];
  return { ...actual, api: Object.fromEntries(names.map((n) => [n, vi.fn()])) };
}
