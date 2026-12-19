import { useState } from "react";
import {
  Activity,
  BookOpen,
  CheckSquare,
  Cloud,
  DollarSign,
  FileText,
  History,
  LayoutDashboard,
  Lightbulb,
  LogOut,
  Menu,
  Server,
  Settings,
  TrendingUp,
  User,
} from "lucide-react";
import { NavLink, Outlet, useNavigate } from "react-router-dom";
import { useAuth } from "../../context/AuthContext";
import { NimbusMark } from "../Brand";
import { Badge } from "../ui/primitives";

interface NavItem {
  to: string;
  label: string;
  icon: typeof LayoutDashboard;
  minRole?: "viewer" | "analyst" | "org_admin" | "platform_admin";
}

const NAV_GROUPS: { heading: string; step?: string; items: NavItem[] }[] = [
  {
    heading: "Start",
    items: [
      { to: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
      { to: "/setup-guides", label: "Connect cloud", icon: BookOpen },
    ],
  },
  {
    heading: "Inputs",
    step: "1",
    items: [
      { to: "/cloud-accounts", label: "Cloud accounts", icon: Cloud },
      { to: "/billing", label: "Billing", icon: DollarSign },
      { to: "/resources", label: "Resources", icon: Server },
    ],
  },
  {
    heading: "Agents",
    step: "2",
    items: [
      { to: "/agents", label: "Analysis agents", icon: Activity },
      { to: "/forecasting", label: "Forecasting", icon: TrendingUp },
      { to: "/recommendations", label: "Recommendations", icon: Lightbulb },
    ],
  },
  {
    heading: "Output",
    step: "3",
    items: [
      { to: "/approvals", label: "Approvals", icon: CheckSquare },
      { to: "/executions", label: "Executions", icon: History },
      {
        to: "/reports",
        label: "Reports",
        minRole: "analyst",
        icon: FileText,
      },
    ],
  },
  {
    heading: "Account",
    items: [{ to: "/settings", label: "Settings", icon: Settings }],
  },
];

const STORAGE_KEY = "nimbus_sidebar_collapsed";

export function AppShell() {
  const { user, org, logout, hasRole } = useAuth();
  const navigate = useNavigate();
  const [collapsed, setCollapsed] = useState<boolean>(() => {
    try {
      return localStorage.getItem(STORAGE_KEY) === "1";
    } catch {
      return false;
    }
  });
  const [mobileOpen, setMobileOpen] = useState(false);

  const toggleCollapsed = () => {
    setCollapsed((prev) => {
      const next = !prev;
      try {
        localStorage.setItem(STORAGE_KEY, next ? "1" : "0");
      } catch {
        // ignore storage errors
      }
      return next;
    });
  };

  const handleLogout = async () => {
    await logout();
    navigate("/login");
  };

  return (
    <div className="flex min-h-screen bg-[#F6F6F4] text-[#181818]">
      {/* Mobile backdrop */}
      {mobileOpen && (
        <div
          className="fixed inset-0 z-30 bg-black/25 md:hidden"
          onClick={() => setMobileOpen(false)}
          aria-hidden="true"
        />
      )}

      {/* Side Panel */}
      <aside
        className={`fixed inset-y-0 left-0 z-40 flex flex-col rounded-r-2xl border-r border-[#E5E5E2] bg-white transition-[width,transform] duration-200 md:sticky md:top-3 md:my-3 md:ml-3 md:h-[calc(100vh-1.5rem)] md:translate-x-0 md:rounded-2xl md:border md:shadow-sm ${
          mobileOpen ? "translate-x-0 w-64" : "-translate-x-full md:translate-x-0"
        } ${collapsed ? "md:w-[76px]" : "md:w-64"}`}
      >
        {/* Brand + 3-line toggle */}
        <div
          className={`flex h-16 shrink-0 items-center border-b border-[#E5E5E2] ${
            collapsed ? "md:flex-col md:justify-center md:gap-1 md:h-auto md:py-3 px-4" : "justify-between px-4"
          }`}
        >
          <button
            type="button"
            onClick={() => navigate("/dashboard")}
            className="flex items-center gap-2.5 text-[#181818] focus-visible:outline-none"
            aria-label="Nimbus home"
          >
            <NimbusMark size={collapsed ? 34 : 30} />
            <span
              className={`text-lg font-bold tracking-tight ${
                collapsed ? "md:hidden" : ""
              }`}
            >
              Nimbus
            </span>
          </button>

          <button
            type="button"
            onClick={() => {
              if (window.innerWidth < 768) setMobileOpen(false);
              else toggleCollapsed();
            }}
            aria-label={collapsed ? "Expand sidebar" : "Compress sidebar"}
            title={collapsed ? "Expand sidebar" : "Compress sidebar"}
            className={`flex h-9 w-9 items-center justify-center rounded-full text-[#3F3F3F] hover:bg-[#F3F3F1] hover:text-[#181818] transition-colors ${
              collapsed ? "md:mt-1 md:h-8 md:w-8" : ""
            }`}
          >
            <Menu className="h-[18px] w-[18px]" strokeWidth={1.85} />
          </button>
        </div>

        {/* Navigation */}
        <nav
          aria-label="Primary navigation"
          className={`flex-1 overflow-y-auto py-4 ${
            collapsed ? "md:px-0 px-3 space-y-2" : "px-3 space-y-5"
          }`}
        >
          {NAV_GROUPS.map((group) => {
            const visibleItems = group.items.filter(
              (i) => !i.minRole || hasRole(i.minRole),
            );
            if (visibleItems.length === 0) return null;
            return (
              <div key={group.heading}>
                <div
                  className={`mb-1.5 flex items-center gap-1.5 px-3 text-[11px] font-medium tracking-wide text-[#8A8A84] ${
                    collapsed ? "md:hidden" : ""
                  }`}
                >
                  {group.step && (
                    <span className="inline-flex h-4 w-4 items-center justify-center rounded-full border border-[#D4D4D0] text-[10px] font-semibold text-[#3F3F3F]">
                      {group.step}
                    </span>
                  )}
                  <span className="uppercase">{group.heading}</span>
                </div>

                <div
                  className={`space-y-1 ${
                    collapsed ? "md:flex md:flex-col md:items-center md:space-y-1.5" : ""
                  }`}
                >
                  {visibleItems.map((item) => {
                    const Icon = item.icon;
                    return (
                      <NavLink
                        key={item.to}
                        to={item.to}
                        title={collapsed ? item.label : undefined}
                        aria-label={item.label}
                        onClick={() => setMobileOpen(false)}
                        className={({ isActive }) =>
                          collapsed
                            ? `flex items-center gap-3 px-3 py-2 text-sm font-medium transition-colors md:mx-auto md:h-11 md:w-11 md:justify-center md:rounded-full md:p-0 ${
                                isActive
                                  ? "rounded-xl bg-[#181818] text-white"
                                  : "rounded-xl text-[#3F3F3F] hover:bg-[#F3F3F1] md:bg-[#F6F6F4] hover:text-[#181818]"
                              }`
                            : `flex items-center gap-3 rounded-xl px-3 py-2 text-sm font-medium transition-colors ${
                                isActive
                                  ? "bg-[#181818] text-white"
                                  : "text-[#3F3F3F] hover:bg-[#F3F3F1] hover:text-[#181818]"
                              }`
                        }
                      >
                        <Icon className="h-[18px] w-[18px] shrink-0" strokeWidth={1.75} />
                        <span className={collapsed ? "md:hidden truncate" : "truncate"}>
                          {item.label}
                        </span>
                      </NavLink>
                    );
                  })}
                </div>
                {collapsed && (
                  <div className="hidden md:block mx-auto my-2 h-px w-6 bg-[#E5E5E2]" />
                )}
              </div>
            );
          })}
        </nav>

        {/* User footer */}
        <div
          className={`shrink-0 border-t border-[#E5E5E2] p-3 ${
            collapsed ? "md:flex md:flex-col md:items-center md:gap-2" : ""
          }`}
        >
          {collapsed ? (
            <>
              <div
                className="hidden md:flex h-10 w-10 items-center justify-center rounded-full bg-[#F3F3F1] text-[#181818]"
                title={`${user?.full_name || "User"} (${user?.role || ""})`}
              >
                <User className="h-[18px] w-[18px]" strokeWidth={1.75} />
              </div>
              <button
                type="button"
                onClick={() => void handleLogout()}
                title="Sign out"
                aria-label="Sign out"
                className="flex w-full md:w-10 md:h-10 items-center justify-center gap-2 rounded-full border border-[#D4D4D0] bg-white px-3 py-1.5 md:p-0 text-xs font-medium text-[#181818] hover:bg-[#F3F3F1] transition-colors"
              >
                <LogOut className="h-4 w-4" strokeWidth={1.75} />
                <span className="md:hidden">Sign out</span>
              </button>
            </>
          ) : (
            <>
              <div className="mb-3 flex items-center gap-2.5 px-1">
                <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-[#F3F3F1] text-[#181818]">
                  <User className="h-4 w-4" strokeWidth={1.75} />
                </div>
                <div className="min-w-0">
                  <div className="truncate text-xs font-semibold text-[#181818]">
                    {user?.full_name}
                  </div>
                  <div className="truncate text-[11px] text-[#737373]">
                    {user?.email}
                  </div>
                </div>
              </div>
              <div className="mb-3 flex items-center gap-1.5 px-1">
                <span className="rounded-full border border-[#E5E5E2] bg-[#F3F3F1] px-2 py-0.5 text-[10px] font-medium uppercase text-[#3F3F3F]">
                  {user?.role}
                </span>
                {user?.mfa_enabled && (
                  <span className="rounded-full bg-[#181818] px-2 py-0.5 text-[10px] font-medium text-white">
                    MFA
                  </span>
                )}
              </div>
              <button
                type="button"
                onClick={() => void handleLogout()}
                className="flex w-full items-center justify-center gap-2 rounded-full border border-[#D4D4D0] bg-white px-3 py-2 text-xs font-medium text-[#181818] hover:bg-[#F3F3F1] transition-colors"
              >
                <LogOut className="h-3.5 w-3.5" strokeWidth={1.75} />
                Sign out
              </button>
            </>
          )}
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex min-w-0 flex-1 flex-col">
        <div className="sticky top-0 z-20 md:bg-[#F6F6F4] md:px-3 md:pt-3">
          <header className="flex h-16 shrink-0 items-center justify-between border-b border-[#E5E5E2] bg-white px-4 md:rounded-2xl md:border md:px-7 md:shadow-sm">
          <div className="flex items-center gap-3 min-w-0">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              aria-label="Open navigation menu"
              className="flex md:hidden h-9 w-9 items-center justify-center rounded-full border border-[#E5E5E2] text-[#181818] hover:bg-[#F3F3F1]"
            >
              <Menu className="h-[18px] w-[18px]" strokeWidth={1.85} />
            </button>
            <span className="truncate text-sm font-semibold text-[#181818]">
              {org?.name || "Organization"}
            </span>
            <Badge tone={org?.mode === "live" ? "solid" : "neutral"}>
              {org?.mode === "live" ? "Live mode" : "Simulation mode"}
            </Badge>
          </div>
          <div className="flex items-center gap-4 text-xs text-[#666660]">
            <span className="hidden lg:inline">
              Process: Connect → Analyze → Approve → Execute
            </span>
            <span className="hidden sm:inline rounded-full border border-[#E5E5E2] bg-[#F6F6F4] px-3 py-1">
              Budget{" "}
              <strong className="text-[#181818]">
                ${Number(org?.monthly_budget_usd || 0).toLocaleString()}
              </strong>
            </span>
          </div>
        </header>
        </div>

        <main className="flex-1 overflow-y-auto p-4 md:p-7">
          <div className="mx-auto max-w-7xl">
            <Outlet />
          </div>
        </main>
      </div>
    </div>
  );
}
