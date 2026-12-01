import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FormEvent, useState } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { api } from "@/lib/api";

type Hit = { id: string; full_name: string; uhid: string; mobile: string };
type Party = { id: string; name: string; kind: string };
type Row = {
  id: string;
  preauth_no?: string;
  claim_no?: string;
  patient_name: string;
  uhid: string;
  party_name: string;
  status: string;
  requested_amount?: string;
  claimed_amount?: string;
  approved_amount: string;
};

export function InsurancePage() {
  const qc = useQueryClient();
  const [q, setQ] = useState("");
  const [hits, setHits] = useState<Hit[]>([]);
  const [patient, setPatient] = useState<Hit | null>(null);
  const [partyId, setPartyId] = useState("");
  const [amount, setAmount] = useState("10000.00");
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const parties = useQuery({
    queryKey: ["masters-parties-ins"],
    queryFn: async () => {
      const catalog = await api<{ parties: Party[] }>("/masters");
      return catalog.parties.filter((p) => p.kind === "TPA" || p.kind === "CORPORATE");
    },
  });
  const preauths = useQuery({
    queryKey: ["insurance-preauths"],
    queryFn: () => api<Row[]>("/insurance/preauths"),
  });
  const claims = useQuery({
    queryKey: ["insurance-claims"],
    queryFn: () => api<Row[]>("/insurance/claims"),
  });

  const run = useMutation({
    mutationFn: (path: string) => api(path, { method: "POST", json: {} }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["insurance-preauths"] });
      void qc.invalidateQueries({ queryKey: ["insurance-claims"] });
    },
  });

  async function createPreauth(e: FormEvent) {
    e.preventDefault();
    if (!patient || !partyId) return;
    setError(null);
    try {
      const row = await api<Row>("/insurance/preauths", {
        method: "POST",
        json: {
          patient_id: patient.id,
          party_id: partyId,
          requested_amount: amount,
          diagnosis: "As clinically indicated",
        },
      });
      setMessage(`Created ${row.preauth_no}`);
      void qc.invalidateQueries({ queryKey: ["insurance-preauths"] });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed");
    }
  }

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-semibold">Insurance / TPA</h1>
        <p className="text-sm text-slate-500">Pre-authorization and claims</p>
      </div>
      <Card>
        <CardHeader>
          <CardTitle>New pre-auth</CardTitle>
        </CardHeader>
        <CardContent>
          <form className="flex flex-wrap items-end gap-3" onSubmit={createPreauth}>
            <div className="min-w-64 flex-1">
              <Label>Patient</Label>
              <Input
                value={q}
                placeholder="Search patient"
                onChange={(e) => {
                  const value = e.target.value;
                  setQ(value);
                  if (value.trim().length < 2) {
                    setHits([]);
                    return;
                  }
                  void api<Hit[]>(`/patients/search?q=${encodeURIComponent(value)}`)
                    .then(setHits)
                    .catch(() => setHits([]));
                }}
              />
              {hits.length > 0 && (
                <ul className="mt-1 rounded border bg-white text-sm shadow">
                  {hits.map((h) => (
                    <li key={h.id}>
                      <button
                        type="button"
                        className="block w-full px-2 py-1 text-left hover:bg-slate-50"
                        onClick={() => {
                          setPatient(h);
                          setQ(`${h.full_name} (${h.uhid})`);
                          setHits([]);
                        }}
                      >
                        {h.full_name} · {h.uhid}
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </div>
            <div>
              <Label>TPA</Label>
              <select
                className="rounded-md border px-3 py-2 text-sm"
                value={partyId}
                onChange={(e) => setPartyId(e.target.value)}
                required
              >
                <option value="">Select…</option>
                {(parties.data || []).map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <Label>Amount</Label>
              <Input value={amount} onChange={(e) => setAmount(e.target.value)} />
            </div>
            <Button type="submit">Create</Button>
          </form>
          {message && <p className="mt-2 text-sm text-emerald-700">{message}</p>}
          {error && <p className="mt-2 text-sm text-red-600">{error}</p>}
        </CardContent>
      </Card>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Pre-auths</CardTitle>
          </CardHeader>
          <CardContent className="space-y-2 text-sm">
            {(preauths.data || []).map((r) => (
              <div key={r.id} className="rounded border p-2">
                <div className="font-medium">
                  {r.preauth_no} · {r.status}
                </div>
                <div className="text-slate-500">
                  {r.patient_name} · {r.party_name} · ₹{r.requested_amount}
                </div>
                <div className="mt-1 flex gap-2">
                  {r.status === "DRAFT" && (
                    <Button size="sm" onClick={() => run.mutate(`/insurance/preauths/${r.id}/submit`)}>
                      Submit
                    </Button>
                  )}
                  {r.status === "SUBMITTED" && (
                    <Button
                      size="sm"
                      onClick={() =>
                        api(`/insurance/preauths/${r.id}/decide`, {
                          method: "POST",
                          json: { decision: "APPROVED", approved_amount: r.requested_amount },
                        }).then(() => qc.invalidateQueries({ queryKey: ["insurance-preauths"] }))
                      }
                    >
                      Approve
                    </Button>
                  )}
                </div>
              </div>
            ))}
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Claims</CardTitle>
          </CardHeader>
          <CardContent className="space-y-2 text-sm">
            {(claims.data || []).map((r) => (
              <div key={r.id} className="rounded border p-2">
                <div className="font-medium">
                  {r.claim_no} · {r.status}
                </div>
                <div className="text-slate-500">
                  {r.patient_name} · ₹{r.claimed_amount}
                </div>
              </div>
            ))}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
