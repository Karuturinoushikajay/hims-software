import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { RegisterPage } from "./RegisterPage";

function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

describe("RegisterPage", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("resets the form after the registration request resolves", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);
      const method = (init?.method || "GET").toUpperCase();
      if (url.includes("/auth/csrf")) return json({ csrfToken: "csrf" });
      if (url.includes("/patients/recent")) return json([]);
      if (url.includes("/patients/register") && method === "POST") {
        await new Promise((resolve) => setTimeout(resolve, 20));
        return json({
          uhid: "DHG/MR/000099",
          full_name: "Ada Lovelace",
          registration: { expires_on: "2027-01-01", bill: null },
        });
      }
      return json({});
    });

    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={client}>
        <RegisterPage />
      </QueryClientProvider>,
    );

    await userEvent.type(screen.getByLabelText(/first name/i), "Ada");
    await userEvent.type(screen.getByLabelText(/^mobile/i), "9811100099");
    await userEvent.click(screen.getByRole("button", { name: /register and collect fee/i }));

    expect(await screen.findByText("DHG/MR/000099")).toBeInTheDocument();
    expect(screen.getByLabelText(/first name/i)).toHaveValue("");
    expect(screen.queryByText(/null/i)).not.toBeInTheDocument();
  });
});
