import type { TicketStatus } from "./types";

export function formatDate(iso: string | null | undefined): string {
  if (!iso) return "-";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString("en-GB", { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" });
}

export const money = (n: number | null | undefined) => (n == null ? "-" : `$${n.toFixed(2)}`);
export const percent = (n: number | null | undefined) => (n == null ? "n/a" : `${(n * 100).toFixed(1)}%`);
export const initials = (name: string) =>
  name.split(/\s+/).filter(Boolean).slice(0, 2).map((p) => p[0]!.toUpperCase()).join("") || "?";
export const firstName = (name: string) => name.split(/\s+/)[0] ?? name;

export const ROLE_LABEL = { customer: "Customer", reviewer: "Reviewer", admin: "Administrator" } as const;

/** What a customer sees. Internal wording ("escalated") stays out of the customer view. */
export const CUSTOMER_STATUS: Record<string, string> = {
  resolved: "Resolved",
  pending_approval: "In review",
  needs_info: "We need more information",
  escalated: "With our team",
  error: "With our team",
};
export const STAFF_STATUS: Record<string, string> = {
  resolved: "Resolved",
  pending_approval: "Awaiting approval",
  needs_info: "Needs info",
  escalated: "Escalated",
  error: "Error",
};
export const statusTone = (s: TicketStatus | string) =>
  ({ resolved: "success", pending_approval: "warning", needs_info: "info", escalated: "danger", error: "danger" } as Record<string, string>)[s] ?? "neutral";
