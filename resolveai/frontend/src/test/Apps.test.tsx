import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError, api, setUnauthorizedHandler } from "../api";
import CustomerApp from "../CustomerApp";
import StaffApp from "../StaffApp";
import { admin, customer, reviewer, stats } from "./helpers";

vi.mock("../api", async () => {
  const { mockApi } = await import("./helpers");
  return { ...(await mockApi()), setUnauthorizedHandler: vi.fn() };
});
const m = api as unknown as Record<string, ReturnType<typeof vi.fn>>;
const handler = setUnauthorizedHandler as unknown as ReturnType<typeof vi.fn>;
const NO_DEV_TEXT = /tools online|admin key|reviewer name|demo account/i;

beforeEach(() => {
  vi.clearAllMocks();
  m.myTickets.mockResolvedValue([]);
  m.myOrders.mockResolvedValue([]);
  m.stats.mockResolvedValue(stats);
  m.tickets.mockResolvedValue([]);
  m.logout.mockResolvedValue({ ok: true });
  m.staffLogout.mockResolvedValue({ ok: true });
});

describe("CustomerApp (the customer portal)", () => {
  it("shows the customer sign-in to visitors who are not signed in", async () => {
    m.me.mockRejectedValue(new ApiError(401, "Please sign in to continue."));
    render(<CustomerApp />);
    expect(await screen.findByRole("heading", { name: "Welcome back" })).toBeInTheDocument();
    expect(document.body).not.toHaveTextContent(NO_DEV_TEXT);
  });

  it("shows the portal to a signed-in customer, and checks only the customer session", async () => {
    m.me.mockResolvedValue(customer);
    render(<CustomerApp />);
    expect(await screen.findByRole("heading", { name: "Hello, Aisha" })).toBeInTheDocument();
    expect(m.staffMe).not.toHaveBeenCalled();
    expect(screen.queryByText("Staff console")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Approvals" })).not.toBeInTheDocument();
    expect(document.body).not.toHaveTextContent(NO_DEV_TEXT);
  });

  it("signs out from the account menu", async () => {
    m.me.mockResolvedValue(customer);
    render(<CustomerApp />);
    await userEvent.click(await screen.findByRole("button", { name: /Aisha Khan/ }));
    await userEvent.click(screen.getByRole("menuitem", { name: "Sign out" }));
    expect(m.logout).toHaveBeenCalled();
    expect(m.staffLogout).not.toHaveBeenCalled();
    expect(await screen.findByRole("heading", { name: "Welcome back" })).toBeInTheDocument();
  });

  it("signs out locally even if the server cannot be reached", async () => {
    m.me.mockResolvedValue(customer);
    m.logout.mockRejectedValue(new ApiError(0, "offline"));
    render(<CustomerApp />);
    await userEvent.click(await screen.findByRole("button", { name: /Aisha Khan/ }));
    await userEvent.click(screen.getByRole("menuitem", { name: "Sign out" }));
    expect(await screen.findByRole("heading", { name: "Welcome back" })).toBeInTheDocument();
  });

  it("changes the password from the account menu", async () => {
    m.me.mockResolvedValue(customer);
    m.changePassword.mockResolvedValue({ ok: true });
    render(<CustomerApp />);
    await userEvent.click(await screen.findByRole("button", { name: /Aisha Khan/ }));
    await userEvent.click(screen.getByRole("menuitem", { name: "Change password" }));
    const dialog = screen.getByRole("dialog");
    await userEvent.type(screen.getByLabelText("Current password"), "old-password-1");
    await userEvent.type(screen.getByLabelText("New password"), "new-password-1");
    await userEvent.type(screen.getByLabelText("Repeat new password"), "different-one");
    await userEvent.click(screen.getByRole("button", { name: "Update password" }));
    expect(dialog).toHaveTextContent("do not match");
    expect(m.changePassword).not.toHaveBeenCalled();
    await userEvent.clear(screen.getByLabelText("Repeat new password"));
    await userEvent.type(screen.getByLabelText("Repeat new password"), "new-password-1");
    await userEvent.click(screen.getByRole("button", { name: "Update password" }));
    expect(m.changePassword).toHaveBeenCalledWith("old-password-1", "new-password-1");
    expect(await screen.findByText(/Password updated/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Done" }));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("shows why a password change was refused", async () => {
    m.me.mockResolvedValue(customer);
    m.changePassword.mockRejectedValue(new ApiError(400, "Your current password is incorrect."));
    render(<CustomerApp />);
    await userEvent.click(await screen.findByRole("button", { name: /Aisha Khan/ }));
    await userEvent.click(screen.getByRole("menuitem", { name: "Change password" }));
    await userEvent.type(screen.getByLabelText("Current password"), "wrong-pass-1");
    await userEvent.type(screen.getByLabelText("New password"), "new-password-1");
    await userEvent.type(screen.getByLabelText("Repeat new password"), "new-password-1");
    await userEvent.click(screen.getByRole("button", { name: "Update password" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("current password is incorrect");
  });

  it("closes the account menu with Escape", async () => {
    m.me.mockResolvedValue(customer);
    render(<CustomerApp />);
    await userEvent.click(await screen.findByRole("button", { name: /Aisha Khan/ }));
    expect(screen.getByRole("menu")).toBeInTheDocument();
    await userEvent.keyboard("{Escape}");
    expect(screen.queryByRole("menu")).not.toBeInTheDocument();
  });

  it("returns to sign-in with a notice when the session expires", async () => {
    m.me.mockResolvedValue(customer);
    render(<CustomerApp />);
    await screen.findByRole("heading", { name: "Hello, Aisha" });
    await waitFor(() => expect(handler).toHaveBeenCalled());
    const expire = handler.mock.calls.map((c) => c[0]).filter(Boolean).pop() as () => void;
    act(() => expire());
    expect(await screen.findByText(/session has ended/)).toBeInTheDocument();
  });
});

describe("StaffApp (the staff console)", () => {
  it("shows the staff sign-in, not the customer one", async () => {
    m.staffMe.mockRejectedValue(new ApiError(401, "Please sign in to continue."));
    render(<StaffApp />);
    expect(await screen.findByLabelText("Work email")).toBeInTheDocument();
    expect(screen.queryByRole("tab", { name: "Create account" })).not.toBeInTheDocument();
    expect(m.me).not.toHaveBeenCalled();
  });

  it("shows the console to a signed-in reviewer, and checks only the staff session", async () => {
    m.staffMe.mockResolvedValue(reviewer);
    render(<StaffApp />);
    expect(await screen.findByRole("heading", { name: "Operations" })).toBeInTheDocument();
    expect(screen.getAllByText("Staff console").length).toBeGreaterThan(0);
    expect(m.me).not.toHaveBeenCalled();
    expect(document.body).not.toHaveTextContent(NO_DEV_TEXT);
    expect(screen.queryByRole("button", { name: "Team" })).not.toBeInTheDocument();
  });

  it("does not print the role twice when the account's name is the role", async () => {
    m.staffMe.mockResolvedValue({ ...reviewer, name: "Reviewer" });
    render(<StaffApp />);
    const trigger = await screen.findByRole("button", { name: /Reviewer/ });
    expect(trigger.textContent?.match(/Reviewer/g)).toHaveLength(1);
  });

  it("still shows the role next to a real name", async () => {
    m.staffMe.mockResolvedValue(reviewer);
    render(<StaffApp />);
    const trigger = await screen.findByRole("button", { name: /Rita Reviewer/ });
    expect(trigger).toHaveTextContent("Rita ReviewerReviewer");
  });

  it("gives administrators the Team page", async () => {
    m.staffMe.mockResolvedValue(admin);
    render(<StaffApp />);
    expect(await screen.findByRole("button", { name: "Team" })).toBeInTheDocument();
  });

  it("signs out of the staff session only", async () => {
    m.staffMe.mockResolvedValue(reviewer);
    render(<StaffApp />);
    await userEvent.click(await screen.findByRole("button", { name: /Rita Reviewer/ }));
    await userEvent.click(screen.getByRole("menuitem", { name: "Sign out" }));
    expect(m.staffLogout).toHaveBeenCalled();
    expect(m.logout).not.toHaveBeenCalled();
    expect(await screen.findByLabelText("Work email")).toBeInTheDocument();
  });

  it("changes a staff password through the staff endpoint", async () => {
    m.staffMe.mockResolvedValue(reviewer);
    m.staffChangePassword.mockResolvedValue({ ok: true });
    render(<StaffApp />);
    await userEvent.click(await screen.findByRole("button", { name: /Rita Reviewer/ }));
    await userEvent.click(screen.getByRole("menuitem", { name: "Change password" }));
    await userEvent.type(screen.getByLabelText("Current password"), "old-password-1");
    await userEvent.type(screen.getByLabelText("New password"), "new-password-1");
    await userEvent.type(screen.getByLabelText("Repeat new password"), "new-password-1");
    await userEvent.click(screen.getByRole("button", { name: "Update password" }));
    expect(m.staffChangePassword).toHaveBeenCalledWith("old-password-1", "new-password-1");
    expect(m.changePassword).not.toHaveBeenCalled();
  });

  it("returns to the staff sign-in when the session expires", async () => {
    m.staffMe.mockResolvedValue(reviewer);
    render(<StaffApp />);
    await screen.findByRole("heading", { name: "Operations" });
    await waitFor(() => expect(handler).toHaveBeenCalled());
    const expire = handler.mock.calls.map((c) => c[0]).filter(Boolean).pop() as () => void;
    act(() => expire());
    expect(await screen.findByText(/session has ended/)).toBeInTheDocument();
    expect(screen.getByLabelText("Work email")).toBeInTheDocument();
  });
});
