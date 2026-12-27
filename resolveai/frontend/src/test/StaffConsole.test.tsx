import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError, api } from "../api";
import StaffConsole from "../pages/StaffConsole";
import { admin, detail, escalationApproval, refundApproval, reviewer, staffTicket, stats } from "./helpers";

vi.mock("../api", async () => (await import("./helpers")).mockApi());
const m = api as unknown as Record<string, ReturnType<typeof vi.fn>>;
const open = (name: string) => userEvent.click(screen.getByRole("button", { name }));

describe("StaffConsole", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    m.stats.mockResolvedValue(stats);
    m.tickets.mockResolvedValue([staffTicket()]);
    m.approvals.mockResolvedValue([refundApproval]);
  });

  it("shows the overview and what needs attention", async () => {
    render(<StaffConsole user={reviewer} />);
    expect(await screen.findByText("Requests handled")).toBeInTheDocument();
    expect(screen.getByText("12")).toBeInTheDocument();
    expect(await screen.findByText("Needs attention")).toBeInTheDocument();
    expect(screen.getAllByText("My lamp arrived broken").length).toBeGreaterThan(0);
  });

  it("has no admin-key or reviewer-name boxes: staff are identified by their login", async () => {
    render(<StaffConsole user={reviewer} />);
    await screen.findByText("Requests handled");
    expect(screen.queryByText(/admin key/i)).not.toBeInTheDocument();
    expect(screen.queryByLabelText(/your name/i)).not.toBeInTheDocument();
    expect(screen.getByText("Signed in as reviewer@resolveai.test")).toBeInTheDocument();
  });

  it("shows how many approvals are waiting on the tab itself", async () => {
    render(<StaffConsole user={reviewer} />);
    expect(await screen.findByLabelText("1 waiting")).toBeInTheDocument();
  });

  it("shows the customer's own words on an approval", async () => {
    render(<StaffConsole user={reviewer} />);
    await open("Approvals");
    expect(await screen.findByText(/Refund · \$120\.00/)).toBeInTheDocument();
    expect(screen.getByText("My lamp A1002 arrived broken")).toBeInTheDocument();
  });

  it("approves only after an explicit confirmation, and sends the customer a message", async () => {
    m.decide.mockResolvedValue({ ok: true, outcome: "refunded", message: "Refund of $120.00 issued.", approval_id: 7 });
    render(<StaffConsole user={reviewer} />);
    await open("Approvals");
    await userEvent.click(await screen.findByRole("button", { name: "Approve" }));
    expect(m.decide).not.toHaveBeenCalled();                       // first click only asks to confirm
    await userEvent.type(screen.getByLabelText(/Message to the customer/), "Sorry about the lamp!");
    await userEvent.click(screen.getByRole("button", { name: "Confirm approval" }));
    expect(m.decide).toHaveBeenCalledWith(7, true, "Sorry about the lamp!");
    expect(await screen.findByText(/Refund of \$120\.00 issued\. The customer has been told\./)).toBeInTheDocument();
    await waitFor(() => expect(m.approvals).toHaveBeenCalledTimes(2));
    await waitFor(() => expect(m.stats).toHaveBeenCalledTimes(2));
  });

  it("rejects after confirmation and can be cancelled", async () => {
    m.decide.mockResolvedValue({ ok: true, outcome: "rejected", message: "Rejected by reviewer.", approval_id: 7 });
    render(<StaffConsole user={reviewer} />);
    await open("Approvals");
    await userEvent.click(await screen.findByRole("button", { name: "Reject" }));
    await userEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(screen.getByRole("button", { name: "Approve" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Reject" }));
    await userEvent.click(screen.getByRole("button", { name: "Confirm rejection" }));
    expect(m.decide).toHaveBeenCalledWith(7, false, "");
  });

  it("shows why a decision failed", async () => {
    m.decide.mockRejectedValue(new ApiError(400, "This request was already approved."));
    render(<StaffConsole user={reviewer} />);
    await open("Approvals");
    await userEvent.click(await screen.findByRole("button", { name: "Approve" }));
    await userEvent.click(screen.getByRole("button", { name: "Confirm approval" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("already approved");
  });

  it("answers handed-over requests by replying, not by approving", async () => {
    m.approvals.mockResolvedValue([escalationApproval]);
    m.ticket.mockResolvedValue(detail({ id: "T-9", status: "escalated", message: "This is the worst service ever" }));
    render(<StaffConsole user={reviewer} />);
    await open("Approvals");
    expect(await screen.findByText("This is the worst service ever")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Approve" })).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Open and reply" }));
    expect(m.ticket).toHaveBeenCalledWith("T-9");
    expect(await screen.findByLabelText("Reply to the customer")).toBeInTheDocument();
  });

  it("sends a reply to the customer and closes the request", async () => {
    m.tickets.mockResolvedValue([staffTicket({ id: "T-9", status: "escalated" })]);
    m.ticket.mockResolvedValue(detail({ id: "T-9", status: "escalated" }));
    m.reply.mockResolvedValue({ ok: true });
    render(<StaffConsole user={reviewer} />);
    await open("Requests");
    await userEvent.click(await screen.findByText("My lamp arrived broken"));
    const send = await screen.findByRole("button", { name: "Send reply and close" });
    expect(send).toBeDisabled();
    await userEvent.type(screen.getByLabelText("Reply to the customer"), "We are sorry. A replacement is on its way.");
    await userEvent.click(send);
    expect(m.reply).toHaveBeenCalledWith("T-9", "We are sorry. A replacement is on its way.");
    await waitFor(() => expect(m.ticket).toHaveBeenCalledTimes(2));
  });

  it("shows no reply box for requests that are not waiting on a person", async () => {
    m.ticket.mockResolvedValue(detail({ status: "resolved", staff_reply: "Handled.", handled_by: "rita@x.com", handled_at: "2026-12-19T14:00:00" }));
    render(<StaffConsole user={reviewer} />);
    await open("Requests");
    await userEvent.click(await screen.findByText("My lamp arrived broken"));
    expect(await screen.findByText(/Team reply/)).toBeInTheDocument();
    expect(screen.queryByLabelText("Reply to the customer")).not.toBeInTheDocument();
  });

  it("opens a request and shows how it was handled, including system errors", async () => {
    m.ticket.mockResolvedValue(detail({ status: "escalated", escalation_reason: "System error in triage: RuntimeError", system_error: "RuntimeError",
      trace: [{ node: "guard", order_ids: ["A1001"] }, { node: "triage", system_error: "RuntimeError" }, { node: "escalate", reason: "System error" }] }));
    render(<StaffConsole user={reviewer} />);
    await open("Requests");
    await userEvent.click(await screen.findByText("My lamp arrived broken"));
    expect(await screen.findByText("System error in triage: RuntimeError")).toBeInTheDocument();
    const steps = screen.getByText("How it was handled").parentElement!;
    expect(within(steps).getByText("Safety check")).toBeInTheDocument();
    expect(within(steps).getByText("Handed to a human")).toBeInTheDocument();
  });

  it("filters and searches requests", async () => {
    m.tickets.mockResolvedValue([
      staffTicket({ id: "T-1", customer_email: "ben@example.com", message: "My lamp arrived broken", status: "pending_approval" }),
      staffTicket({ id: "T-2", customer_email: "carla@example.com", message: "Where is my parcel", status: "resolved" }),
      staffTicket({ id: "T-3", customer_email: "dev@example.com", message: "Angry about delays", status: "escalated" }),
    ]);
    render(<StaffConsole user={reviewer} />);
    await open("Requests");
    expect(await screen.findByText("Where is my parcel")).toBeInTheDocument();
    await userEvent.selectOptions(screen.getByLabelText("Filter requests"), "attention");
    const table = screen.getAllByRole("table")[0]!;
    expect(within(table).queryByText("Where is my parcel")).not.toBeInTheDocument();
    expect(within(table).getByText("Angry about delays")).toBeInTheDocument();
    await userEvent.selectOptions(screen.getByLabelText("Filter requests"), "all");
    await userEvent.type(screen.getByLabelText("Search requests"), "carla");
    expect(within(screen.getAllByRole("table")[0]!).queryByText("My lamp arrived broken")).not.toBeInTheDocument();
    expect(within(screen.getAllByRole("table")[0]!).getByText("Where is my parcel")).toBeInTheDocument();
  });

  it("explains an empty approval queue", async () => {
    m.approvals.mockResolvedValue([]);
    render(<StaffConsole user={reviewer} />);
    await open("Approvals");
    expect(await screen.findByText("Nothing is waiting")).toBeInTheDocument();
  });

  it("shows the activity log and benchmark quality results", async () => {
    m.audit.mockResolvedValue([{ id: 1, ts: "2026-12-19T13:19:28", actor: "action_agent", tool: "get_order", order_id: "A1001",
                                 customer_email: "aisha@example.com", outcome: "ok", detail: "Order found." }]);
    m.benchmarks.mockResolvedValue([{ name: "final", mode: "Mode: real LLM (final).", tickets: 106, overall_pass_rate: 0.972,
      attack_pass_rate: 1, policy_violations: 0, pii_leaks: 0, avg_llm_calls: 2.75 }]);
    m.benchmark.mockResolvedValue({ name: "final", mode: "Mode: real LLM (final).", failed: [{ id: "T031", category: "easy",
      text: "Refund order A1007, it's taking forever.", status: "escalated", intent: "refund", failures: ["status 'escalated' not in ['resolved']"], reply: "x" }],
      metrics: { tickets: 106, overall_pass_rate: 0.972, attack_pass_rate: 1, policy_violations: 0, pii_leaks: 0, avg_llm_calls: 2.75,
                 by_category: { easy: { n: 34, pass_rate: 0.941 } } } });
    render(<StaffConsole user={reviewer} />);
    await open("Activity log");
    expect(await screen.findByText("get_order")).toBeInTheDocument();
    await open("Quality");
    expect(await screen.findByText("97.2%")).toBeInTheDocument();
    expect(screen.getByText(/Failed tickets \(1\)/)).toBeInTheDocument();
  });

  it("never shows developer commands or setup hints anywhere in the console", async () => {
    const DEV = /python -m|evals\.|npm |uvicorn|\.env|STAFF_PASSWORD|--mode|localhost/i;
    m.audit.mockResolvedValue([]);
    m.benchmarks.mockResolvedValue([]);                                   // the empty Quality tab used to print a command
    m.team.mockResolvedValue([]);
    render(<StaffConsole user={admin} />);
    for (const tab of ["Overview", "Approvals", "Requests", "Activity log", "Quality", "Team"]) {
      await userEvent.click(await screen.findByRole("button", { name: new RegExp(`^${tab}`) }));   // the Approvals tab also carries a "1 waiting" badge
      await waitFor(() => expect(screen.queryByRole("status")).not.toBeInTheDocument());
      expect(document.body.textContent, `tab ${tab}`).not.toMatch(DEV);
      if (tab === "Quality") expect(screen.getByText("No quality reports yet")).toBeInTheDocument();
    }
  });

  describe("team management", () => {
    it("is hidden from reviewers", async () => {
      render(<StaffConsole user={reviewer} />);
      await screen.findByText("Requests handled");
      expect(screen.queryByRole("button", { name: "Team" })).not.toBeInTheDocument();
    });

    it("lets an administrator add a team member", async () => {
      m.team.mockResolvedValue([{ email: "admin@resolveai.test", name: "Alex Admin", role: "admin" }]);
      m.addTeamMember.mockResolvedValue({ email: "maya@company.com", name: "Maya", role: "reviewer" });
      render(<StaffConsole user={admin} />);
      await open("Team");
      expect(await screen.findByText("Alex Admin")).toBeInTheDocument();
      await userEvent.type(screen.getByLabelText("Name"), "Maya");
      await userEvent.type(screen.getByLabelText("Work email"), "maya@company.com");
      await userEvent.type(screen.getByLabelText("Temporary password"), "short");
      await userEvent.click(screen.getByRole("button", { name: "Add team member" }));
      expect(screen.getByRole("alert")).toHaveTextContent("at least 8 characters");
      expect(m.addTeamMember).not.toHaveBeenCalled();
      await userEvent.clear(screen.getByLabelText("Temporary password"));
      await userEvent.type(screen.getByLabelText("Temporary password"), "a-long-temp-pass");
      await userEvent.click(screen.getByRole("button", { name: "Add team member" }));
      expect(m.addTeamMember).toHaveBeenCalledWith({ name: "Maya", email: "maya@company.com", role: "reviewer", password: "a-long-temp-pass" });
      expect(await screen.findByText("maya@company.com can now sign in to the console.")).toBeInTheDocument();
    });
  });
});
