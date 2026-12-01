import { useQuery } from "@tanstack/react-query";

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { api } from "@/lib/api";

type Dash = {
  as_of: string;
  opd_count_today: number;
  revenue_today: string;
  bed_occupancy: { occupied: number; total: number; percent: number; admitted: number };
  pending_lab: number;
  low_stock: number;
  dues: { count: number; amount: string };
};

export function DashboardPage() {
  const dash = useQuery({
    queryKey: ["dashboard"],
    queryFn: () => api<Dash>("/dashboard"),
  });

  const d = dash.data;

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-semibold">Dashboard</h1>
        <p className="text-sm text-slate-500">Facility snapshot for {d?.as_of ?? "…"}</p>
      </div>
      {dash.isError && <p className="text-sm text-red-600">Could not load dashboard.</p>}
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
        <Metric title="OPD today" value={d ? String(d.opd_count_today) : "—"} />
        <Metric title="Revenue today" value={d ? `₹ ${d.revenue_today}` : "—"} />
        <Metric
          title="Bed occupancy"
          value={d ? `${d.bed_occupancy.occupied}/${d.bed_occupancy.total} (${d.bed_occupancy.percent}%)` : "—"}
          hint={d ? `${d.bed_occupancy.admitted} admitted` : undefined}
        />
        <Metric title="Pending lab" value={d ? String(d.pending_lab) : "—"} />
        <Metric title="Low stock items" value={d ? String(d.low_stock) : "—"} />
        <Metric
          title="Open dues"
          value={d ? `₹ ${d.dues.amount}` : "—"}
          hint={d ? `${d.dues.count} bills (recent sample)` : undefined}
        />
      </div>
    </div>
  );
}

function Metric({ title, value, hint }: { title: string; value: string; hint?: string }) {
  return (
    <Card>
      <CardHeader className="pb-2">
        <CardTitle className="text-sm font-medium text-slate-500">{title}</CardTitle>
      </CardHeader>
      <CardContent>
        <div className="text-2xl font-semibold text-slate-900">{value}</div>
        {hint && <div className="mt-1 text-xs text-slate-500">{hint}</div>}
      </CardContent>
    </Card>
  );
}
