import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError, api } from "../api";
import CustomerLogin from "../pages/CustomerLogin";
import { customer } from "./helpers";

vi.mock("../api", async () => (await import("./helpers")).mockApi());
const m = api as unknown as Record<string, ReturnType<typeof vi.fn>>;

describe("CustomerLogin", () => {
  beforeEach(() => vi.clearAllMocks());

  it("signs a customer in", async () => {
    m.login.mockResolvedValue(customer);
    const onSignedIn = vi.fn();
    render(<CustomerLogin onSignedIn={onSignedIn} />);
    await userEvent.type(screen.getByLabelText("Email"), "aisha@example.com");
    await userEvent.type(screen.getByLabelText("Password"), "my-password");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(m.login).toHaveBeenCalledWith("aisha@example.com", "my-password");
    expect(onSignedIn).toHaveBeenCalledWith(customer);
  });

  it("shows no demo accounts or credentials of any kind", () => {
    render(<CustomerLogin onSignedIn={vi.fn()} />);
    expect(document.body).not.toHaveTextContent(/demo|example\.com|STAFF_PASSWORD|reviewer@/i);
    expect(screen.queryByText(/sample orders/i)).not.toBeInTheDocument();     // only mentioned when signing up
  });

  it("shows the server's error and stays on the page", async () => {
    m.login.mockRejectedValue(new ApiError(401, "Incorrect email or password."));
    const onSignedIn = vi.fn();
    render(<CustomerLogin onSignedIn={onSignedIn} />);
    await userEvent.type(screen.getByLabelText("Email"), "aisha@example.com");
    await userEvent.type(screen.getByLabelText("Password"), "wrong-password");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Incorrect email or password.");
    expect(onSignedIn).not.toHaveBeenCalled();
  });

  it("explains that staff sign in somewhere else", async () => {
    render(<CustomerLogin onSignedIn={vi.fn()} />);
    expect(screen.getByRole("link", { name: "Go to the staff console" })).toHaveAttribute("href", "/console/");
  });

  it("checks the form before calling the server", async () => {
    render(<CustomerLogin onSignedIn={vi.fn()} />);
    await userEvent.type(screen.getByLabelText("Email"), "not-an-email");
    await userEvent.type(screen.getByLabelText("Password"), "x");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(screen.getByRole("alert")).toHaveTextContent("valid email");
    expect(m.login).not.toHaveBeenCalled();
  });

  it("lets a new customer create an account with their own email", async () => {
    m.signup.mockResolvedValue({ ...customer, email: "me@mail.com", name: "Me" });
    render(<CustomerLogin onSignedIn={vi.fn()} />);
    await userEvent.click(screen.getByRole("tab", { name: "Create account" }));
    expect(screen.getByText(/sample orders so you can try/)).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText(/Full name/), "Me");
    await userEvent.type(screen.getByLabelText("Email"), "me@mail.com");
    await userEvent.type(screen.getByLabelText("Password"), "short");
    await userEvent.click(screen.getByRole("button", { name: "Create account" }));
    expect(screen.getByRole("alert")).toHaveTextContent("at least 8 characters");
    expect(m.signup).not.toHaveBeenCalled();
    await userEvent.clear(screen.getByLabelText("Password"));
    await userEvent.type(screen.getByLabelText("Password"), "long-enough-pass");
    await userEvent.click(screen.getByRole("button", { name: "Create account" }));
    expect(m.signup).toHaveBeenCalledWith("me@mail.com", "long-enough-pass", "Me");
  });

  it("shows the session notice after being signed out", () => {
    render(<CustomerLogin notice="Your session has ended. Please sign in again." onSignedIn={vi.fn()} />);
    expect(screen.getByRole("status")).toHaveTextContent("session has ended");
  });
});
