import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FormEvent, useState } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { api } from "@/lib/api";

type Theatre = { id: string; code: string; name: string };
type Doctor = { id: string; name: string };
type Hit = { id: string; full_name: string; uhid: string };
type Case = {
  id: string;
  ot_no: string;
  theatre_code: string;
  patient_name: string;
  surgeon_name: string;
  procedure_name: string;
  scheduled_start: string;
  scheduled_end: string;
  status: string;
};

export function OtPage() {
  const qc = useQueryClient();
  const [patientId, setPatientId] = useState("");
  const [patientLabel, setPatientLabel] = useState("");
  const [hits, setHits] = useState<Hit[]>([]);
  const [theatreId, setTheatreId] = useState("");
  const [surgeonId, setSurgeonId] = useState("");
  const [start, setStart] = useState("");
  const [end, setEnd] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  const theatres = useQuery({
    queryKey: ["ot-theatres"],
    queryFn: () => api<Theatre[]>("/ot/theatres"),
  });
  const lookups = useQuery({
    queryKey: ["opd-lookups-ot"],
    queryFn: () => api<{ doctors: Doctor[] }>("/opd/lookups"),
  });
  const cases = useQuery({
    queryKey: ["ot-cases"],
    queryFn: () => api<Case[]>("/ot/cases"),
  });

  const schedule = useMutation({
    mutationFn: () =>
      api<Case>("/ot/cases", {
        method: "POST",
        json: {
          theatre_id: theatreId,
          patient_id: patientId,
          surgeon_id: surgeonId,
          scheduled_start: new Date(start).toISOString(),
          scheduled_end: new Date(end).toISOString(),
        },
      }),
    onSuccess: (row) => {
      setMessage(`Scheduled ${row.ot_no}`);
      setError(null);
      void qc.invalidateQueries({ queryKey: ["ot-cases"] });
    },
    onError: (err: Error) => setError(err.message),
  });

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    schedule.mutate();
  }

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-semibold">OT / ICU</h1>
        <p className="text-sm text-slate-500">Theatre schedule and ICU charting</p>
      </div>
      <Card>
        <CardHeader>
          <CardTitle>Schedule case</CardTitle>
        </CardHeader>
        <CardContent>
          <form className="grid gap-3 md:grid-cols-2" onSubmit={onSubmit}>
            <div>
              <Label>Patient</Label>
              <Input
                value={patientLabel}
                onChange={(e) => {
                  const value = e.target.value;
                  setPatientLabel(value);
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
                    setPatientId(h.id);
                    setPatientLabel(`${h.full_name} (${h.uhid})`);
                    setHits([]);
                  }}
                >
                  {h.full_name} · {h.uhid}
                </button>
              ))}
            </div>
            <div>
              <Label>Theatre</Label>
              <select
                className="w-full rounded-md border px-3 py-2 text-sm"
                value={theatreId}
                onChange={(e) => setTheatreId(e.target.value)}
                required
              >
                <option value="">Select…</option>
                {(theatres.data || []).map((t) => (
                  <option key={t.id} value={t.id}>
                    {t.code} · {t.name}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <Label>Surgeon</Label>
              <select
                className="w-full rounded-md border px-3 py-2 text-sm"
                value={surgeonId}
                onChange={(e) => setSurgeonId(e.target.value)}
                required
              >
                <option value="">Select…</option>
                {(lookups.data?.doctors || []).map((d) => (
                  <option key={d.id} value={d.id}>
                    {d.name}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <Label>Start</Label>
              <Input type="datetime-local" value={start} onChange={(e) => setStart(e.target.value)} required />
            </div>
            <div>
              <Label>End</Label>
              <Input type="datetime-local" value={end} onChange={(e) => setEnd(e.target.value)} required />
            </div>
            <div className="md:col-span-2">
              <Button type="submit" disabled={schedule.isPending}>
                Schedule
              </Button>
              {message && <span className="ml-3 text-sm text-emerald-700">{message}</span>}
              {error && <span className="ml-3 text-sm text-red-600">{error}</span>}
            </div>
          </form>
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle>Board</CardTitle>
        </CardHeader>
        <CardContent className="overflow-auto text-sm">
          <table className="min-w-full">
            <thead>
              <tr className="border-b text-left text-slate-500">
                <th className="py-1">OT no</th>
                <th>Theatre</th>
                <th>Patient</th>
                <th>Surgeon</th>
                <th>Start</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              {(cases.data || []).map((c) => (
                <tr key={c.id} className="border-b border-slate-100">
                  <td className="py-1">{c.ot_no}</td>
                  <td>{c.theatre_code}</td>
                  <td>{c.patient_name}</td>
                  <td>{c.surgeon_name}</td>
                  <td>{new Date(c.scheduled_start).toLocaleString()}</td>
                  <td>{c.status}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </CardContent>
      </Card>
    </div>
  );
}
