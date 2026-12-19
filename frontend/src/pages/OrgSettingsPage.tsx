import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import {
  Building2,
  KeyRound,
  Lock,
  ShieldCheck,
  UserPlus,
  Users,
} from "lucide-react";
import {
  Badge,
  Button,
  Card,
  Input,
  PageHeader,
} from "../components/ui/primitives";
import { useAuth } from "../context/AuthContext";
import { api, changeSession, request } from "../services/api";
import type { OrgUser, RoleType } from "../types/api";

type AssignableRole = Exclude<RoleType, "platform_admin" | "owner">;

const ROLE_OPTIONS: AssignableRole[] = [
  "viewer",
  "analyst",
  "cloud_admin",
  "org_admin",
];

export function OrgSettingsPage() {
  const { user, org, refresh, hasRole } = useAuth();
  const canEditOrg = hasRole("org_admin");
  const isOwner = user?.role === "owner";

  const [orgName, setOrgName] = useState(org?.name || "");
  const [budget, setBudget] = useState(
    org?.monthly_budget_usd ? String(org.monthly_budget_usd) : "",
  );
  const [orgBusy, setOrgBusy] = useState(false);
  const [orgMsg, setOrgMsg] = useState("");
  const [orgErr, setOrgErr] = useState("");

  const [members, setMembers] = useState<OrgUser[]>([]);
  const [membersErr, setMembersErr] = useState("");
  const [inviteName, setInviteName] = useState("");
  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteRole, setInviteRole] = useState<AssignableRole>("analyst");
  const [inviteBusy, setInviteBusy] = useState(false);
  const [inviteMsg, setInviteMsg] = useState("");

  useEffect(() => {
    if (org) {
      setOrgName(org.name);
      setBudget(String(org.monthly_budget_usd));
    }
  }, [org]);

  const loadMembers = useCallback(async () => {
    if (!canEditOrg) return;
    setMembersErr("");
    try {
      setMembers(await api.listOrgUsers());
    } catch (e) {
      setMembersErr((e as Error).message);
    }
  }, [canEditOrg]);

  useEffect(() => {
    void loadMembers();
  }, [loadMembers]);

  async function saveOrg(e: FormEvent) {
    e.preventDefault();
    setOrgBusy(true);
    setOrgMsg("");
    setOrgErr("");
    try {
      const parsedBudget = Number(budget);
      if (!Number.isFinite(parsedBudget) || parsedBudget <= 0) {
        throw new Error("Monthly budget must be greater than 0.");
      }
      await api.updateOrg({
        name: orgName.trim(),
        monthly_budget_usd: parsedBudget,
      });
      await refresh();
      setOrgMsg("Organization settings updated. Budget risk will reflect the new limit.");
    } catch (e) {
      setOrgErr((e as Error).message);
    } finally {
      setOrgBusy(false);
    }
  }

  async function inviteMember(e: FormEvent) {
    e.preventDefault();
    setInviteBusy(true);
    setInviteMsg("");
    setMembersErr("");
    try {
      await api.createOrgUser({
        full_name: inviteName.trim(),
        email: inviteEmail.trim(),
        role: inviteRole,
      });
      setInviteName("");
      setInviteEmail("");
      setInviteMsg("Invitation created and queued for the new member.");
      await loadMembers();
    } catch (e) {
      setMembersErr((e as Error).message);
    } finally {
      setInviteBusy(false);
    }
  }

  async function changeRole(memberId: string, role: AssignableRole) {
    setMembersErr("");
    try {
      await api.updateUserRole(memberId, role);
      await loadMembers();
    } catch (e) {
      setMembersErr((e as Error).message);
    }
  }

  async function deactivate(memberId: string) {
    setMembersErr("");
    try {
      await api.deactivateOrgUser(memberId);
      await loadMembers();
    } catch (e) {
      setMembersErr((e as Error).message);
    }
  }

  return (
    <div className="space-y-5">
      <PageHeader
        title="Settings & Security"
        subtitle="Manage your organization budget, team RBAC roles, and account security."
      />

      <div className="grid gap-5 lg:grid-cols-2">
        <Card className="p-6 space-y-4">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <Building2 className="h-4 w-4 text-[#181818]" />
              <h2 className="text-sm font-semibold text-[#181818]">
                Organization &amp; Budget
              </h2>
            </div>
            {org && <Badge tone="neutral">{org.slug}</Badge>}
          </div>
          {orgErr && <p role="alert">{orgErr}</p>}
          {orgMsg && (
            <p
              role="status"
              className="rounded-lg border border-[#D4D4D0] bg-[#F6F6F4] px-3 py-2 text-xs font-medium text-[#181818]"
            >
              {orgMsg}
            </p>
          )}
          <form className="space-y-4" onSubmit={(e) => void saveOrg(e)}>
            <Input
              label="Organization name"
              value={orgName}
              onChange={(e) => setOrgName(e.target.value)}
              minLength={2}
              disabled={!canEditOrg || orgBusy}
              required
            />
            <Input
              label="Monthly budget target (USD)"
              type="number"
              min="1"
              step="0.01"
              value={budget}
              onChange={(e) => setBudget(e.target.value)}
              disabled={!canEditOrg || orgBusy}
              required
            />
            {canEditOrg ? (
              <Button disabled={orgBusy}>
                {orgBusy ? "Saving…" : "Save organization settings"}
              </Button>
            ) : (
              <p className="text-xs text-[#666660]">
                Organization administrator role required to update budget settings.
              </p>
            )}
          </form>
        </Card>

        <Card className="p-6 space-y-4">
          <div className="flex items-center gap-2">
            <ShieldCheck className="h-4 w-4 text-[#181818]" />
            <h2 className="text-sm font-semibold text-[#181818]">
              Account &amp; Session Security
            </h2>
          </div>
          <div className="rounded-lg border border-[#E5E5E2] bg-[#F6F6F4] p-4 space-y-2 text-xs">
            <div className="flex items-center justify-between gap-2">
              <span className="text-[#666660]">Signed in as</span>
              <span className="font-medium text-[#181818]">{user?.email}</span>
            </div>
            <div className="flex items-center justify-between gap-2">
              <span className="text-[#666660]">Role</span>
              <Badge tone="neutral">{user?.role}</Badge>
            </div>
            <div className="flex items-center justify-between gap-2">
              <span className="text-[#666660]">TOTP Authenticator (MFA)</span>
              <Badge tone={user?.mfa_enabled ? "solid" : "neutral"}>
                {user?.mfa_enabled ? "Enabled" : "Not enrolled"}
              </Badge>
            </div>
          </div>
          <div className="flex flex-wrap gap-3 pt-1">
            {!user?.mfa_enabled && (
              <Link
                to="/mfa"
                className="inline-flex items-center gap-1.5 rounded-full bg-[#181818] px-4 py-2 text-xs font-medium text-white hover:opacity-90"
              >
                <KeyRound className="h-3.5 w-3.5" /> Set up Authenticator
              </Link>
            )}
            <Button
              variant="outline"
              onClick={async () => {
                await request("/api/v1/auth/logout-all", { method: "POST" });
                changeSession("/login");
              }}
            >
              Sign out everywhere
            </Button>
          </div>
        </Card>
      </div>

      {canEditOrg && (
        <Card className="overflow-hidden">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#E5E5E2] px-6 py-4">
            <div className="flex items-center gap-2">
              <Users className="h-4 w-4 text-[#181818]" />
              <h2 className="text-sm font-semibold text-[#181818]">
                Team &amp; Role Management ({members.length})
              </h2>
            </div>
            <Badge tone="neutral">RBAC enforced server-side</Badge>
          </div>

          <div className="p-6 space-y-5">
            {membersErr && <p role="alert">{membersErr}</p>}
            {inviteMsg && (
              <p
                role="status"
                className="rounded-lg border border-[#D4D4D0] bg-[#F6F6F4] px-3 py-2 text-xs font-medium text-[#181818]"
              >
                {inviteMsg}
              </p>
            )}

            <form
              onSubmit={(e) => void inviteMember(e)}
              className="grid gap-3 md:grid-cols-[1fr_1fr_160px_auto] md:items-end"
            >
              <Input
                label="Full name"
                placeholder="Jane Doe"
                value={inviteName}
                onChange={(e) => setInviteName(e.target.value)}
                minLength={2}
                required
              />
              <Input
                label="Work email"
                type="email"
                placeholder="jane@company.com"
                value={inviteEmail}
                onChange={(e) => setInviteEmail(e.target.value)}
                required
              />
              <label className="block space-y-1 text-xs font-medium text-[#3F3F3F]">
                <span>Role</span>
                <select
                  value={inviteRole}
                  onChange={(e) =>
                    setInviteRole(e.target.value as AssignableRole)
                  }
                  className="w-full rounded-lg border border-[#D4D4D0] bg-white px-3 py-2 text-sm text-[#181818]"
                >
                  {ROLE_OPTIONS.filter((r) => isOwner || r !== "org_admin").map(
                    (role) => (
                      <option key={role} value={role}>
                        {role}
                      </option>
                    ),
                  )}
                </select>
              </label>
              <Button disabled={inviteBusy}>
                <UserPlus className="h-3.5 w-3.5" />
                {inviteBusy ? "Inviting…" : "Invite"}
              </Button>
            </form>

            <div className="overflow-x-auto rounded-lg border border-[#E5E5E2]">
              <table className="w-full text-left text-sm">
                <thead className="bg-[#F6F6F4] text-xs font-medium uppercase text-[#666660]">
                  <tr>
                    <th className="px-4 py-2.5">Member</th>
                    <th className="px-4 py-2.5">Role</th>
                    <th className="px-4 py-2.5">MFA</th>
                    <th className="px-4 py-2.5">Status</th>
                    <th className="px-4 py-2.5 text-right">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#E5E5E2]">
                  {members.map((m) => {
                    const editable =
                      m.id !== user?.user_id &&
                      m.role !== "owner" &&
                      (isOwner || m.role !== "org_admin") &&
                      m.is_active;
                    return (
                      <tr key={m.id} className="hover:bg-[#FAFAFA]">
                        <td className="px-4 py-2.5">
                          <div className="font-medium text-[#181818]">
                            {m.full_name}
                          </div>
                          <div className="text-xs text-[#666660]">
                            {m.email}
                          </div>
                        </td>
                        <td className="px-4 py-2.5">
                          {editable ? (
                            <select
                              aria-label={`Role for ${m.email}`}
                              value={m.role}
                              onChange={(e) =>
                                void changeRole(
                                  m.id,
                                  e.target.value as AssignableRole,
                                )
                              }
                              className="rounded-lg border border-[#D4D4D0] bg-white px-2.5 py-1 text-xs text-[#181818]"
                            >
                              {ROLE_OPTIONS.filter(
                                (r) => isOwner || r !== "org_admin",
                              ).map((role) => (
                                <option key={role} value={role}>
                                  {role}
                                </option>
                              ))}
                            </select>
                          ) : (
                            <Badge tone="neutral">{m.role}</Badge>
                          )}
                        </td>
                        <td className="px-4 py-2.5">
                          <Badge tone={m.mfa_enabled ? "solid" : "neutral"}>
                            {m.mfa_enabled ? "Enabled" : "Off"}
                          </Badge>
                        </td>
                        <td className="px-4 py-2.5 text-xs text-[#525252]">
                          {m.is_active ? "Active" : "Disabled"}
                        </td>
                        <td className="px-4 py-2.5 text-right">
                          {editable ? (
                            <button
                              type="button"
                              onClick={() => void deactivate(m.id)}
                              className="text-xs font-medium text-[#666660] hover:text-[#181818] hover:underline"
                            >
                              Disable
                            </button>
                          ) : (
                            <span className="text-xs text-[#8A8A84]">—</span>
                          )}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>
        </Card>
      )}

      <Card className="p-6 space-y-3">
        <div className="flex items-center gap-2">
          <Lock className="h-4 w-4 text-[#181818]" />
          <h2 className="text-sm font-semibold text-[#181818]">
            Security &amp; Governance Architecture
          </h2>
        </div>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4 text-xs">
          {[
            ["Tenant Isolation", "PostgreSQL Row-Level Security (RLS) per org_id"],
            ["Password Hashing", "Argon2id with per-user salt"],
            ["Secret Encryption", "Fernet symmetric encryption at rest"],
            ["AWS Access", "Read-only STS AssumeRole + External ID"],
          ].map(([label, desc]) => (
            <div
              key={label}
              className="rounded-lg border border-[#E5E5E2] bg-[#F6F6F4] p-3"
            >
              <div className="font-semibold text-[#181818]">{label}</div>
              <div className="mt-1 text-[#666660]">{desc}</div>
            </div>
          ))}
        </div>
      </Card>
    </div>
  );
}
