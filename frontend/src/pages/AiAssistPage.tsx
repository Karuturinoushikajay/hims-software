import { useQuery, useQueryClient } from "@tanstack/react-query";
import { FormEvent, useState } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { api } from "@/lib/api";

type Suggestion = {
  id: string;
  visit_id: string;
  kind: string;
  status: string;
  suggestion: Record<string, unknown>;
  requires_human_review: boolean;
};

export function AiAssistPage() {
  const qc = useQueryClient();
  const [visitId, setVisitId] = useState("");
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const rows = useQuery({
    queryKey: ["ai-suggestions"],
    queryFn: () => api<Suggestion[]>("/ai/suggestions"),
  });

  async function request(kind: "NOTE_SUMMARY" | "ICD_CODING", e?: FormEvent) {
    e?.preventDefault();
    setError(null);
    try {
      const row = await api<Suggestion>("/ai/suggestions", {
        method: "POST",
        json: { visit_id: visitId, kind },
      });
      setMessage(`Created ${row.kind} · ${row.status}`);
      void qc.invalidateQueries({ queryKey: ["ai-suggestions"] });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed");
    }
  }

  async function review(id: string, decision: "ACCEPTED" | "REJECTED", apply: boolean) {
    setError(null);
    try {
      await api(`/ai/suggestions/${id}/review`, {
        method: "POST",
        json: { decision, apply, notes: decision === "ACCEPTED" ? "Reviewed" : "Rejected" },
      });
      setMessage(`${decision}${apply ? " and applied" : ""}`);
      void qc.invalidateQueries({ queryKey: ["ai-suggestions"] });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed");
    }
  }

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-semibold">AI assist</h1>
        <p className="text-sm text-slate-500">
          Note summaries and ICD suggestions — mandatory human review before clinical apply
        </p>
      </div>
      <Card>
        <CardHeader>
          <CardTitle>Request suggestion</CardTitle>
        </CardHeader>
        <CardContent>
          <form className="flex flex-wrap items-end gap-3" onSubmit={(e) => void request("ICD_CODING", e)}>
            <div className="min-w-80 flex-1">
              <Label htmlFor="visit">Visit id</Label>
              <Input id="visit" value={visitId} onChange={(e) => setVisitId(e.target.value)} required />
            </div>
            <Button type="submit">ICD coding</Button>
            <Button type="button" variant="outline" onClick={() => void request("NOTE_SUMMARY")}>
              Note summary
            </Button>
          </form>
          {message && <p className="mt-2 text-sm text-emerald-700">{message}</p>}
          {error && <p className="mt-2 text-sm text-red-600">{error}</p>}
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle>Suggestions</CardTitle>
        </CardHeader>
        <CardContent className="space-y-3 text-sm">
          {(rows.data || []).map((s) => (
            <div key={s.id} className="rounded border p-3">
              <div className="font-medium">
                {s.kind} · {s.status}
                {s.requires_human_review ? " · needs review" : ""}
              </div>
              <pre className="mt-2 overflow-auto rounded bg-slate-50 p-2 text-xs">
                {JSON.stringify(s.suggestion, null, 2)}
              </pre>
              {s.status === "PENDING_REVIEW" && (
                <div className="mt-2 flex flex-wrap gap-2">
                  <Button size="sm" onClick={() => void review(s.id, "ACCEPTED", true)}>
                    Accept & apply
                  </Button>
                  <Button size="sm" variant="outline" onClick={() => void review(s.id, "ACCEPTED", false)}>
                    Accept only
                  </Button>
                  <Button size="sm" variant="outline" onClick={() => void review(s.id, "REJECTED", false)}>
                    Reject
                  </Button>
                </div>
              )}
            </div>
          ))}
        </CardContent>
      </Card>
    </div>
  );
}
