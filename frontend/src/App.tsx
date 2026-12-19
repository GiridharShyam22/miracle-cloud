import { AgentCenter } from "./pages/AgentCenter";
import { AdminPortalPage } from "./pages/AdminPortalPage";
import { ApprovalCenterPage } from "./pages/ApprovalCenterPage";
import { ExecutionHistoryPage } from "./pages/ExecutionHistoryPage";
import {
  BrowserRouter,
  Navigate,
  Route,
  Routes,
  useLocation,
} from "react-router-dom";
import { AdminShell } from "./components/layout/AdminShell";
import { AppShell } from "./components/layout/AppShell";
import { AuthProvider, useAuth } from "./context/AuthContext";
import { AuthPage, routes } from "./pages/AuthPage";
import { CloudAccountsPage } from "./pages/CloudAccountsPage";
import { CloudSetupGuidePage } from "./pages/CloudSetupGuidePage";
import { DashboardPage, Resources } from "./pages/DashboardPage";
import { LandingPage } from "./pages/LandingPage";
import { OrgSettingsPage } from "./pages/OrgSettingsPage";
import { ReportsAuditPage } from "./pages/ReportsAuditPage";

function AppRoutes() {
  const { user, loading, hasRole } = useAuth();
  const { pathname } = useLocation();
  if (loading) return <p className="p-8 text-sm text-[#525252]">Opening Nimbus…</p>;
  if (!user)
    return (
      <Routes>
        <Route path="/" element={<LandingPage />} />
        {routes.map((mode) => (
          <Route
            key={mode}
            path={"/" + mode}
            element={<AuthPage key={mode} mode={mode} />}
          />
        ))}
        <Route path="*" element={<Navigate to="/login" replace />} />
      </Routes>
    );
  const isMfaExempt = user.email.toLowerCase() === "nallacharan@gmail.com";
  if (
    (!user.is_portal_admin && !isMfaExempt && !user.mfa_enabled) ||
    pathname === "/mfa"
  )
    return <AuthPage mode="mfa" />;

  if (user.is_portal_admin) {
    return (
      <Routes>
        <Route element={<AdminShell key={user.org_id + user.user_id} />}>
          <Route
            path="/admin/users"
            element={<AdminPortalPage section="users" />}
          />
          <Route
            path="/admin/reports"
            element={<AdminPortalPage section="reports" />}
          />
          <Route
            path="/admin/requests"
            element={<AdminPortalPage section="requests" />}
          />
          <Route path="*" element={<Navigate to="/admin/users" replace />} />
        </Route>
      </Routes>
    );
  }

  return (
    <Routes>
      <Route
        element={<AppShell key={user.org_id + user.user_id + user.role} />}
      >
        <Route path="/dashboard" element={<DashboardPage />} />
        <Route path="/setup-guides" element={<CloudSetupGuidePage />} />
        {["agents", "forecasting", "recommendations"].map((view) => (
          <Route
            key={view}
            path={"/" + view}
            element={<AgentCenter view={view} />}
          />
        ))}
        <Route path="/billing" element={<DashboardPage billing />} />
        <Route path="/resources" element={<Resources />} />
        <Route path="/approvals" element={<ApprovalCenterPage />} />
        <Route path="/executions" element={<ExecutionHistoryPage />} />
        {["/cloud-accounts", "/connections"].map((path) => (
          <Route key={path} path={path} element={<CloudAccountsPage />} />
        ))}
        {hasRole("analyst") && (
          <Route path="/reports" element={<ReportsAuditPage />} />
        )}
        <Route path="/settings" element={<OrgSettingsPage />} />
        <Route path="*" element={<Navigate to="/dashboard" replace />} />
      </Route>
    </Routes>
  );
}
export default function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <AppRoutes />
      </AuthProvider>
    </BrowserRouter>
  );
}
