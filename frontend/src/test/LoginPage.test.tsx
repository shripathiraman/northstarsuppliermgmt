import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { ApiError } from "../api";
import * as api from "../api";
import { LoginPage } from "../pages/LoginPage";

describe("LoginPage (S1)", () => {
  it("submits credentials and calls onLoginSuccess (AC-1.1)", async () => {
    const user = userEvent.setup();
    const mockUser: api.UserSummary = {
      id: "u1",
      full_name: "Meera Iyer",
      email: "meera.iyer@northstar.test",
      role: "PROCUREMENT",
      department: "Procurement",
    };
    const loginSpy = vi.spyOn(api, "login").mockResolvedValueOnce({
      access_token: "jwt-token",
      token_type: "bearer",
      expires_in: 900,
      user: mockUser,
    });
    const onSuccess = vi.fn();

    render(<LoginPage sessionNotice={null} onLoginSuccess={onSuccess} />);

    await user.type(screen.getByLabelText("Work email"), "meera.iyer@northstar.test");
    await user.type(screen.getByLabelText("Password"), "Northstar#2026");
    await user.click(screen.getByRole("button", { name: "Sign in" }));

    await waitFor(() => expect(onSuccess).toHaveBeenCalledWith(mockUser));
    expect(loginSpy).toHaveBeenCalledWith({
      email: "meera.iyer@northstar.test",
      password: "Northstar#2026",
    });
    loginSpy.mockRestore();
  });

  it("renders error banner on wrong password and displays expired session notice (AC-1.4, AC-1.5)", async () => {
    const user = userEvent.setup();
    const loginSpy = vi
      .spyOn(api, "login")
      .mockRejectedValueOnce(new ApiError(401, "UNAUTHORIZED", "Email or password is incorrect."));

    render(
      <LoginPage
        sessionNotice="Your session has expired – please sign in again"
        onLoginSuccess={vi.fn()}
      />,
    );

    expect(screen.getByRole("alert")).toHaveTextContent(
      "Your session has expired – please sign in again",
    );

    await user.type(screen.getByLabelText("Work email"), "meera.iyer@northstar.test");
    await user.type(screen.getByLabelText("Password"), "bad");
    await user.click(screen.getByRole("button", { name: "Sign in" }));

    await waitFor(() =>
      expect(screen.getByRole("alert")).toHaveTextContent("Email or password is incorrect."),
    );
    loginSpy.mockRestore();
  });

  it("validates email format inline and displays backend email validation errors", async () => {
    const user = userEvent.setup();
    const loginSpy = vi.spyOn(api, "login");

    render(<LoginPage sessionNotice={null} onLoginSuccess={vi.fn()} />);

    const emailInput = screen.getByLabelText("Work email");
    await user.type(emailInput, "invalid@nodot");
    await user.type(screen.getByLabelText("Password"), "Northstar#2026");
    await user.click(screen.getByRole("button", { name: "Sign in" }));

    expect(loginSpy).not.toHaveBeenCalled();
    expect(emailInput).toHaveAttribute("aria-invalid", "true");
    expect(screen.getByRole("alert")).toHaveTextContent(
      "Please enter a valid email address",
    );

    // Fix client format and simulate backend 422 email detail response
    loginSpy.mockRejectedValueOnce(
      new ApiError(422, "VALIDATION_ERROR", "Invalid email format from API.", [
        { field: "email", issue: "Invalid email format from API." },
      ]),
    );

    await user.clear(emailInput);
    await user.type(emailInput, "meera.iyer@northstar.test");
    await user.click(screen.getByRole("button", { name: "Sign in" }));

    await waitFor(() =>
      expect(screen.getByRole("alert")).toHaveTextContent("Invalid email format from API."),
    );
    loginSpy.mockRestore();
  });

  it("displays inline mandatory errors when Work email or Password are left blank on blur", async () => {
    const user = userEvent.setup();
    render(<LoginPage sessionNotice={null} onLoginSuccess={vi.fn()} />);

    const emailInput = screen.getByLabelText("Work email");
    const passwordInput = screen.getByLabelText("Password");

    await user.click(emailInput);
    await user.tab();
    expect(emailInput).toHaveAttribute("aria-invalid", "true");
    expect(screen.getByText("Work email is required.")).toBeInTheDocument();

    await user.click(passwordInput);
    await user.tab();
    expect(passwordInput).toHaveAttribute("aria-invalid", "true");
    expect(screen.getByText("Password is required.")).toBeInTheDocument();
  });
});
