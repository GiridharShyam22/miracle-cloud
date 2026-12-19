import React, { useCallback, useEffect, useMemo, useState } from "react";
import {
  Download,
  Eye,
  FileText,
  Search,
  ShieldCheck,
  Trash2,
  X,
} from "lucide-react";
import {
  Badge,
  Button,
  Card,
  Input,
  PageHeader,
} from "../components/ui/primitives";
import { useAuth } from "../context/AuthContext";
import { api, request } from "../services/api";
import type { AuditLogItem, ReportItem } from "../types/api";

type TemplateKey = "executive" | "forecast" | "recommendations" | "governance";

const TEMPLATES: { key: TemplateKey; label: string; hint: string }[] = [
  {
    key: "executive",
    label: "Executive Summary",
    hint: "Budget, spend, forecast, opportunities, and cloud accounts",
  },
  {
    key: "forecast",
    label: "Cost & Forecast Snapshot",
    hint: "30-day services, spending spikes, and ML forecast projections",
  },
  {
    key: "recommendations",
    label: "Optimization Recommendations",
    hint: "Ranked rightsizing, scheduling, and EBS findings with savings",
  },
  {
    key: "governance",
    label: "Governance & Audit Snapshot",
    hint: "Approval summary and recent append-only audit trail",
  },
];

type PreviewData = {
  title: string;
  data_source: string;
  payload: Record<string, unknown>;
};

function exportAuditCsv(rows: AuditLogItem[]) {
  const header = ["Timestamp", "Event", "Entity Type", "Entity ID", "IP"];
  const lines = rows.map((entry) => [
    entry.created_at,
    entry.event_type,
    entry.entity_type || "",
    entry.entity_id || "",
    entry.ip_address || "",
  ]);
  const csv = [header, ...lines]
    .map((r) => r.map((v) => `"${String(v).replaceAll('"', '""')}"`).join(","))
    .join("\n");
  const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `nimbusiq-audit-${new Date().toISOString().slice(0, 10)}.csv`;
  link.click();
  URL.revokeObjectURL(url);
}

export function ReportsAuditPage() {
  const { hasRole } = useAuth();
  const [reports, setReports] = useState<ReportItem[]>([]);
  const [logs, setLogs] = useState<AuditLogItem[]>([]);
  const [title, setTitle] = useState("");
  const [template, setTemplate] = useState<TemplateKey>("executive");
  const [reportQuery, setReportQuery] = useState("");
  const [auditQuery, setAuditQuery] = useState("");
  const [auditCategory, setAuditCategory] = useState("");
  const [generating, setGenerating] = useState(false);
  const [statusMsg, setStatusMsg] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [preview, setPreview] = useState<PreviewData | null>(null);

  const load = useCallback(async () => {
    try {
      setReports(await api.listReports());
      if (hasRole("org_admin")) {
        setLogs(await api.listAuditLogs(100));
      }
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Unable to load reports and audit logs",
      );
    }
  }, [hasRole]);

  useEffect(() => {
    void load();
  }, [load]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setStatusMsg("");
    setGenerating(true);
    try {
      const [org, accounts] = await Promise.all([
        api.getOrg().catch(() => null),
        api.listCloudAccounts().catch(() => []),
      ]);
      const syncedAccount =
        accounts.find((a) => a.mode === "live" && a.last_synced_at) ||
        accounts.find((a) => a.last_synced_at) ||
        null;

      let latestRunId: string | null = null;
      let runSummary: Record<string, unknown> | null = null;
      let recs: unknown[] = [];

      if (syncedAccount) {
        const hist = await request<{ items: { id: string }[] }>(
          `/api/v1/agents/runs?account_id=${encodeURIComponent(syncedAccount.id)}`,
        ).catch(() => ({ items: [] }));
        latestRunId = hist.items[0]?.id ?? null;
        if (latestRunId) {
          runSummary = await request<Record<string, unknown>>(
            `/api/v1/agents/runs/${encodeURIComponent(latestRunId)}`,
          ).catch(() => null);
          recs = await request<unknown[]>(
            `/api/v1/recommendations?run_id=${encodeURIComponent(latestRunId)}`,
          ).catch(() => []);
        }
      }

      const approvalSummary = await api.getApprovalsSummary().catch(() => null);
      const dataSource: "simulated" | "aws_live" =
        syncedAccount?.mode === "live" ? "aws_live" : "simulated";

      const basePayload: Record<string, unknown> = {
        template,
        generated_at: new Date().toISOString(),
        organization: org
          ? {
              name: org.name,
              slug: org.slug,
              monthly_budget_usd: org.monthly_budget_usd,
            }
          : null,
        cloud_accounts_count: accounts.length,
        active_account: syncedAccount
          ? {
              name: syncedAccount.name,
              account_ref: syncedAccount.account_ref,
              mode: syncedAccount.mode,
              last_synced_at: syncedAccount.last_synced_at,
            }
          : null,
        latest_run_id: latestRunId,
      };

      if (template === "executive") {
        basePayload.summary = runSummary;
        basePayload.recommendations_count = recs.length;
        basePayload.top_recommendations = recs.slice(0, 10);
        basePayload.approvals_summary = approvalSummary;
      } else if (template === "forecast") {
        basePayload.billing = runSummary?.billing ?? null;
        basePayload.forecast = runSummary?.forecast ?? null;
      } else if (template === "recommendations") {
        basePayload.recommendations_count = recs.length;
        basePayload.recommendations = recs;
      } else if (template === "governance") {
        basePayload.approvals_summary = approvalSummary;
        basePayload.recent_audit_events = logs.slice(0, 25).map((l) => ({
          event_type: l.event_type,
          entity_type: l.entity_type,
          created_at: l.created_at,
          ip_address: l.ip_address,
        }));
      }

      await api.createReport({
        title: title.trim(),
        data_source: dataSource,
        payload: basePayload,
      });
      setTitle("");
      setStatusMsg(
        `Generated ${dataSource === "aws_live" ? "live AWS" : "simulated"} snapshot report successfully.`,
      );
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to create report");
    } finally {
      setGenerating(false);
    }
  };

  const handlePreview = async (id: string) => {
    setError(null);
    try {
      const data = await request<PreviewData>(api.downloadReportUrl(id));
      setPreview(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to preview report");
    }
  };

  const handleDelete = async (id: string) => {
    setError(null);
    try {
      await api.deleteReport(id);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to delete report");
    }
  };

  const filteredReports = useMemo(() => {
    const q = reportQuery.trim().toLowerCase();
    if (!q) return reports;
    return reports.filter(
      (r) =>
        r.title.toLowerCase().includes(q) ||
        r.data_source.toLowerCase().includes(q),
    );
  }, [reports, reportQuery]);

  const filteredLogs = useMemo(() => {
    const q = auditQuery.trim().toLowerCase();
    return logs.filter((entry) => {
      if (auditCategory && !entry.event_type.startsWith(auditCategory)) {
        return false;
      }
      if (!q) return true;
      return [entry.event_type, entry.entity_type, entry.ip_address]
        .filter(Boolean)
        .join(" ")
        .toLowerCase()
        .includes(q);
    });
  }, [logs, auditQuery, auditCategory]);

  const liveReportsCount = reports.filter(
    (r) => r.data_source === "aws_live",
  ).length;

  return (
    <div className="space-y-5">
      <PageHeader
        title="Reports & Audit Logs"
        subtitle="Real PostgreSQL snapshot reports and immutable append-only audit trail."
      />

      <div className="grid gap-3 sm:grid-cols-3">
        <Card className="p-4">
          <div className="flex items-center justify-between text-xs text-[#666660]">
            <span>Stored reports</span>
            <FileText className="h-4 w-4" />
          </div>
          <div className="mt-2 text-2xl font-semibold text-[#181818] tabular-nums">
            {reports.length}
          </div>
          <div className="mt-1 text-[11px] text-[#666660]">
            {liveReportsCount} live AWS · {reports.length - liveReportsCount}{" "}
            simulated
          </div>
        </Card>
        <Card className="p-4">
          <div className="flex items-center justify-between text-xs text-[#666660]">
            <span>Audit events</span>
            <ShieldCheck className="h-4 w-4" />
          </div>
          <div className="mt-2 text-2xl font-semibold text-[#181818] tabular-nums">
            {hasRole("org_admin") ? logs.length : "Restricted"}
          </div>
          <div className="mt-1 text-[11px] text-[#666660]">
            Append-only (UPDATE/DELETE revoked)
          </div>
        </Card>
        <Card className="p-4">
          <div className="flex items-center justify-between text-xs text-[#666660]">
            <span>Isolation model</span>
            <ShieldCheck className="h-4 w-4" />
          </div>
          <div className="mt-2 text-lg font-semibold text-[#181818]">
            Tenant-Isolated
          </div>
          <div className="mt-1 text-[11px] text-[#666660]">
            Private storage keyed by org_id + RLS
          </div>
        </Card>
      </div>

      {error && <div role="alert">{error}</div>}
      {statusMsg && (
        <div
          role="status"
          className="rounded-lg border border-[#D4D4D0] bg-[#F6F6F4] px-4 py-2.5 text-sm font-medium text-[#181818]"
        >
          {statusMsg}
        </div>
      )}

      {hasRole("analyst") && (
        <Card className="p-6 space-y-4">
          <div>
            <h2 className="text-sm font-semibold text-[#181818]">
              Generate live snapshot report
            </h2>
            <p className="mt-0.5 text-xs text-[#666660]">
              Pulls real organization budget, cloud accounts, latest agent
              analysis, and recommendations from PostgreSQL.
            </p>
          </div>
          <form
            onSubmit={(e) => void handleCreate(e)}
            className="grid gap-3 md:grid-cols-[1fr_240px_auto] md:items-end"
          >
            <Input
              label="Report Title"
              placeholder="Monthly Cloud Optimization Snapshot"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              required
            />
            <label className="block space-y-1 text-xs font-medium text-[#3F3F3F]">
              <span>Report Template</span>
              <select
                value={template}
                onChange={(e) => setTemplate(e.target.value as TemplateKey)}
                className="w-full rounded-lg border border-[#D4D4D0] bg-white px-3 py-2 text-sm text-[#181818]"
              >
                {TEMPLATES.map((t) => (
                  <option key={t.key} value={t.key}>
                    {t.label}
                  </option>
                ))}
              </select>
            </label>
            <Button type="submit" disabled={generating}>
              {generating ? "Generating…" : "Generate Report"}
            </Button>
          </form>
          <p className="text-xs text-[#666660]">
            {TEMPLATES.find((t) => t.key === template)?.hint}
          </p>
        </Card>
      )}

      <Card className="overflow-hidden">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#E5E5E2] px-6 py-4">
          <div className="flex items-center gap-2">
            <FileText className="h-4 w-4 text-[#181818]" />
            <h2 className="text-sm font-semibold text-[#181818]">
              Private Reports ({filteredReports.length})
            </h2>
          </div>
          <div className="relative w-full sm:w-64">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[#666660]" />
            <input
              type="search"
              value={reportQuery}
              onChange={(e) => setReportQuery(e.target.value)}
              placeholder="Filter reports…"
              className="w-full rounded-lg border border-[#D4D4D0] bg-white py-1.5 pl-8 pr-3 text-xs text-[#181818] focus:border-[#181818] focus:outline-none"
            />
          </div>
        </div>
        {filteredReports.length === 0 ? (
          <div className="p-6 text-sm text-[#666660]">
            No reports match yet. Generate a snapshot report above.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-[#F6F6F4] text-xs font-medium uppercase text-[#666660]">
                <tr>
                  <th className="px-6 py-3">Title</th>
                  <th className="px-6 py-3">Data Source</th>
                  <th className="px-6 py-3">Created</th>
                  <th className="px-6 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E5E5E2]">
                {filteredReports.map((rep) => (
                  <tr key={rep.id} className="hover:bg-[#FAFAFA]">
                    <td className="px-6 py-3 font-medium text-[#181818]">
                      {rep.title}
                    </td>
                    <td className="px-6 py-3">
                      <Badge
                        tone={
                          rep.data_source === "aws_live" ? "solid" : "neutral"
                        }
                      >
                        {rep.data_source}
                      </Badge>
                    </td>
                    <td className="px-6 py-3 text-xs text-[#666660]">
                      {new Date(rep.created_at).toLocaleString()}
                    </td>
                    <td className="px-6 py-3 text-right">
                      <div className="inline-flex items-center gap-3">
                        <button
                          type="button"
                          onClick={() => void handlePreview(rep.id)}
                          className="inline-flex items-center gap-1 text-xs font-medium text-[#181818] hover:underline"
                        >
                          <Eye className="h-3.5 w-3.5" /> Preview
                        </button>
                        <a
                          href={api.downloadReportUrl(rep.id)}
                          className="inline-flex items-center gap-1 text-xs font-medium text-[#181818] hover:underline"
                        >
                          <Download className="h-3.5 w-3.5" /> JSON
                        </a>
                        {hasRole("org_admin") && (
                          <button
                            type="button"
                            onClick={() => void handleDelete(rep.id)}
                            className="inline-flex items-center gap-1 text-xs font-medium text-[#666660] hover:text-[#181818] hover:underline"
                          >
                            <Trash2 className="h-3.5 w-3.5" /> Delete
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {preview && (
        <Card className="p-5 space-y-3 border-2 border-[#181818]">
          <div className="flex items-start justify-between gap-3">
            <div>
              <h3 className="font-semibold text-[#181818]">{preview.title}</h3>
              <div className="mt-1 flex items-center gap-2 text-xs text-[#666660]">
                <Badge
                  tone={
                    preview.data_source === "aws_live" ? "solid" : "neutral"
                  }
                >
                  {preview.data_source}
                </Badge>
                <span>Snapshot JSON preview</span>
              </div>
            </div>
            <button
              type="button"
              onClick={() => setPreview(null)}
              aria-label="Close preview"
              className="rounded-lg p-1.5 text-[#666660] hover:bg-[#F6F6F4] hover:text-[#181818]"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
          <pre className="max-h-96 overflow-auto rounded-lg border border-[#E5E5E2] bg-[#F6F6F4] p-4 text-xs text-[#181818]">
            {JSON.stringify(preview.payload, null, 2)}
          </pre>
        </Card>
      )}

      <Card className="overflow-hidden">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#E5E5E2] px-6 py-4">
          <div className="flex items-center gap-2">
            <ShieldCheck className="h-4 w-4 text-[#181818]" />
            <h2 className="text-sm font-semibold text-[#181818]">
              Immutable Audit Logs ({filteredLogs.length})
            </h2>
          </div>
          {hasRole("org_admin") && (
            <div className="flex flex-wrap items-center gap-2">
              <select
                aria-label="Filter audit category"
                value={auditCategory}
                onChange={(e) => setAuditCategory(e.target.value)}
                className="rounded-lg border border-[#D4D4D0] bg-white px-2.5 py-1.5 text-xs text-[#181818]"
              >
                <option value="">All events</option>
                <option value="auth.">Auth</option>
                <option value="analysis.">Analysis</option>
                <option value="cloud_account.">Cloud Accounts</option>
                <option value="report.">Reports</option>
                <option value="org.">Organization</option>
                <option value="user.">Users</option>
                <option value="approval.">Approvals</option>
                <option value="execution.">Executions</option>
              </select>
              <input
                type="search"
                value={auditQuery}
                onChange={(e) => setAuditQuery(e.target.value)}
                placeholder="Search event or IP…"
                className="w-40 rounded-lg border border-[#D4D4D0] bg-white px-2.5 py-1.5 text-xs text-[#181818] focus:border-[#181818] focus:outline-none"
              />
              <Button
                variant="outline"
                disabled={filteredLogs.length === 0}
                onClick={() => exportAuditCsv(filteredLogs)}
              >
                <Download className="h-3.5 w-3.5" /> CSV
              </Button>
            </div>
          )}
        </div>
        {!hasRole("org_admin") ? (
          <div className="p-6 text-sm text-[#666660]">
            Organization administrator role required to view audit logs.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-[#F6F6F4] text-xs font-medium uppercase text-[#666660]">
                <tr>
                  <th className="px-6 py-3">Timestamp</th>
                  <th className="px-6 py-3">Event</th>
                  <th className="px-6 py-3">Entity</th>
                  <th className="px-6 py-3">IP</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E5E5E2]">
                {filteredLogs.map((entry) => (
                  <tr key={entry.id} className="hover:bg-[#FAFAFA]">
                    <td className="px-6 py-2.5 text-xs text-[#666660]">
                      {new Date(entry.created_at).toLocaleString()}
                    </td>
                    <td className="px-6 py-2.5 font-mono text-xs font-medium text-[#181818]">
                      {entry.event_type}
                    </td>
                    <td className="px-6 py-2.5 text-xs text-[#525252]">
                      {entry.entity_type || "—"}
                    </td>
                    <td className="px-6 py-2.5 font-mono text-xs text-[#666660]">
                      {entry.ip_address || "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  );
}
