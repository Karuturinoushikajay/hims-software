import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import "@/i18n";
import { LoginPage } from "./LoginPage";

function renderLogin(onLoggedIn = vi.fn()) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <LoginPage onLoggedIn={onLoggedIn} />
    </QueryClientProvider>,
  );
}

describe("LoginPage", () => {
  it("renders username and password fields", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify({ demo_mode: false, message: "" }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );
    const onLoggedIn = vi.fn();
    renderLogin(onLoggedIn);
    expect(screen.getByLabelText(/username/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/password/i)).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText(/username/i), "facadmin");
    expect(screen.getByLabelText(/username/i)).toHaveValue("facadmin");
  });
});
