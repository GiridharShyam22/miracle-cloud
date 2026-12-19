import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import {
  CheckCircle2,
  Download,
  History,
  Search,
  ShieldAlert,
  ShieldCheck,
} from "lucide-react";
import { Badge, Button, Card, PageHeader } from "../components/ui/primitives";
import { api, type ExecutionItem } from "../services/api";

const money = (value: number) =>
  value.toLocaleString("en-US", { style: "currency", currency: "USD" });

function exportCsv(rows: ExecutionItem[]) {
  const header = [
    "Executed At",
    "Action",
    "Resource",
    "Mode",
    "Status",
    "Previous State",
    "New State",
    "Previous Cost USD",
    "New Cost USD",
    "Verified Savings USD/mo",
  ];
  const lines = rows.map((ex) => [
    ex.executed_at,
    ex.pre_check_result?.action_type || "",
    ex.pre_check_result?.resource_external_id || "",
    ex.mode,
    ex.status,
    ex.verification_result?.previous_state || "",
    ex.verification_result?.new_state || "",
    ex.verification_result?.previous_cost?.toFixed(2) ?? "",
    ex.verification_result?.new_cost?.toFixed(2) ?? "",
    ex.verification_result?.verified_monthly_savings_usd?.toFixed(2) ?? "",
  ]);
  const csv = [header, ...lines]
    .map((r) => r.map((v) => `"${String(v).replaceAll('"', '""')}"`).join(","))
    .join("\n");
  const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `nimbusiq-executions-${new Date().toISOString().slice(0, 10)}.csv`;
  link.click();
  URL.revokeObjectURL(url);
}

export function ExecutionHistoryPage() {
  const [offset, setOffset] = useState(0);
  const [items, setItems] = useState<ExecutionItem[]>([]);
  const [statusFilter, setStatusFilter] = useState("");
  const [query, setQuery] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    const load = async () => {
      setLoading(true);
      try {
        const res = await api.listExecutions(offset);
        if (active) setItems(res.items);
      } catch (err) {
        if (active)
          setError(
            err instanceof Error
              ? err.message
              : "Failed to load execution history",
          );
      } finally {
        if (active) setLoading(false);
      }
    };
    setItems([]);
    setError(null);
    void load();
    return () => {
      active = false;
    };
  }, [offset]);

  const stats = useMemo(() => {
    let verified = 0;
    let blocked = 0;
    let savings = 0;
    for (const ex of items) {
      if (ex.status === "verified") {
        verified += 1;
        savings += ex.verification_result?.verified_monthly_savings_usd ?? 0;
      } else {
        blocked += 1;
      }
    }
    return { total: items.length, verified, blocked, savings };
  }, [items]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return items.filter((ex) => {
      if (statusFilter && ex.status !== statusFilter) return false;
      if (!q) return true;
      const text = [
        ex.pre_check_result?.action_type,
        ex.pre_check_result?.resource_external_id,
        ex.status,
        ex.mode,
      ]
        .filter(Boolean)
        .join(" ")
        .toLowerCase();
      return text.includes(q);
    });
  }, [items, statusFilter, query]);

  return (
    <div className="space-y-5">
      <PageHeader
        title="Execution History"
        subtitle="Audit log of pre-checked simulations and verified monthly cost changes."
        action={
          <div className="flex flex-wrap gap-2">
            <select
              aria-label="Filter execution status"
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="rounded-lg border border-[#D4D4D0] bg-white px-3 py-2 text-xs text-[#181818]"
            >
              <option value="">All statuses</option>
              <option value="verified">Verified</option>
              <option value="blocked">Blocked</option>
              <option value="failed">Failed</option>
            </select>
            <Button
              variant="outline"
              disabled={filtered.length === 0}
              onClick={() => exportCsv(filtered)}
            >
              <Download className="h-3.5 w-3.5" /> Export CSV
            </Button>
          </div>
        }
      />

      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <Card className="p-4">
          <div className="flex items-center justify-between text-xs text-[#666660]">
            <span>Recorded runs</span>
            <History className="h-4 w-4" />
          </div>
          <div className="mt-2 text-2xl font-semibold text-[#181818] tabular-nums">
            {stats.total}
          </div>
          <div className="mt-1 text-[11px] text-[#666660]">Current page</div>
        </Card>
        <Card className="p-4">
          <div className="flex items-center justify-between text-xs text-[#666660]">
            <span>Verified simulations</span>
            <CheckCircle2 className="h-4 w-4" />
          </div>
          <div className="mt-2 text-2xl font-semibold text-[#181818] tabular-nums">
            {stats.verified}
          </div>
          <div className="mt-1 text-[11px] text-[#666660]">
            Passed pre-check gate
          </div>
        </Card>
        <Card className="p-4">
          <div className="flex items-center justify-between text-xs text-[#666660]">
            <span>Blocked / failed</span>
            <ShieldAlert className="h-4 w-4" />
          </div>
          <div className="mt-2 text-2xl font-semibold text-[#181818] tabular-nums">
            {stats.blocked}
          </div>
          <div className="mt-1 text-[11px] text-[#666660]">
            Stopped by safety checks
          </div>
        </Card>
        <Card className="p-4">
          <div className="flex items-center justify-between text-xs text-[#666660]">
            <span>Verified savings</span>
            <ShieldCheck className="h-4 w-4" />
          </div>
          <div className="mt-2 text-2xl font-semibold text-[#181818] tabular-nums">
            {money(stats.savings)}
          </div>
          <div className="mt-1 text-[11px] text-[#666660]">
            Simulated monthly delta
          </div>
        </Card>
      </div>

      <Card className="p-4 bg-[#F6F6F4]">
        <div className="flex flex-wrap items-center justify-between gap-3 text-xs text-[#3F3F3F]">
          <div className="flex items-center gap-2">
            <ShieldCheck className="h-4 w-4 text-[#181818]" />
            <span>
              <strong>Execution Pipeline:</strong> 1. Human Approval → 2.
              Pre-Check Gate (`simulation_gate`) → 3. Cost Verification &amp;
              Append-Only Audit Log.
            </span>
          </div>
          <Link
            to="/approvals"
            className="font-medium text-[#181818] underline underline-offset-4"
          >
            Open Approval Center →
          </Link>
        </div>
      </Card>

      {error && <div role="alert">{error}</div>}

      <div className="relative">
        <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#666660]" />
        <input
          type="search"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Search by action or resource ID…"
          className="w-full rounded-lg border border-[#D4D4D0] bg-white py-2 pl-9 pr-3 text-sm text-[#181818] placeholder:text-[#8A8A84] focus:border-[#181818] focus:outline-none"
        />
      </div>

      <Card className="overflow-hidden">
        <div className="flex items-center justify-between border-b border-[#E5E5E2] px-6 py-4">
          <div className="flex items-center gap-2">
            <History className="h-4 w-4 text-[#181818]" />
            <h2 className="text-sm font-semibold text-[#181818]">
              Recorded simulations ({filtered.length})
            </h2>
          </div>
          <Badge tone="neutral">Live AWS mutation disabled</Badge>
        </div>
        {loading ? (
          <div className="p-8 text-center text-sm text-[#666660]">
            Loading executions…
          </div>
        ) : filtered.length === 0 ? (
          <div className="p-8 text-center space-y-3">
            <p className="text-sm text-[#525252]">
              No executions recorded yet. Approve and run a recommendation in
              the Approval Center to verify cost savings here.
            </p>
            <div className="flex flex-wrap justify-center gap-3">
              <Link
                to="/approvals"
                className="rounded-full bg-[#181818] px-4 py-2 text-xs font-medium text-white hover:opacity-90"
              >
                Go to Approval Center
              </Link>
              <Link
                to="/agents"
                className="rounded-full border border-[#D4D4D0] bg-white px-4 py-2 text-xs font-medium text-[#181818] hover:bg-[#F6F6F4]"
              >
                Open Analysis Agents
              </Link>
            </div>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-[#F6F6F4] text-xs font-medium uppercase text-[#666660]">
                <tr>
                  <th className="px-6 py-3">Executed</th>
                  <th className="px-6 py-3">Action / Resource</th>
                  <th className="px-6 py-3">Mode</th>
                  <th className="px-6 py-3">Status</th>
                  <th className="px-6 py-3">State &amp; Cost Delta</th>
                  <th className="px-6 py-3 text-right">Verified Savings</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E5E5E2]">
                {filtered.map((ex) => (
                  <tr key={ex.id} className="hover:bg-[#FAFAFA]">
                    <td className="px-6 py-3 text-xs text-[#666660]">
                      {new Date(ex.executed_at).toLocaleString()}
                    </td>
                    <td className="px-6 py-3 font-mono text-xs text-[#181818]">
                      <div className="font-semibold">
                        {ex.pre_check_result?.action_type || "—"}
                      </div>
                      <div className="text-[#666660]">
                        {ex.pre_check_result?.resource_external_id || "—"}
                      </div>
                    </td>
                    <td className="px-6 py-3">
                      <Badge tone="neutral">{ex.mode}</Badge>
                    </td>
                    <td className="px-6 py-3">
                      <Badge
                        tone={ex.status === "verified" ? "solid" : "neutral"}
                      >
                        {ex.status}
                      </Badge>
                    </td>
                    <td className="px-6 py-3 text-xs text-[#3F3F3F]">
                      {ex.status !== "verified"
                        ? (ex.pre_check_result?.reasons || ["Blocked"]).join(
                            " · ",
                          )
                        : `${ex.verification_result?.previous_state || "—"} → ${ex.verification_result?.new_state || "—"}`}
                      {ex.status === "verified" && (
                        <div className="mt-0.5 text-[#666660] tabular-nums">
                          {money(ex.verification_result.previous_cost ?? 0)} →{" "}
                          {money(ex.verification_result.new_cost ?? 0)}
                        </div>
                      )}
                    </td>
                    <td className="px-6 py-3 text-right text-xs font-semibold text-[#181818] tabular-nums">
                      {ex.verification_result?.verified_monthly_savings_usd !==
                      undefined
                        ? `${money(ex.verification_result.verified_monthly_savings_usd)}/mo`
                        : "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
      <div className="flex gap-2">
        <Button
          variant="outline"
          disabled={!offset}
          onClick={() => setOffset(offset - 25)}
        >
          Previous
        </Button>
        <Button
          variant="outline"
          disabled={items.length < 25}
          onClick={() => setOffset(offset + 25)}
        >
          Next
        </Button>
      </div>
    </div>
  );
}
