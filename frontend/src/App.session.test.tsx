import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import "@/i18n";
import type { Me } from "@/lib/api";
import App from "./App";

const admin: Me = {
  id: "admin-id",
  username: "admin",
  first_name: "Ada",
  last_name: "Admin",
  email: "",
  phone: "",
  totp_enabled: false,
  pending_2fa_setup: false,
  is_superuser: true,
  active_facility_id: "fac",
  roles: ["SUPER_ADMIN"],
  screens: [{ id: "home", code: "home", module: "home", name: "Home", route: "/" }],
  memberships: [
    {
      facility_id: "fac",
      facility_code: "DMSH",
      facility_name: "Demo",
      role_code: "SUPER_ADMIN",
      role_name: "Super",
    },
  ],
};

function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

describe("session cache", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("drops the previous user's queries on logout", async () => {
    let loggedIn = true;
    const calls: string[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);
      const method = (init?.method || "GET").toUpperCase();
      calls.push(`${method} ${url}`);
      if (url.includes("/auth/csrf")) return json({ csrfToken: "csrf" });
      if (url.includes("/auth/logout") && method === "POST") {
        loggedIn = false;
        return json({ ok: true });
      }
      if (url.includes("/auth/me")) {
        return loggedIn ? json(admin) : json({ message: "Authentication required." }, 401);
      }
      if (url.includes("/demo")) return json({ demo_mode: false, message: "" });
      return json({});
    });

    const client = new QueryClient({
      defaultOptions: { queries: { retry: false, staleTime: Infinity } },
    });
    client.setQueryData(["me"], admin);
    client.setQueryData(["accounting-trial"], { rows: [{ account_name: "Admin only" }] });

    render(
      <QueryClientProvider client={client}>
        <MemoryRouter>
          <App />
        </MemoryRouter>
      </QueryClientProvider>,
    );

    fireEvent.click(await screen.findByRole("button", { name: /sign out/i }));
    await waitFor(() => {
      expect(calls.some((call) => call.includes("/auth/logout"))).toBe(true);
    });
    await waitFor(() => {
      expect(client.getQueryData(["accounting-trial"])).toBeUndefined();
      expect(client.getQueryData(["me"])).toBeUndefined();
    });
    expect(await screen.findByLabelText(/username/i)).toBeInTheDocument();
  });
});
