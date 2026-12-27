import { useMemo, useState } from "react";
import { Navigate, Route, Routes } from "react-router-dom";

import { AppShell } from "@/components/AppShell";
import { RefreshContext } from "@/hooks/useRefresh";
import { AlertsPage } from "@/pages/AlertsPage";
import { BriefingPage } from "@/pages/BriefingPage";
import { IntegrationsPage } from "@/pages/IntegrationsPage";
import { MarketingPage } from "@/pages/MarketingPage";
import { OverviewPage } from "@/pages/OverviewPage";
import { ReservationsPage } from "@/pages/ReservationsPage";
import { RevenuePage } from "@/pages/RevenuePage";

export default function App() {
  const [version, setVersion] = useState(0);
  const refreshValue = useMemo(
    () => ({ version, refresh: () => setVersion((current) => current + 1) }),
    [version],
  );

  return (
    <RefreshContext.Provider value={refreshValue}>
      <AppShell>
        <Routes>
          <Route path="/" element={<OverviewPage />} />
          <Route path="/briefing" element={<BriefingPage />} />
          <Route path="/revenue" element={<RevenuePage />} />
          <Route path="/reservations" element={<ReservationsPage />} />
          <Route path="/marketing" element={<MarketingPage />} />
          <Route path="/alerts" element={<AlertsPage />} />
          <Route path="/integrations" element={<IntegrationsPage />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </AppShell>
    </RefreshContext.Provider>
  );
}
