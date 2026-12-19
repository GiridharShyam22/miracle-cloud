import {
  Activity,
  Bot,
  Building2,
  CheckSquare,
  Cloud,
  DollarSign,
  FileText,
  History,
  LayoutDashboard,
  Lightbulb,
  LogOut,
  Server,
  Settings,
  Shield,
  TrendingUp,
  Users,
} from "lucide-react";
import { NavLink, Outlet, useNavigate } from "react-router-dom";
import { useAuth } from "../../context/AuthContext";
import { Badge } from "../ui/primitives";

interface NavItem {
  to: string;
  label: string;
  icon: typeof LayoutDashboard;
  minRole?: "viewer" | "analyst" | "org_admin" | "platform_admin";
}

const NAV_GROUPS: { heading: string; items: NavItem[] }[] = [
  {
    heading: "Overview",
    items: [
      { to: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
      { to: "/cloud-accounts", label: "Cloud accounts", icon: Cloud },
      { to: "/billing", label: "Billing Intelligence", icon: DollarSign },
      { to: "/resources", label: "Resource Monitoring", icon: Server },
      { to: "/forecasting", label: "Cost Forecasting", icon: TrendingUp },
    ],
  },
  {
    heading: "Intelligence & Governance",
    items: [
      { to: "/recommendations", label: "Recommendations", icon: Lightbulb },
      { to: "/agents", label: "AI Agent Center", icon: Bot },
      { to: "/approvals", label: "Approval Center", icon: CheckSquare },
      { to: "/executions", label: "Execution History", icon: History },
      {
        to: "/reports",
        label: "Reports & Audit Logs",
        minRole: "analyst",
        icon: FileText,
      },
    ],
  },
  {
    heading: "Organization",
    items: [
      { to: "/users", label: "Members", icon: Users, minRole: "org_admin" },
      { to: "/settings", label: "Org Settings", icon: Settings },
      { to: "/onboarding", label: "Org Setup", icon: Building2 },
      {
        to: "/platform",
        label: "Platform Admin",
        icon: Shield,
        minRole: "platform_admin",
      },
    ],
  },
];

export function AppShell() {
  const { user, org, logout, hasRole } = useAuth();
  const navigate = useNavigate();

  const handleLogout = async () => {
    await logout();
    navigate("/login");
  };

  return (
    <div className="flex flex-col md:flex-row min-h-screen bg-[#F8FAFC]">
      <aside className="flex md:w-60 shrink-0 flex-col bg-[#111827] text-slate-200">
        <div className="flex h-16 items-center gap-2.5 border-b border-slate-800 px-5">
          <div className="flex h-8 w-8 items-center justify-center rounded-md bg-[#1D4ED8] text-white">
            <Activity className="h-4 w-4" />
          </div>
          <div>
            <div className="text-sm font-semibold tracking-tight text-white">
              NimbusIQ
            </div>
            <div className="text-[11px] text-slate-400">Cloud Optimization</div>
          </div>
        </div>

        <nav className="flex overflow-x-auto md:block md:flex-1 px-3 py-3 md:space-y-5">
          {NAV_GROUPS.map((group) => {
            const visibleItems = group.items.filter(
              (i) =>
                [
                  "/approvals",
                  "/executions",
                  "/agents",
                  "/forecasting",
                  "/recommendations",
                  "/dashboard",
                  "/cloud-accounts",
                  "/billing",
                  "/resources",
                  "/reports",
                  "/users",
                  "/settings",
                  "/onboarding",
                ].includes(i.to) &&
                (!i.minRole || hasRole(i.minRole)),
            );
            if (visibleItems.length === 0) return null;
            return (
              <div key={group.heading}>
                <div className="hidden md:block mb-1.5 px-2.5 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                  {group.heading}
                </div>
                <div className="flex md:block whitespace-nowrap">
                  {visibleItems.map((item) => {
                    const Icon = item.icon;
                    return (
                      <NavLink
                        key={item.to}
                        to={item.to}
                        className={({ isActive }) =>
                          `flex items-center gap-2.5 rounded-md px-2.5 py-2 text-sm font-medium transition-colors ${
                            isActive
                              ? "bg-[#1D4ED8] text-white"
                              : "text-slate-300 hover:bg-slate-800 hover:text-white"
                          }`
                        }
                      >
                        <Icon className="h-4 w-4 shrink-0" />
                        <span>{item.label}</span>
                      </NavLink>
                    );
                  })}
                </div>
              </div>
            );
          })}
        </nav>

        <div className="border-t border-slate-800 p-2 md:p-4">
          <div className="hidden md:block mb-3">
            <div className="truncate text-xs font-medium text-white">
              {user?.full_name}
            </div>
            <div className="truncate text-[11px] text-slate-400">
              {user?.email}
            </div>
            <div className="mt-1.5 flex items-center gap-1.5">
              <span className="rounded bg-slate-800 px-1.5 py-0.5 text-[10px] font-medium uppercase text-slate-200">
                {user?.role}
              </span>
              {user?.mfa_enabled && (
                <span className="rounded bg-emerald-900/60 px-1.5 py-0.5 text-[10px] font-medium text-emerald-300">
                  MFA
                </span>
              )}
            </div>
          </div>
          <button
            onClick={() => void handleLogout()}
            className="flex w-full items-center justify-center gap-2 rounded-md border border-slate-700 px-3 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-800"
          >
            <LogOut className="h-3.5 w-3.5" />
            Sign out
          </button>
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-16 items-center justify-between border-b border-slate-200 bg-white px-6">
          <div className="flex items-center gap-3 min-w-0">
            <span className="truncate text-sm font-semibold text-[#111827]">
              {org?.name || "Organization"}
            </span>
            <Badge tone={org?.mode === "live" ? "green" : "amber"}>
              {org?.mode === "live" ? "LIVE CLOUD MODE" : "SIMULATION MODE"}
            </Badge>
          </div>
          <div className="flex items-center gap-3 text-xs text-slate-600">
            <span className="hidden sm:inline">
              Monthly Budget:{" "}
              <strong className="text-[#111827]">
                ${Number(org?.monthly_budget_usd || 0).toLocaleString()}
              </strong>
            </span>
          </div>
        </header>

        <main className="flex-1 overflow-y-auto p-4 md:p-6">
          <div className="mx-auto max-w-7xl">
            <Outlet />
          </div>
        </main>
      </div>
    </div>
  );
}
