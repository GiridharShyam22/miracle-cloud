import { AgentCenter } from "./pages/AgentCenter";
import { ApprovalCenterPage } from "./pages/ApprovalCenterPage";
import { ExecutionHistoryPage } from "./pages/ExecutionHistoryPage";
import {
  BrowserRouter,
  Navigate,
  Route,
  Routes,
  useLocation,
} from "react-router-dom";
import { AppShell } from "./components/layout/AppShell";
import { AuthProvider, useAuth } from "./context/AuthContext";
import { AuthPage, routes } from "./pages/AuthPage";
import { CloudAccountsPage } from "./pages/CloudAccountsPage";
import { DashboardPage, Resources } from "./pages/DashboardPage";
import { LandingPage } from "./pages/LandingPage";
import { OrgSettingsPage } from "./pages/OrgSettingsPage";
import { OrgSetupPage } from "./pages/OrgSetupPage";
import { ReportsAuditPage } from "./pages/ReportsAuditPage";
import { UsersRolesPage } from "./pages/UsersRolesPage";

function AppRoutes() {
  const { user, loading, hasRole } = useAuth();
  const { pathname } = useLocation();
  if (loading) return <p>Opening NimbusIQ…</p>;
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
  if ((hasRole("cloud_admin") && !user.mfa_verified) || pathname === "/mfa")
    return <AuthPage mode="mfa" />;
  return (
    <Routes>
      <Route
        element={<AppShell key={user.org_id + user.user_id + user.role} />}
      >
        <Route path="/dashboard" element={<DashboardPage />} />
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
        <Route path="/onboarding" element={<OrgSetupPage />} />
        {["/cloud-accounts", "/connections"].map((path) => (
          <Route key={path} path={path} element={<CloudAccountsPage />} />
        ))}
        {hasRole("analyst") && (
          <Route path="/reports" element={<ReportsAuditPage />} />
        )}
        <Route path="/settings" element={<OrgSettingsPage />} />
        {hasRole("org_admin") &&
          ["/members", "/users"].map((path) => (
            <Route key={path} path={path} element={<UsersRolesPage />} />
          ))}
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
