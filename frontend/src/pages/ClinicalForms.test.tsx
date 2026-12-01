import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { LaboratoryPage } from "./LaboratoryPage";
import { RadiologyPage } from "./RadiologyPage";

function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

function renderPage(node: ReactNode) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={client}>{node}</QueryClientProvider>);
}

describe("lab and radiology result forms", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("shows lab result fields and saved values from the order item", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.includes("/laboratory/catalog")) {
        return json({
          tests: [
            {
              id: "t1",
              code: "CBC",
              name: "CBC",
              department: "HEMATOLOGY",
              price: "350.00",
              fields: [],
              is_outsourced: false,
            },
          ],
          packages: [],
          reagents: [],
          departments: [],
          critical: [],
        });
      }
      if (url.includes("/laboratory/worklist")) {
        return json([
          {
            id: "i1",
            test_id: "t1",
            test_code: "CBC",
            test_name: "Complete blood count",
            department: "HEMATOLOGY",
            status: "RESULTED",
            barcode: "L1-01",
            has_critical: true,
            has_delta: false,
            lab_no: "L1",
            order_id: "o1",
            patient_name: "Ana",
            uhid: "U1",
            fields: [
              {
                id: "f1",
                name: "Hemoglobin",
                field_type: "QUANTITATIVE",
                unit: "g/dL",
                ranges: [{ low: "12.0", high: "15.0", qualitative_normal: "" }],
              },
            ],
            results: [
              {
                field_id: "f1",
                field: "Hemoglobin",
                value_text: "6.5",
                value_numeric: "6.5",
                flag: "CRITICAL",
              },
            ],
          },
        ]);
      }
      if (url.includes("/laboratory/orders")) return json([]);
      return json({});
    });

    renderPage(<LaboratoryPage />);
    await userEvent.click(await screen.findByRole("button", { name: "Worklist" }));
    await userEvent.click(await screen.findByText(/complete blood count/i));
    expect(await screen.findByLabelText(/hemoglobin/i)).toHaveValue("6.5");
    expect(screen.getByText(/ref: 12.0/i)).toBeInTheDocument();
  });

  it("fills radiology findings from the study template instead of leaving them blank", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.includes("/radiology/catalog")) {
        return json({ tests: [], templates: [], consumables: [], departments: [] });
      }
      if (url.includes("/radiology/orders/o1")) {
        return json({
          id: "o1",
          rad_no: "R1",
          patient_name: "Ana",
          uhid: "U1",
          bill: null,
          items: [
            {
              id: "i1",
              test_id: "t1",
              test_code: "CXR",
              test_name: "Chest X-ray PA",
              department: "RADIOLOGY",
              status: "COMPLETED",
              scheduled_at: null,
              slot_label: "",
              pacs_url: "",
              report: null,
              templates: [
                {
                  id: "tpl",
                  code: "CXR_NORMAL",
                  name: "Normal chest",
                  findings_template: "The lung fields are clear.",
                  impression_template: "No significant abnormality.",
                  test_id: "t1",
                },
              ],
            },
          ],
        });
      }
      if (url.includes("/radiology/worklist")) {
        return json([
          {
            id: "i1",
            test_id: "t1",
            test_code: "CXR",
            test_name: "Chest X-ray PA",
            department: "RADIOLOGY",
            status: "COMPLETED",
            scheduled_at: null,
            slot_label: "",
            pacs_url: "",
            rad_no: "R1",
            order_id: "o1",
            patient_name: "Ana",
            uhid: "U1",
            report: null,
            templates: [
              {
                id: "tpl",
                code: "CXR_NORMAL",
                name: "Normal chest",
                findings_template: "The lung fields are clear.",
                impression_template: "No significant abnormality.",
                test_id: "t1",
              },
            ],
          },
        ]);
      }
      if (url.includes("/radiology/")) return json([]);
      return json({});
    });

    renderPage(<RadiologyPage />);
    await userEvent.click(await screen.findByRole("button", { name: "Worklist" }));
    await userEvent.click(await screen.findByText(/chest x-ray pa/i));
    expect(await screen.findByLabelText(/findings/i)).toHaveValue("The lung fields are clear.");
    expect(screen.getByLabelText(/impression/i)).toHaveValue("No significant abnormality.");
  });
});
