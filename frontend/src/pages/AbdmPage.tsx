import { useQuery, useQueryClient } from "@tanstack/react-query";
import { FormEvent, useState } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { api } from "@/lib/api";

type Hit = { id: string; full_name: string; uhid: string };
type Link = { id: string; uhid: string; abha_number: string; status: string; verification_ref: string };
type Consent = { id: string; uhid: string; purpose: string; status: string; artefact_id: string };

export function AbdmPage() {
  const qc = useQueryClient();
  const [patient, setPatient] = useState<Hit | null>(null);
  const [q, setQ] = useState("");
  const [hits, setHits] = useState<Hit[]>([]);
  const [abha, setAbha] = useState("");
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const links = useQuery({
    queryKey: ["abha-links"],
    queryFn: () => api<Link[]>("/abdm/abha-links"),
  });
  const consents = useQuery({
    queryKey: ["abdm-consents"],
    queryFn: () => api<Consent[]>("/abdm/consents"),
  });

  async function linkAbha(e: FormEvent) {
    e.preventDefault();
    if (!patient) return;
    setError(null);
    try {
      const row = await api<Link>("/abdm/abha-links", {
        method: "POST",
        json: { patient_id: patient.id, abha_number: abha },
      });
      setMessage(`Linked ${row.abha_number} (${row.status})`);
      void qc.invalidateQueries({ queryKey: ["abha-links"] });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed");
    }
  }

  async function requestConsent() {
    if (!patient) return;
    setError(null);
    try {
      await api("/abdm/consents", {
        method: "POST",
        json: { patient_id: patient.id, purpose: "Care management" },
      });
      setMessage("Consent requested");
      void qc.invalidateQueries({ queryKey: ["abdm-consents"] });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed");
    }
  }

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-semibold">ABDM</h1>
        <p className="text-sm text-slate-500">
          ABHA link and consent artefacts (local stub until NHA sandbox credentials are configured)
        </p>
      </div>
      <Card>
        <CardHeader>
          <CardTitle>Link ABHA</CardTitle>
        </CardHeader>
        <CardContent>
          <form className="flex flex-wrap items-end gap-3" onSubmit={linkAbha}>
            <div className="min-w-64 flex-1">
              <Label>Patient</Label>
              <Input
                value={q}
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
              {hits.map((h) => (
                <button
                  key={h.id}
                  type="button"
                  className="mt-1 block w-full rounded border px-2 py-1 text-left text-sm"
                  onClick={() => {
                    setPatient(h);
                    setQ(`${h.full_name} (${h.uhid})`);
                    setHits([]);
                  }}
                >
                  {h.full_name} · {h.uhid}
                </button>
              ))}
            </div>
            <div>
              <Label>ABHA number</Label>
              <Input value={abha} onChange={(e) => setAbha(e.target.value)} placeholder="12-3456-7890-1234" />
            </div>
            <Button type="submit">Verify & link</Button>
            <Button type="button" variant="outline" onClick={() => void requestConsent()}>
              Request consent
            </Button>
          </form>
          {message && <p className="mt-2 text-sm text-emerald-700">{message}</p>}
          {error && <p className="mt-2 text-sm text-red-600">{error}</p>}
        </CardContent>
      </Card>
      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>ABHA links</CardTitle>
          </CardHeader>
          <CardContent className="space-y-2 text-sm">
            {(links.data || []).map((l) => (
              <div key={l.id} className="rounded border p-2">
                {l.uhid} · {l.abha_number} · {l.status}
                <div className="text-xs text-slate-500">{l.verification_ref}</div>
              </div>
            ))}
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Consents</CardTitle>
          </CardHeader>
          <CardContent className="space-y-2 text-sm">
            {(consents.data || []).map((c) => (
              <div key={c.id} className="rounded border p-2">
                {c.uhid} · {c.purpose} · {c.status}
                <div className="text-xs text-slate-500">{c.artefact_id}</div>
              </div>
            ))}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
