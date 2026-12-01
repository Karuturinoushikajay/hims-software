import { useMutation, useQuery } from "@tanstack/react-query";
import { FormEvent, useMemo, useState } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { api, ensureCsrf } from "@/lib/api";

type ReportDef = {
  code: string;
  name: string;
  category: string;
  description: string;
  parameters_schema: { name: string; type: string; optional?: boolean }[];
};

type Result = {
  columns: string[];
  rows: (string | number)[][];
  meta: Record<string, unknown>;
  row_count: number;
};

export function ReportsPage() {
  const catalog = useQuery({
    queryKey: ["reports-catalog"],
    queryFn: () => api<ReportDef[]>("/reports/catalog"),
  });
  const [code, setCode] = useState("collection_summary");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [accountId, setAccountId] = useState("");
  const [result, setResult] = useState<Result | null>(null);
  const [error, setError] = useState<string | null>(null);

  const selected = useMemo(
    () => catalog.data?.find((r) => r.code === code) ?? null,
    [catalog.data, code],
  );

  const run = useMutation({
    mutationFn: async (format: "json" | "csv" | "pdf") => {
      const params: Record<string, string> = {};
      if (dateFrom) params.date_from = dateFrom;
      if (dateTo) {
        params.date_to = dateTo;
        params.as_of = dateTo;
      }
      if (dateFrom && !dateTo) params.date = dateFrom;
      if (accountId) params.account_id = accountId;
      if (format === "json") {
        return api<Result>(`/reports/run/${code}`, { method: "POST", json: { params, format } });
      }
      const res = await api<Blob>(`/reports/run/${code}`, {
        method: "POST",
        json: { params, format },
        raw: true,
      } as never);
      return res;
    },
    onSuccess: (data, format) => {
      setError(null);
      if (format === "json") {
        setResult(data as Result);
        return;
      }
    },
    onError: (err: Error) => setError(err.message),
  });

  async function exportFile(format: "csv" | "pdf") {
    setError(null);
    const params: Record<string, string> = {};
    if (dateFrom) params.date_from = dateFrom;
    if (dateTo) {
      params.date_to = dateTo;
      params.as_of = dateTo;
    }
    if (dateFrom && !dateTo) params.date = dateFrom;
    if (accountId) params.account_id = accountId;
    try {
      const token = await ensureCsrf();
      const res = await fetch(`/api/v1/reports/run/${code}`, {
        method: "POST",
        credentials: "include",
        headers: {
          "Content-Type": "application/json",
          "X-CSRFToken": token,
        },
        body: JSON.stringify({ params, format }),
      });
      if (!res.ok) throw new Error(`Export failed (${res.status})`);
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${code}.${format === "csv" ? "csv" : "pdf"}`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Export failed");
    }
  }

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    run.mutate("json");
  }

  const byCategory = useMemo(() => {
    const map = new Map<string, ReportDef[]>();
    for (const row of catalog.data || []) {
      const list = map.get(row.category) || [];
      list.push(row);
      map.set(row.category, list);
    }
    return [...map.entries()];
  }, [catalog.data]);

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-semibold">Reports</h1>
        <p className="text-sm text-slate-500">Parameterized operational and accounting reports</p>
      </div>
      <div className="grid gap-4 lg:grid-cols-[280px_1fr]">
        <Card>
          <CardHeader>
            <CardTitle>Catalog</CardTitle>
          </CardHeader>
          <CardContent className="max-h-[70vh] space-y-3 overflow-auto text-sm">
            {byCategory.map(([category, rows]) => (
              <div key={category}>
                <div className="mb-1 text-xs font-semibold uppercase tracking-wide text-slate-500">
                  {category}
                </div>
                <ul className="space-y-1">
                  {rows.map((r) => (
                    <li key={r.code}>
                      <button
                        type="button"
                        className={`w-full rounded px-2 py-1 text-left ${
                          code === r.code ? "bg-brand-50 text-brand-800" : "hover:bg-slate-50"
                        }`}
                        onClick={() => setCode(r.code)}
                      >
                        {r.name}
                      </button>
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </CardContent>
        </Card>

        <div className="space-y-4">
          <Card>
            <CardHeader>
              <CardTitle>{selected?.name || code}</CardTitle>
            </CardHeader>
            <CardContent>
              <p className="mb-3 text-sm text-slate-600">{selected?.description}</p>
              <form className="flex flex-wrap items-end gap-3" onSubmit={onSubmit}>
                <div>
                  <Label htmlFor="from">From</Label>
                  <Input id="from" type="date" value={dateFrom} onChange={(e) => setDateFrom(e.target.value)} />
                </div>
                <div>
                  <Label htmlFor="to">To / as of</Label>
                  <Input id="to" type="date" value={dateTo} onChange={(e) => setDateTo(e.target.value)} />
                </div>
                {selected?.parameters_schema.some((p) => p.name === "account_id") && (
                  <div className="min-w-64 flex-1">
                    <Label htmlFor="account">Account id</Label>
                    <Input
                      id="account"
                      value={accountId}
                      onChange={(e) => setAccountId(e.target.value)}
                      placeholder="Required for ledger"
                    />
                  </div>
                )}
                <Button type="submit" disabled={run.isPending}>
                  Run
                </Button>
                <Button type="button" variant="outline" onClick={() => void exportFile("csv")}>
                  Excel/CSV
                </Button>
                <Button type="button" variant="outline" onClick={() => void exportFile("pdf")}>
                  PDF
                </Button>
              </form>
              {error && <p className="mt-2 text-sm text-red-600">{error}</p>}
            </CardContent>
          </Card>

          {result && (
            <Card>
              <CardHeader>
                <CardTitle>
                  Result · {result.row_count} row{result.row_count === 1 ? "" : "s"}
                </CardTitle>
              </CardHeader>
              <CardContent className="overflow-auto">
                <table className="min-w-full text-left text-sm">
                  <thead>
                    <tr className="border-b">
                      {result.columns.map((c) => (
                        <th key={c} className="px-2 py-1 font-medium text-slate-600">
                          {c}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {result.rows.map((row, idx) => (
                      <tr key={idx} className="border-b border-slate-100">
                        {row.map((cell, i) => (
                          <td key={i} className="px-2 py-1 whitespace-nowrap">
                            {String(cell)}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </CardContent>
            </Card>
          )}
        </div>
      </div>
    </div>
  );
}
