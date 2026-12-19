import React, { useCallback, useEffect, useState } from "react";
import { Download, FileText, ShieldCheck, Trash2 } from "lucide-react";
import {
  Badge,
  Button,
  Card,
  Input,
  PageHeader,
} from "../components/ui/primitives";
import { useAuth } from "../context/AuthContext";
import { api } from "../services/api";
import type { AuditLogItem, ReportItem } from "../types/api";

export function ReportsAuditPage() {
  const { hasRole } = useAuth();
  const [reports, setReports] = useState<ReportItem[]>([]);
  const [logs, setLogs] = useState<AuditLogItem[]>([]);
  const [title, setTitle] = useState("");
  const [error, setError] = useState<string | null>(null);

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
    try {
      await api.createReport({
        title: title.trim(),
        data_source: "simulated",
        payload: {
          generated_at: new Date().toISOString(),
          note: "Phase 3 snapshot report",
        },
      });
      setTitle("");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to create report");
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

  return (
    <div>
      <PageHeader
        title="Reports & Audit Logs"
        subtitle="Tenant-isolated report files and immutable PostgreSQL append-only audit trail."
      />

      {error && (
        <div className="mb-4 rounded-md border border-red-200 bg-red-50 px-4 py-2 text-sm text-red-700">
          {error}
        </div>
      )}

      {hasRole("analyst") && (
        <Card className="mb-6 p-6">
          <form
            onSubmit={(e) => void handleCreate(e)}
            className="flex flex-wrap items-end gap-3"
          >
            <div className="min-w-[260px] flex-1">
              <Input
                label="New Report Title"
                placeholder="Monthly Cloud Governance Snapshot"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                required
              />
            </div>
            <Button type="submit">Generate Private Report</Button>
          </form>
        </Card>
      )}

      <Card className="mb-6 overflow-hidden">
        <div className="flex items-center gap-2 border-b border-slate-200 px-6 py-4">
          <FileText className="h-4 w-4 text-[#1D4ED8]" />
          <h2 className="text-sm font-semibold text-[#111827]">
            Private Reports ({reports.length})
          </h2>
        </div>
        {reports.length === 0 ? (
          <div className="p-6 text-sm text-slate-500">
            No reports stored yet.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-50 text-xs font-medium uppercase text-slate-500">
                <tr>
                  <th className="px-6 py-3">Title</th>
                  <th className="px-6 py-3">Data Source</th>
                  <th className="px-6 py-3">Created</th>
                  <th className="px-6 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200">
                {reports.map((rep) => (
                  <tr key={rep.id}>
                    <td className="px-6 py-3 font-medium text-[#111827]">
                      {rep.title}
                    </td>
                    <td className="px-6 py-3">
                      <Badge
                        tone={
                          rep.data_source === "aws_live" ? "green" : "amber"
                        }
                      >
                        {rep.data_source}
                      </Badge>
                    </td>
                    <td className="px-6 py-3 text-xs text-slate-500">
                      {new Date(rep.created_at).toLocaleString()}
                    </td>
                    <td className="px-6 py-3 text-right">
                      <div className="inline-flex items-center gap-3">
                        <a
                          href={api.downloadReportUrl(rep.id)}
                          className="inline-flex items-center gap-1 text-xs font-medium text-[#1D4ED8] hover:underline"
                        >
                          <Download className="h-3.5 w-3.5" /> Download
                        </a>
                        {hasRole("org_admin") && (
                          <button
                            onClick={() => void handleDelete(rep.id)}
                            className="inline-flex items-center gap-1 text-xs font-medium text-red-600 hover:underline"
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

      <Card className="overflow-hidden">
        <div className="flex items-center justify-between border-b border-slate-200 px-6 py-4">
          <div className="flex items-center gap-2">
            <ShieldCheck className="h-4 w-4 text-[#1D4ED8]" />
            <h2 className="text-sm font-semibold text-[#111827]">
              Immutable Audit Logs
            </h2>
          </div>
          <Badge tone="blue">Append-Only (UPDATE/DELETE Revoked)</Badge>
        </div>
        {!hasRole("org_admin") ? (
          <div className="p-6 text-sm text-slate-500">
            Organization administrator role required to view audit logs.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-50 text-xs font-medium uppercase text-slate-500">
                <tr>
                  <th className="px-6 py-3">Timestamp</th>
                  <th className="px-6 py-3">Event</th>
                  <th className="px-6 py-3">Entity</th>
                  <th className="px-6 py-3">IP</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200">
                {logs.map((entry) => (
                  <tr key={entry.id}>
                    <td className="px-6 py-2.5 text-xs text-slate-500">
                      {new Date(entry.created_at).toLocaleString()}
                    </td>
                    <td className="px-6 py-2.5 font-mono text-xs font-medium text-[#111827]">
                      {entry.event_type}
                    </td>
                    <td className="px-6 py-2.5 text-xs text-slate-600">
                      {entry.entity_type || "—"}
                    </td>
                    <td className="px-6 py-2.5 font-mono text-xs text-slate-500">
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
