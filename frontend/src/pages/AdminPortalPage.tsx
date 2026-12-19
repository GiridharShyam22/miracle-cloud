import { useCallback, useEffect, useState } from "react";
import { Download, RefreshCw } from "lucide-react";
import { Badge, Button, Card, PageHeader } from "../components/ui/primitives";
import { api } from "../services/api";
import type { AdminOverviewResponse, PortalRequestRecord } from "../types/api";

type AdminSection = "users" | "reports" | "requests";

const SECTION_COPY: Record<AdminSection, { title: string; subtitle: string }> = {
  users: {
    title: "User details",
    subtitle: "Registered users and workspace membership across the platform.",
  },
  reports: {
    title: "Generated reports",
    subtitle: "Reports created by users across workspaces.",
  },
  requests: {
    title: "Requests",
    subtitle: "Cloud integration and access requests submitted by users.",
  },
};

export function AdminPortalPage({ section }: { section: AdminSection }) {
  const [data, setData] = useState<AdminOverviewResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [noteById, setNoteById] = useState<Record<string, string>>({});
  const [statusMsg, setStatusMsg] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      setData(await api.getAdminOverview());
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const handleRequestAction = async (
    req: PortalRequestRecord,
    status: "approved" | "rejected",
  ) => {
    setBusyId(req.id);
    setError("");
    setStatusMsg("");
    try {
      await api.updateAdminRequest(req.id, {
        status,
        admin_note: noteById[req.id] || "",
      });
      setStatusMsg(
        status === "approved"
          ? `Approved ${req.provider.toUpperCase()} request for ${req.user_email}. Account provisioned and synced for analysis.`
          : `Rejected request for ${req.user_email}.`,
      );
      await load();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusyId(null);
    }
  };

  const copy = SECTION_COPY[section];

  return (
    <div className="space-y-6">
      <PageHeader
        title={copy.title}
        subtitle={copy.subtitle}
        action={
          <Button variant="outline" onClick={() => void load()} disabled={loading}>
            <RefreshCw className="h-3.5 w-3.5" />
            Refresh
          </Button>
        }
      />

      {data && (
        <div className="grid gap-3 sm:grid-cols-3">
          <Card className="p-4">
            <div className="text-xs text-[#666660]">Users</div>
            <div className="mt-1.5 text-2xl font-semibold text-[#181818]">
              {data.users.length}
            </div>
          </Card>
          <Card className="p-4">
            <div className="text-xs text-[#666660]">Reports generated</div>
            <div className="mt-1.5 text-2xl font-semibold text-[#181818]">
              {data.reports.length}
            </div>
          </Card>
          <Card className="p-4">
            <div className="text-xs text-[#666660]">Pending requests</div>
            <div className="mt-1.5 text-2xl font-semibold text-[#181818]">
              {data.requests.filter((r) => r.status === "pending").length}
            </div>
          </Card>
        </div>
      )}

      {error && <p role="alert">{error}</p>}
      {statusMsg && <p role="status">{statusMsg}</p>}
      {loading && !data && (
        <p className="text-sm text-[#666660]">Loading…</p>
      )}

      {data && section === "users" && (
        <Card className="overflow-hidden">
          {data.users.length === 0 ? (
            <div className="p-6 text-sm text-[#666660]">No users recorded yet.</div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="border-b border-[#E5E5E2] bg-[#F6F6F4] text-xs font-medium uppercase text-[#666660]">
                  <tr>
                    <th className="px-5 py-3">Name</th>
                    <th className="px-5 py-3">Email</th>
                    <th className="px-5 py-3">Organization</th>
                    <th className="px-5 py-3">Role</th>
                    <th className="px-5 py-3">Status</th>
                    <th className="px-5 py-3">Last activity</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#E5E5E2]">
                  {data.users.map((u) => (
                    <tr key={u.user_id}>
                      <td className="px-5 py-3 font-medium text-[#181818]">
                        {u.full_name}
                      </td>
                      <td className="px-5 py-3 text-[#525252]">{u.email}</td>
                      <td className="px-5 py-3 text-[#525252]">
                        {u.org_name || "—"}{" "}
                        {u.org_slug && (
                          <span className="text-xs text-[#737373]">
                            ({u.org_slug})
                          </span>
                        )}
                      </td>
                      <td className="px-5 py-3">
                        <Badge tone="neutral">{u.role}</Badge>
                      </td>
                      <td className="px-5 py-3">
                        <Badge tone={u.is_active ? "outline" : "neutral"}>
                          {u.is_active ? "Active" : "Disabled"}
                        </Badge>
                      </td>
                      <td className="px-5 py-3 text-xs text-[#666660]">
                        {u.last_login_at
                          ? new Date(u.last_login_at).toLocaleString()
                          : "—"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>
      )}

      {data && section === "reports" && (
        <Card className="overflow-hidden">
          {data.reports.length === 0 ? (
            <div className="p-6 text-sm text-[#666660]">
              No reports have been generated yet.
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="border-b border-[#E5E5E2] bg-[#F6F6F4] text-xs font-medium uppercase text-[#666660]">
                  <tr>
                    <th className="px-5 py-3">Report title</th>
                    <th className="px-5 py-3">Generated by</th>
                    <th className="px-5 py-3">Organization</th>
                    <th className="px-5 py-3">Source</th>
                    <th className="px-5 py-3">Created</th>
                    <th className="px-5 py-3 text-right">File</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#E5E5E2]">
                  {data.reports.map((r) => (
                    <tr key={r.id}>
                      <td className="px-5 py-3 font-medium text-[#181818]">
                        {r.title}
                      </td>
                      <td className="px-5 py-3 text-[#525252]">
                        <div>{r.created_by_name}</div>
                        <div className="text-xs text-[#737373]">
                          {r.created_by_email}
                        </div>
                      </td>
                      <td className="px-5 py-3 text-[#525252]">
                        {r.org_name || r.org_slug || "—"}
                      </td>
                      <td className="px-5 py-3">
                        <Badge tone="neutral">{r.data_source}</Badge>
                      </td>
                      <td className="px-5 py-3 text-xs text-[#666660]">
                        {new Date(r.created_at).toLocaleString()}
                      </td>
                      <td className="px-5 py-3 text-right">
                        {r.org_slug === data.organization.slug ? (
                          <a
                            href={api.downloadReportUrl(r.id)}
                            className="inline-flex items-center gap-1 text-xs font-medium text-[#181818] hover:underline"
                          >
                            <Download className="h-3.5 w-3.5" />
                            Download
                          </a>
                        ) : (
                          <span className="text-xs text-[#737373]">
                            Workspace file
                          </span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>
      )}

      {data && section === "requests" && (
        <div className="space-y-3">
          {data.requests.length === 0 ? (
            <Card className="p-6 text-sm text-[#666660]">
              No requests submitted yet. When a user requests cloud integration
              or access from the User Portal, it will appear here.
            </Card>
          ) : (
            data.requests.map((req) => (
              <Card key={req.id} className="space-y-3 p-5">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="space-y-1">
                    <div className="text-sm font-semibold text-[#181818]">
                      {req.provider.toUpperCase()} ·{" "}
                      {req.request_type.replaceAll("_", " ")}
                    </div>
                    <div className="text-xs text-[#3F3F3F]">
                      <span className="font-medium text-[#181818]">From:</span>{" "}
                      {req.user_name} ({req.user_email}) ·{" "}
                      {req.org_name || req.org_slug}
                    </div>
                    <div className="text-[11px] text-[#737373]">
                      Submitted {new Date(req.created_at).toLocaleString()}
                    </div>
                  </div>
                  <Badge tone={req.status === "approved" ? "solid" : "neutral"}>
                    {req.status}
                  </Badge>
                </div>

                {req.account_ref && (
                  <div className="text-xs text-[#525252]">
                    Account / Project ref:{" "}
                    <span className="font-mono font-medium text-[#181818]">
                      {req.account_ref}
                    </span>
                  </div>
                )}

                <div className="rounded-xl border border-[#E5E5E2] bg-[#F6F6F4] px-3.5 py-2.5 text-sm text-[#181818]">
                  <span className="block text-[11px] font-medium uppercase tracking-wide text-[#737373]">
                    User note
                  </span>
                  <p className="mt-1">{req.details}</p>
                </div>

                {req.status === "pending" ? (
                  <div className="flex flex-wrap items-center gap-2 border-t border-[#E5E5E2] pt-3">
                    <input
                      type="text"
                      placeholder="Admin note (optional)"
                      value={noteById[req.id] ?? req.admin_note ?? ""}
                      onChange={(e) =>
                        setNoteById((prev) => ({
                          ...prev,
                          [req.id]: e.target.value,
                        }))
                      }
                      className="min-w-[220px] flex-1 rounded-full border border-[#D4D4D0] bg-white px-3.5 py-1.5 text-xs text-[#181818] placeholder:text-[#9A9A95]"
                    />
                    <Button
                      variant="primary"
                      disabled={busyId === req.id}
                      onClick={() => void handleRequestAction(req, "approved")}
                    >
                      Approve
                    </Button>
                    <Button
                      variant="danger"
                      disabled={busyId === req.id}
                      onClick={() => void handleRequestAction(req, "rejected")}
                    >
                      Reject
                    </Button>
                  </div>
                ) : (
                  <div className="border-t border-[#E5E5E2] pt-3 text-xs text-[#525252]">
                    <span className="font-medium capitalize text-[#181818]">
                      {req.status}
                    </span>
                    {req.updated_at && (
                      <> · {new Date(req.updated_at).toLocaleString()}</>
                    )}
                    {req.admin_note && (
                      <div className="mt-1 text-[#3F3F3F]">
                        Admin note: {req.admin_note}
                      </div>
                    )}
                  </div>
                )}
              </Card>
            ))
          )}
        </div>
      )}
    </div>
  );
}
