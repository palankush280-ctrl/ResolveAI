import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError, api } from "../api";
import StaffLogin from "../pages/StaffLogin";
import { reviewer } from "./helpers";

vi.mock("../api", async () => (await import("./helpers")).mockApi());
const m = api as unknown as Record<string, ReturnType<typeof vi.fn>>;

describe("StaffLogin", () => {
  beforeEach(() => vi.clearAllMocks());

  it("signs a staff member in through the staff endpoint, never the customer one", async () => {
    m.staffLogin.mockResolvedValue(reviewer);
    const onSignedIn = vi.fn();
    render(<StaffLogin onSignedIn={onSignedIn} />);
    await userEvent.type(screen.getByLabelText("Work email"), "reviewer@resolveai.test");
    await userEvent.type(screen.getByLabelText("Password"), "a-staff-password");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(m.staffLogin).toHaveBeenCalledWith("reviewer@resolveai.test", "a-staff-password");
    expect(m.login).not.toHaveBeenCalled();
    expect(onSignedIn).toHaveBeenCalledWith(reviewer);
  });

  it("has no way to create an account and shows no credentials", () => {
    render(<StaffLogin onSignedIn={vi.fn()} />);
    expect(screen.queryByText(/create account|sign up|register/i)).not.toBeInTheDocument();
    expect(screen.queryByRole("tab")).not.toBeInTheDocument();
    expect(document.body).not.toHaveTextContent(/demo|STAFF_PASSWORD|@resolveai\.test/i);
  });

  it("shows a refusal, for example when a customer tries to sign in here", async () => {
    m.staffLogin.mockRejectedValue(new ApiError(403, "This sign-in is for staff only."));
    render(<StaffLogin onSignedIn={vi.fn()} />);
    await userEvent.type(screen.getByLabelText("Work email"), "aisha@example.com");
    await userEvent.type(screen.getByLabelText("Password"), "whatever-1");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("staff only");
  });

  it("points customers to their own portal", () => {
    render(<StaffLogin onSignedIn={vi.fn()} />);
    expect(screen.getByRole("link", { name: "Go to the customer portal" })).toHaveAttribute("href", "/");
  });

  it("checks the form first", async () => {
    render(<StaffLogin onSignedIn={vi.fn()} />);
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(screen.getByRole("alert")).toHaveTextContent("work email");
    expect(m.staffLogin).not.toHaveBeenCalled();
  });
});
