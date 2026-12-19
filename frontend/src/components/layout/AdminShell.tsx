import { useState } from "react";
import { FileText, Inbox, LogOut, Menu, User, Users } from "lucide-react";
import { NavLink, Outlet, useNavigate } from "react-router-dom";
import { useAuth } from "../../context/AuthContext";
import { NimbusMark } from "../Brand";

const ADMIN_NAV = [
  { to: "/admin/users", label: "Users", icon: Users },
  { to: "/admin/reports", label: "Reports", icon: FileText },
  { to: "/admin/requests", label: "Requests", icon: Inbox },
];

export function AdminShell() {
  const { user, org, logout } = useAuth();
  const navigate = useNavigate();
  const [mobileOpen, setMobileOpen] = useState(false);

  const handleLogout = async () => {
    await logout();
    navigate("/login");
  };

  return (
    <div className="flex min-h-screen bg-[#F6F6F4] text-[#181818]">
      {mobileOpen && (
        <div
          className="fixed inset-0 z-30 bg-black/25 md:hidden"
          onClick={() => setMobileOpen(false)}
          aria-hidden="true"
        />
      )}

      <aside
        className={`fixed inset-y-0 left-0 z-40 flex w-64 flex-col border-r border-[#E5E5E2] bg-white transition-transform duration-200 md:static md:translate-x-0 ${
          mobileOpen ? "translate-x-0" : "-translate-x-full"
        }`}
      >
        <div className="flex h-16 shrink-0 items-center justify-between border-b border-[#E5E5E2] px-5">
          <div className="flex items-center gap-2.5">
            <NimbusMark size={28} />
            <div>
              <div className="text-sm font-bold leading-none tracking-tight text-[#181818]">
                {org?.name || "Miracle"}
              </div>
              <div className="mt-0.5 text-[11px] text-[#737373]">
                Admin Portal
              </div>
            </div>
          </div>
          <button
            type="button"
            onClick={() => setMobileOpen(false)}
            aria-label="Close navigation menu"
            className="flex h-8 w-8 items-center justify-center rounded-full text-[#3F3F3F] hover:bg-[#F3F3F1] md:hidden"
          >
            <Menu className="h-4 w-4" strokeWidth={1.85} />
          </button>
        </div>

        <nav aria-label="Admin navigation" className="flex-1 space-y-1 p-3">
          {ADMIN_NAV.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                onClick={() => setMobileOpen(false)}
                className={({ isActive }) =>
                  `flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium transition-colors ${
                    isActive
                      ? "bg-[#181818] text-white"
                      : "text-[#3F3F3F] hover:bg-[#F3F3F1] hover:text-[#181818]"
                  }`
                }
              >
                <Icon className="h-[18px] w-[18px] shrink-0" strokeWidth={1.75} />
                <span>{item.label}</span>
              </NavLink>
            );
          })}
        </nav>

        <div className="shrink-0 border-t border-[#E5E5E2] p-3">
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
          <button
            type="button"
            onClick={() => void handleLogout()}
            className="flex w-full items-center justify-center gap-2 rounded-full border border-[#D4D4D0] bg-white px-3 py-2 text-xs font-medium text-[#181818] transition-colors hover:bg-[#F3F3F1]"
          >
            <LogOut className="h-3.5 w-3.5" strokeWidth={1.75} />
            Sign out
          </button>
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-16 shrink-0 items-center justify-between border-b border-[#E5E5E2] bg-white px-4 md:px-7">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              aria-label="Open navigation menu"
              className="flex h-9 w-9 items-center justify-center rounded-full border border-[#E5E5E2] text-[#181818] hover:bg-[#F3F3F1] md:hidden"
            >
              <Menu className="h-[18px] w-[18px]" strokeWidth={1.85} />
            </button>
            <span className="text-sm font-semibold text-[#181818]">
              {org?.name || "Miracle"}
            </span>
            <span className="rounded-full border border-[#E5E5E2] bg-[#F3F3F1] px-2.5 py-0.5 text-[11px] font-medium text-[#3F3F3F]">
              {user?.org_slug || org?.slug || "miracle-cloud"}
            </span>
          </div>
          <span className="text-xs text-[#666660]">Owner &amp; Admin Portal</span>
        </header>

        <main className="flex-1 overflow-y-auto p-4 md:p-7">
          <div className="mx-auto max-w-6xl">
            <Outlet />
          </div>
        </main>
      </div>
    </div>
  );
}
