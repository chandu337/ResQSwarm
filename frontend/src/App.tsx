/** Root ResQSwarm Emergency Operations Command Centre application with Firebase Auth & Public Demo gate. */

import { useState } from "react";
import { SwarmCoordinatorModal } from "./components/agents/SwarmCoordinatorModal";
import { LoginPage } from "./components/auth/LoginPage";
import { ErrorBanner, LoadingPanel } from "./components/common/FeedbackStates";
import { AppShell, type NavSectionId } from "./components/layout/AppShell";
import { AuthProvider, useAuth, type AuthenticatedOperatorUser } from "./context/AuthContext";
import { useResQData } from "./hooks/useResQData";
import { AgentActivity } from "./pages/AgentActivity";
import { CommandCentre } from "./pages/CommandCentre";
import { Deliveries } from "./pages/Deliveries";
import { DisasterMap } from "./pages/DisasterMap";
import { Fleet } from "./pages/Fleet";
import { Inventory } from "./pages/Inventory";
import { ReliefRequests } from "./pages/ReliefRequests";
import type { ReliefRequest } from "./types/domain";

function ResQSwarmWorkspace({
  user,
  isReadOnlyDemo,
  onLogout,
  onExitDemo,
}: {
  user: AuthenticatedOperatorUser | null;
  isReadOnlyDemo: boolean;
  onLogout: () => Promise<void>;
  onExitDemo: () => void;
}) {
  const [activeSection, setActiveSection] = useState<NavSectionId>("command");
  const [coordinatingTarget, setCoordinatingTarget] =
    useState<ReliefRequest | null>(null);

  const {
    state,
    refresh,
    getOrCreateIdempotencyKey,
    submitReliefRequest,
    runCoordination,
    selectRun,
    advanceDelivery,
  } = useResQData(isReadOnlyDemo ? "guest_demo" : "authenticated");

  const pendingCount = state.reliefRequests.filter(
    (r) => r.status === "pending"
  ).length;

  const openCoordinator = (request: ReliefRequest) => {
    if (isReadOnlyDemo) {
      return;
    }
    setCoordinatingTarget(request);
  };

  const renderPage = () => {
    if (state.loading) {
      return (
        <LoadingPanel message="Connecting to ResQSwarm API and loading operations data..." />
      );
    }

    switch (activeSection) {
      case "command":
        return (
          <CommandCentre
            data={state}
            readOnly={isReadOnlyDemo}
            onNavigate={setActiveSection}
            onSelectForCoordination={openCoordinator}
          />
        );
      case "map":
        return <DisasterMap data={state} />;
      case "requests":
        return (
          <ReliefRequests
            data={state}
            readOnly={isReadOnlyDemo}
            onCreateRequest={submitReliefRequest}
            onSelectForCoordination={openCoordinator}
          />
        );
      case "inventory":
        return <Inventory data={state} />;
      case "fleet":
        return <Fleet data={state} />;
      case "agents":
        return <AgentActivity data={state} onSelectRun={selectRun} />;
      case "deliveries":
        return (
          <Deliveries
            data={state}
            readOnly={isReadOnlyDemo}
            onAdvanceTracking={advanceDelivery}
          />
        );
    }
  };

  return (
    <AppShell
      activeSection={activeSection}
      onNavigate={setActiveSection}
      health={state.health}
      connected={state.connected}
      isRefreshing={state.refreshing}
      onRefresh={() => void refresh()}
      operatorEmail={user ? (user.email ?? user.uid) : null}
      onLogout={() => void onLogout()}
      isReadOnlyDemo={isReadOnlyDemo}
      onExitDemo={onExitDemo}
      pendingRequestCount={pendingCount}
    >
      {state.error && (
        <ErrorBanner
          title="Backend Connection Issue"
          message={state.error}
          onRetry={() => void refresh()}
        />
      )}

      {renderPage()}

      {!isReadOnlyDemo && coordinatingTarget && (
        <SwarmCoordinatorModal
          request={coordinatingTarget}
          idempotencyKey={getOrCreateIdempotencyKey(coordinatingTarget.id)}
          isSubmitting={state.coordinatingRequestId === coordinatingTarget.id}
          onConfirm={runCoordination}
          onClose={() => setCoordinatingTarget(null)}
          onViewAgentActivity={() => {
            setCoordinatingTarget(null);
            setActiveSection("agents");
          }}
          onViewMap={() => {
            setCoordinatingTarget(null);
            setActiveSection("map");
          }}
        />
      )}
    </AppShell>
  );
}

function AuthGate() {
  const { user, isGuestDemo, loading, logout, exitGuestDemo } = useAuth();

  if (loading) {
    return (
      <div className="min-h-screen bg-slate-950 text-slate-100 flex items-center justify-center p-6">
        <main className="w-full max-w-md">
          <LoadingPanel message="Verifying Firebase operator session..." />
        </main>
      </div>
    );
  }

  if (!user && !isGuestDemo) {
    return <LoginPage />;
  }

  return (
    <ResQSwarmWorkspace
      user={user}
      isReadOnlyDemo={!user && isGuestDemo}
      onLogout={logout}
      onExitDemo={exitGuestDemo}
    />
  );
}

export default function App() {
  return (
    <AuthProvider>
      <AuthGate />
    </AuthProvider>
  );
}
