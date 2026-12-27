import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError, api } from "../api";
import CustomerPortal from "../pages/CustomerPortal";
import { customer, myTicket, order } from "./helpers";

vi.mock("../api", async () => (await import("./helpers")).mockApi());
const m = api as unknown as Record<string, ReturnType<typeof vi.fn>>;

describe("CustomerPortal", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    m.myTickets.mockResolvedValue([myTicket()]);
    m.myOrders.mockResolvedValue([order]);
  });
  afterEach(() => vi.useRealTimers());

  it("greets the customer and shows their requests and orders", async () => {
    render(<CustomerPortal user={customer} />);
    expect(screen.getByRole("heading", { name: "Hello, Aisha" })).toBeInTheDocument();
    expect(await screen.findByText(myTicket().reply)).toBeInTheDocument();
    expect(screen.getByText("Resolved")).toBeInTheDocument();
    expect(await screen.findByText("Wireless mouse")).toBeInTheDocument();
  });

  it("has no email field: who you are comes from signing in", async () => {
    render(<CustomerPortal user={customer} />);
    await screen.findByText(myTicket().reply);
    expect(screen.queryByLabelText(/email/i)).not.toBeInTheDocument();
  });

  it("starts with an empty message box and never writes in it by itself", async () => {
    render(<CustomerPortal user={customer} />);
    await screen.findByText(myTicket().reply);
    expect(screen.getByLabelText("How can we help?")).toHaveValue("");
  });

  it("sends the request and refreshes the list", async () => {
    m.submitTicket.mockResolvedValue({ ticket_id: "T-new", status: "resolved", reply: "ok" });
    render(<CustomerPortal user={customer} />);
    await screen.findByText(myTicket().reply);
    const send = screen.getByRole("button", { name: "Send request" });
    expect(send).toBeDisabled();
    await userEvent.type(screen.getByLabelText("How can we help?"), "  Where is my order A1001?  ");
    await userEvent.click(send);
    expect(m.submitTicket).toHaveBeenCalledWith("Where is my order A1001?");
    await waitFor(() => expect(m.myTickets).toHaveBeenCalledTimes(2));
    expect(screen.getByLabelText("How can we help?")).toHaveValue("");
  });

  it("shows an error and keeps the text when sending fails", async () => {
    m.submitTicket.mockRejectedValue(new ApiError(503, "The assistant is temporarily unavailable. Please try again in a moment."));
    render(<CustomerPortal user={customer} />);
    await userEvent.type(screen.getByLabelText("How can we help?"), "Refund A1001");
    await userEvent.click(screen.getByRole("button", { name: "Send request" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("temporarily unavailable");
    expect(screen.getByLabelText("How can we help?")).toHaveValue("Refund A1001");
  });

  it("'Ask about this order' fills in the order number when the customer clicks it", async () => {
    render(<CustomerPortal user={customer} />);
    await userEvent.click(await screen.findByRole("button", { name: "Ask about order A1001" }));
    const box = screen.getByLabelText("How can we help?");
    expect(box).toHaveValue("Order A1001: ");
    expect(box).toHaveFocus();
    await userEvent.type(box, "it arrived broken");
    expect(box).toHaveValue("Order A1001: it arrived broken");
  });

  it("suggests the customer's own order number, never an invented one", async () => {
    m.myOrders.mockResolvedValue([{ ...order, id: "N4821" }]);
    render(<CustomerPortal user={customer} />);
    await screen.findByText("Wireless mouse");
    expect(screen.getByLabelText("How can we help?")).toHaveAttribute("placeholder", expect.stringContaining("for example N4821"));
    expect(screen.getByLabelText("How can we help?").getAttribute("placeholder")).not.toContain("A1001");
  });

  it("gives no example order number when the customer has no orders", async () => {
    m.myOrders.mockResolvedValue([]);
    render(<CustomerPortal user={customer} />);
    await screen.findByText("No orders yet");
    expect(screen.getByLabelText("How can we help?")).toHaveAttribute("placeholder", expect.not.stringContaining("for example"));
  });

  it("tells the customer how to answer when more information is needed", async () => {
    m.myTickets.mockResolvedValue([myTicket({ status: "needs_info", reply: "Could you share your order number?" })]);
    render(<CustomerPortal user={customer} />);
    expect(await screen.findByText("We need more information")).toBeInTheDocument();
    expect(screen.getByText(/Send a new request below/)).toBeInTheDocument();
    expect(screen.getByText(/Send a new request below/).textContent).not.toMatch(/A1001/);
  });

  it("shows the reply from a person, clearly labelled", async () => {
    m.myTickets.mockResolvedValue([myTicket({ staff_reply: "Refund approved. Sorry about the lamp!", handled_at: "2026-12-19T14:00:00" })]);
    render(<CustomerPortal user={customer} />);
    expect(await screen.findByText("Refund approved. Sorry about the lamp!")).toBeInTheDocument();
    expect(screen.getByText(/Reply from our team/)).toBeInTheDocument();
    expect(screen.queryByText(/will appear here/)).not.toBeInTheDocument();
  });

  it("says a person is on it while a request is waiting", async () => {
    m.myTickets.mockResolvedValue([myTicket({ status: "pending_approval" })]);
    render(<CustomerPortal user={customer} />);
    expect(await screen.findByText("In review")).toBeInTheDocument();
    expect(screen.getByText(/Their reply will appear here/)).toBeInTheDocument();
  });

  it("refreshes by itself while a request waits for a person, and stops when nothing waits", async () => {
    vi.useFakeTimers();
    m.myTickets.mockResolvedValue([myTicket({ status: "escalated" })]);
    render(<CustomerPortal user={customer} />);
    await act(async () => { await vi.advanceTimersByTimeAsync(0); });
    expect(m.myTickets).toHaveBeenCalledTimes(1);
    await act(async () => { await vi.advanceTimersByTimeAsync(15000); });
    expect(m.myTickets).toHaveBeenCalledTimes(2);
    m.myTickets.mockResolvedValue([myTicket({ status: "resolved", staff_reply: "Done." })]);
    await act(async () => { await vi.advanceTimersByTimeAsync(15000); });
    expect(m.myTickets).toHaveBeenCalledTimes(3);
    await act(async () => { await vi.advanceTimersByTimeAsync(60000); });
    expect(m.myTickets).toHaveBeenCalledTimes(3);                      // nothing waits any more
  });

  it("does not poll when everything is already resolved", async () => {
    vi.useFakeTimers();
    render(<CustomerPortal user={customer} />);
    await act(async () => { await vi.advanceTimersByTimeAsync(0); });
    await act(async () => { await vi.advanceTimersByTimeAsync(60000); });
    expect(m.myTickets).toHaveBeenCalledTimes(1);
  });

  it("uses customer-friendly wording and never shows internal details", async () => {
    m.myTickets.mockResolvedValue([myTicket({ status: "escalated" })]);
    render(<CustomerPortal user={customer} />);
    expect(await screen.findByText("With our team")).toBeInTheDocument();
    expect(screen.queryByText(/escalated/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/trace|admin key|tools online|demo/i)).not.toBeInTheDocument();
  });

  it("shows friendly empty states", async () => {
    m.myTickets.mockResolvedValue([]);
    m.myOrders.mockResolvedValue([]);
    render(<CustomerPortal user={customer} />);
    expect(await screen.findByText("No requests yet")).toBeInTheDocument();
    expect(await screen.findByText("No orders yet")).toBeInTheDocument();
  });

  it("is honest that this is a prototype", async () => {
    render(<CustomerPortal user={customer} />);
    expect(await screen.findByText(/prototype/i)).toBeInTheDocument();
  });
});
