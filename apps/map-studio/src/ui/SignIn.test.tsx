import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { SignIn } from "./SignIn";

describe("sign in", () => {
  it("shows the server's message on a wrong password", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(
        async () =>
          new Response(
            JSON.stringify({ detail: "wrong user name or password" }),
            { status: 401 },
          ),
      ),
    );
    render(<SignIn onSignedIn={async () => {}} />);
    fireEvent.change(screen.getByLabelText("User name"), {
      target: { value: "ada" },
    });
    fireEvent.change(screen.getByLabelText("Password"), {
      target: { value: "nope" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("alert")).toHaveProperty(
      "textContent",
      "wrong user name or password",
    );
    vi.unstubAllGlobals();
  });
});
