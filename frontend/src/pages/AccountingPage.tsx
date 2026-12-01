import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FormEvent, useState } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { api } from "@/lib/api";

type Account = {
  id: string;
  code: string;
  name: string;
  nature: string;
  head_name: string;
};

type Voucher = {
  id: string;
  voucher_no: string;
  kind: string;
  voucher_date: string;
  narration: string;
  total_debit: string;
  total_credit: string;
};

type Trial = {
  as_of: string;
  rows: { account_code: string; account_name: string; nature: string; debit: string; credit: string }[];
  total_debit: string;
  total_credit: string;
  balanced: boolean;
};

export function AccountingPage() {
  const qc = useQueryClient();
  const [debitAccount, setDebitAccount] = useState("");
  const [creditAccount, setCreditAccount] = useState("");
  const [amount, setAmount] = useState("100.00");
  const [narration, setNarration] = useState("Manual receipt");
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const accounts = useQuery({
    queryKey: ["accounting-accounts"],
    queryFn: () => api<Account[]>("/accounting/accounts"),
  });
  const vouchers = useQuery({
    queryKey: ["accounting-vouchers"],
    queryFn: () => api<Voucher[]>("/accounting/vouchers"),
  });
  const trial = useQuery({
    queryKey: ["accounting-trial"],
    queryFn: () => api<Trial>("/accounting/trial-balance"),
  });

  const post = useMutation({
    mutationFn: () =>
      api<Voucher>("/accounting/vouchers", {
        method: "POST",
        json: {
          kind: "RECEIPT",
          narration,
          lines: [
            { account_id: debitAccount, debit: amount, credit: "0" },
            { account_id: creditAccount, debit: "0", credit: amount },
          ],
        },
      }),
    onSuccess: (row) => {
      setMessage(`Posted ${row.voucher_no}`);
      setError(null);
      void qc.invalidateQueries({ queryKey: ["accounting-vouchers"] });
      void qc.invalidateQueries({ queryKey: ["accounting-trial"] });
    },
    onError: (err: Error) => {
      setError(err.message);
      setMessage(null);
    },
  });

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    post.mutate();
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold">Accounts</h1>
          <p className="text-sm text-slate-500">Chart of accounts, vouchers, trial balance, Tally export</p>
        </div>
        <a className="text-sm text-brand-700 underline" href="/api/v1/accounting/tally-export">
          Download Tally CSV
        </a>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Post voucher</CardTitle>
          </CardHeader>
          <CardContent>
            <form className="space-y-3" onSubmit={onSubmit}>
              <div>
                <Label htmlFor="debit">Debit account</Label>
                <select
                  id="debit"
                  className="w-full rounded-md border px-3 py-2 text-sm"
                  value={debitAccount}
                  onChange={(e) => setDebitAccount(e.target.value)}
                  required
                >
                  <option value="">Select…</option>
                  {(accounts.data || []).map((a) => (
                    <option key={a.id} value={a.id}>
                      {a.code} · {a.name}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <Label htmlFor="credit">Credit account</Label>
                <select
                  id="credit"
                  className="w-full rounded-md border px-3 py-2 text-sm"
                  value={creditAccount}
                  onChange={(e) => setCreditAccount(e.target.value)}
                  required
                >
                  <option value="">Select…</option>
                  {(accounts.data || []).map((a) => (
                    <option key={a.id} value={a.id}>
                      {a.code} · {a.name}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <Label htmlFor="amount">Amount</Label>
                <Input id="amount" value={amount} onChange={(e) => setAmount(e.target.value)} />
              </div>
              <div>
                <Label htmlFor="narration">Narration</Label>
                <Input id="narration" value={narration} onChange={(e) => setNarration(e.target.value)} />
              </div>
              <Button type="submit" disabled={post.isPending}>
                Post balanced voucher
              </Button>
              {message && <p className="text-sm text-emerald-700">{message}</p>}
              {error && <p className="text-sm text-red-600">{error}</p>}
            </form>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Trial balance</CardTitle>
          </CardHeader>
          <CardContent className="overflow-auto text-sm">
            {trial.data && (
              <>
                <p className="mb-2 text-slate-500">
                  As of {trial.data.as_of} ·{" "}
                  {trial.data.balanced ? "Balanced" : "Out of balance"} · Dr {trial.data.total_debit} / Cr{" "}
                  {trial.data.total_credit}
                </p>
                <table className="min-w-full">
                  <thead>
                    <tr className="border-b text-left text-slate-500">
                      <th className="py-1">Code</th>
                      <th>Account</th>
                      <th>Debit</th>
                      <th>Credit</th>
                    </tr>
                  </thead>
                  <tbody>
                    {trial.data.rows.map((r) => (
                      <tr key={r.account_code} className="border-b border-slate-100">
                        <td className="py-1">{r.account_code}</td>
                        <td>{r.account_name}</td>
                        <td>{r.debit}</td>
                        <td>{r.credit}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </>
            )}
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Recent vouchers</CardTitle>
        </CardHeader>
        <CardContent className="overflow-auto text-sm">
          <table className="min-w-full">
            <thead>
              <tr className="border-b text-left text-slate-500">
                <th className="py-1">No</th>
                <th>Date</th>
                <th>Kind</th>
                <th>Narration</th>
                <th>Debit</th>
                <th>Credit</th>
              </tr>
            </thead>
            <tbody>
              {(vouchers.data || []).map((v) => (
                <tr key={v.id} className="border-b border-slate-100">
                  <td className="py-1">{v.voucher_no}</td>
                  <td>{v.voucher_date}</td>
                  <td>{v.kind}</td>
                  <td>{v.narration}</td>
                  <td>{v.total_debit}</td>
                  <td>{v.total_credit}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </CardContent>
      </Card>
    </div>
  );
}
