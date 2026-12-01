import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Navigate, Route, Routes } from "react-router-dom";

import { AppShell } from "@/components/AppShell";
import { api, clearCsrf, type Me } from "@/lib/api";
import { AuditPage } from "@/pages/AuditPage";
import { HomePage } from "@/pages/HomePage";
import { LoginPage } from "@/pages/LoginPage";
import { RolesPage } from "@/pages/RolesPage";
import { SequencesPage } from "@/pages/SequencesPage";
import { SettingsPage } from "@/pages/SettingsPage";
import { ConsultPage } from "@/pages/ConsultPage";
import { BillingPage } from "@/pages/BillingPage";
import { EmrPage } from "@/pages/EmrPage";
import { MastersPage } from "@/pages/MastersPage";
import { AccountingPage } from "@/pages/AccountingPage";
import { AbdmPage } from "@/pages/AbdmPage";
import { AiAssistPage } from "@/pages/AiAssistPage";
import { DashboardPage } from "@/pages/DashboardPage";
import { InsurancePage } from "@/pages/InsurancePage";
import { IpdPage } from "@/pages/IpdPage";
import { LaboratoryPage } from "@/pages/LaboratoryPage";
import { OtPage } from "@/pages/OtPage";
import { PharmacyPage } from "@/pages/PharmacyPage";
import { ProceduresPage } from "@/pages/ProceduresPage";
import { QueuePage } from "@/pages/QueuePage";
import { RadiologyPage } from "@/pages/RadiologyPage";
import { RegisterPage } from "@/pages/RegisterPage";
import { ReportsPage } from "@/pages/ReportsPage";
import { UsersPage } from "@/pages/UsersPage";

function useMe() {
  return useQuery({
    queryKey: ["me"],
    queryFn: () => api<Me>("/auth/me"),
    retry: false,
  });
}

export default function App() {
  const qc = useQueryClient();
  const { data: me, isLoading, isError, refetch } = useMe();

  if (isLoading) {
    return <div className="flex min-h-screen items-center justify-center">Loading…</div>;
  }

  if (isError || !me) {
    return (
      <LoginPage
        onLoggedIn={(user) => {
          qc.setQueryData(["me"], user);
        }}
      />
    );
  }

  return (
    <Routes>
      <Route
        element={
          <AppShell
            me={me}
            onLogout={() => {
              clearCsrf();
              qc.setQueryData(["me"], null);
              void qc.invalidateQueries({ queryKey: ["me"] });
            }}
            onFacilityChange={() => {
              void refetch();
            }}
          />
        }
      >
        <Route path="/" element={<HomePage me={me} />} />
        <Route path="/dashboard" element={<DashboardPage />} />
        <Route path="/settings" element={<SettingsPage me={me} />} />
        <Route path="/users" element={<UsersPage />} />
        <Route path="/roles" element={<RolesPage />} />
        <Route path="/sequences" element={<SequencesPage />} />
        <Route path="/audit" element={<AuditPage />} />
        <Route path="/register" element={<RegisterPage />} />
        <Route path="/queue" element={<QueuePage />} />
        <Route path="/consult" element={<ConsultPage />} />
        <Route path="/billing" element={<BillingPage />} />
        <Route path="/masters" element={<MastersPage />} />
        <Route path="/emr" element={<EmrPage />} />
        <Route path="/pharmacy" element={<PharmacyPage />} />
        <Route path="/laboratory" element={<LaboratoryPage />} />
        <Route path="/radiology" element={<RadiologyPage />} />
        <Route path="/ipd" element={<IpdPage />} />
        <Route path="/reports" element={<ReportsPage />} />
        <Route path="/accounting" element={<AccountingPage />} />
        <Route path="/insurance" element={<InsurancePage />} />
        <Route path="/ot" element={<OtPage />} />
        <Route path="/abdm" element={<AbdmPage />} />
        <Route path="/ai" element={<AiAssistPage />} />
        <Route path="/procedures" element={<ProceduresPage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  );
}
