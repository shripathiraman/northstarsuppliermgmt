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
});
