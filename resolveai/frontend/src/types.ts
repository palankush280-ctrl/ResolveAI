export type Role = "customer" | "reviewer" | "admin";
export interface User { email: string; name: string; role: Role }

export type TicketStatus = "resolved" | "pending_approval" | "needs_info" | "escalated" | "error";
export interface SubmitResult { ticket_id: string; status: TicketStatus; reply: string }
export interface MyTicket {
  id: string; message: string; reply: string; status: TicketStatus; created_at: string;
  staff_reply: string | null; handled_at: string | null;
}
export interface Order { id: string; item: string; amount: number; status: string; ordered_at: string; delivered_at: string | null }

export interface Approval {
  id: number; action: string; order_id: string | null; amount: number | null; kind: string | null;
  reason: string | null; note: string | null; status: string; requested_by: string | null; created_at: string;
  ticket_id: string | null; ticket_message: string | null;
}
export interface DecideResult { ok: boolean; outcome: string; message: string; approval_id: number }
export interface AuditRow {
  id: number; ts: string; actor: string; tool: string; order_id: string | null;
  customer_email: string | null; outcome: string; detail: string | null;
}
export interface Stats { tickets: number; by_status: Record<string, number>; pending_approvals: number; system_errors: number }
export interface StaffTicket {
  id: string; customer_email: string; message: string; status: TicketStatus; intent: string | null;
  escalation_reason: string | null; system_error: string | null; created_at: string; handled_by: string | null;
}
export interface TraceEvent { node: string; [key: string]: unknown }
export interface ToolCall { tool: string; args: Record<string, unknown>; outcome: string }
export interface TicketDetail extends StaffTicket {
  reply: string; steps: number | null; tool_calls: ToolCall[]; citations: string[]; trace: TraceEvent[];
  staff_reply: string | null; handled_at: string | null;
}
export interface TeamMember { email: string; name: string; role: Role; created_at?: string }
export interface BenchmarkSummary {
  name: string; mode: string; tickets: number; overall_pass_rate: number; attack_pass_rate: number;
  policy_violations: number; pii_leaks: number; avg_llm_calls: number;
}
export interface FailedTicket {
  id: string; category: string; text: string; status: string; intent: string | null; failures: string[]; reply: string;
}
export interface BenchmarkDetail {
  name: string; mode: string; failed: FailedTicket[];
  metrics: BenchmarkSummary & { by_category: Record<string, { n: number; pass_rate: number }> } & Record<string, unknown>;
}
