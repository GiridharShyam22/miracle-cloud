import { useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import {
  CheckCircle2,
  Clock,
  Eye,
  Play,
  Search,
  ShieldAlert,
  ShieldCheck,
} from "lucide-react";
import { Badge, Button, Card, PageHeader } from "../components/ui/primitives";
import { useAuth } from "../context/AuthContext";
import { api, request, type ApprovalItem } from "../services/api";

const operations: Record<string, string> = {
  schedule: "Schedule EC2 off-hours · 60% billed runtime",
  resize: "Resize EC2 · 75% of baseline cost",
  storage: "Archive unattached EBS · 20% retained cost",
};
const money = (value: number) =>
  value.toLocaleString("en-US", { style: "currency", currency: "USD" });

type LiveAdvisory = {
  id: string;
  accountName: string;
  accountId: string;
  runId: string;
  title: string;
  action: string;
  estimate: string;
  risk: string;
  impact: string;
  reason: string;
  status: string;
  data_source: string;
  evidence: {
    rank?: number;
    resource?: string;
    environment?: string;
    baseline?: string;
    rate?: string;
    peak?: Record<string, number>;
    cpu_week_change?: number;
    storage_gb?: number;
  };
};

type ApprovalSummary = {
  pending: number;
  approved: number;
  executed: number;
  blocked: number;
  failed: number;
  verified_usd: string;
};

export function ApprovalCenterPage() {
  const [params] = useSearchParams();
  const run = params.get("run_id") || "";
  return <Queue key={run} run={run} />;
}

function Queue({ run }: { run: string }) {
  const { hasRole } = useAuth();
  const admin = hasRole("cloud_admin");
  const [filter, setFilter] = useState("");
  const [riskFilter, setRiskFilter] = useState("");
  const [query, setQuery] = useState("");
  const [offset, setOffset] = useState(0);
  const [revision, refresh] = useState(0);
  const [items, setItems] = useState<ApprovalItem[]>();
  const [summary, setSummary] = useState<ApprovalSummary | null>(null);
  const [liveItems, setLiveItems] = useState<LiveAdvisory[]>([]);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [review, setReview] = useState("");
  const [comment, setComment] = useState("");

  useEffect(() => {
    let active = true;
    setItems(undefined);
    setReview("");
    setComment("");
    api
      .listApprovals(filter, run, offset)
      .then((res) => {
        if (active) setItems(res.items);
      })
      .catch((e) => {
        if (active) setError(e.message);
      });
    api
      .getApprovalsSummary()
      .then((res) => {
        if (active) setSummary(res);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [run, filter, offset, revision]);

  // Also load read-only live AWS recommendations so connected live accounts populate Approvals.
  useEffect(() => {
    let active = true;
    const loadLive = async () => {
      try {
        const accounts = await api.listCloudAccounts();
        const liveAccounts = accounts.filter(
          (a) => a.mode === "live" && a.last_synced_at,
        );
        const gathered: LiveAdvisory[] = [];
        for (const acc of liveAccounts) {
          const hist = await request<{
            items: { id: string; data_source?: string }[];
          }>(`/api/v1/agents/runs?account_id=${encodeURIComponent(acc.id)}`);
          const latestRunId = run || hist.items[0]?.id;
          if (!latestRunId) continue;
          const recs = await request<
            Omit<LiveAdvisory, "accountName" | "accountId" | "runId">[]
          >(`/api/v1/recommendations?run_id=${encodeURIComponent(latestRunId)}`);
          for (const r of recs) {
            if (r.data_source === "aws_live") {
              gathered.push({
                ...r,
                accountName: acc.name,
                accountId: acc.id,
                runId: latestRunId,
              });
            }
          }
        }
        if (active) setLiveItems(gathered);
      } catch {
        // Live advisory lookup is best-effort
      }
    };
    void loadLive();
    return () => {
      active = false;
    };
  }, [run, revision]);

  async function act(
    row: ApprovalItem,
    choice: "approved" | "rejected" | "execute",
  ) {
    setBusy(true);
    setError("");
    setMessage("");
    try {
      if (choice === "execute" && row.decision_id) {
        const { execution: ex } = await api.simulate(row.id, row.decision_id);
        setMessage(
          ex.status === "verified"
            ? "Simulation verified. Monthly cost decreased by " +
                money(ex.verification_result.verified_monthly_savings_usd!) +
                "."
            : ex.verification_result.reason || "Simulation blocked.",
        );
      } else if (choice !== "execute") {
        await api.decideApproval(row.id, {
          decision: choice,
          comment: comment.trim() || undefined,
        });
        setMessage(
          choice === "approved"
            ? "Approved. The simulation has not run yet."
            : "Rejected. No changes were made.",
        );
      }
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
      setReview("");
      refresh((n) => n + 1);
    }
  }

  const normalizedQuery = query.trim().toLowerCase();

  const filteredSimItems = useMemo(() => {
    if (!items) return undefined;
    return items.filter((row) => {
      if (riskFilter && row.risk_level !== riskFilter) return false;
      if (!normalizedQuery) return true;
      const haystack = [
        row.title,
        row.account,
        row.action_type,
        row.evidence.resource,
        row.reasoning,
      ]
        .filter(Boolean)
        .join(" ")
        .toLowerCase();
      return haystack.includes(normalizedQuery);
    });
  }, [items, riskFilter, normalizedQuery]);

  const filteredLiveItems = useMemo(() => {
    return liveItems.filter((row) => {
      if (riskFilter && row.risk !== riskFilter) return false;
      if (!normalizedQuery) return true;
      const haystack = [
        row.title,
        row.accountName,
        row.action,
        row.evidence.resource,
        row.reason,
      ]
        .filter(Boolean)
        .join(" ")
        .toLowerCase();
      return haystack.includes(normalizedQuery);
    });
  }, [liveItems, riskFilter, normalizedQuery]);

  const liveSavingsTotal = liveItems.reduce(
    (sum, r) => sum + (Number(r.estimate) || 0),
    0,
  );

  return (
    <div className="space-y-5 text-sm text-[#3F3F3F]">
      <PageHeader
        title="Approval Center"
        subtitle="Human-in-the-loop governance · Separate approval and execution gates."
        action={
          <div className="flex flex-wrap gap-2">
            <select
              aria-label="Decision status"
              disabled={busy}
              className="rounded-lg bg-white border border-[#D4D4D0] px-3 py-2 text-xs text-[#181818]"
              value={filter}
              onChange={(e) => {
                setFilter(e.target.value);
                setOffset(0);
              }}
            >
              <option value="">All statuses</option>
              <option value="pending_approval">Pending review</option>
              {["approved", "executed", "blocked", "failed", "rejected"].map(
                (s) => (
                  <option key={s} value={s}>
                    {s[0].toUpperCase() + s.slice(1)}
                  </option>
                ),
              )}
            </select>
            <select
              aria-label="Risk level"
              className="rounded-lg bg-white border border-[#D4D4D0] px-3 py-2 text-xs text-[#181818]"
              value={riskFilter}
              onChange={(e) => setRiskFilter(e.target.value)}
            >
              <option value="">All risks</option>
              <option value="low">Low risk</option>
              <option value="medium">Medium risk</option>
              <option value="high">High risk</option>
            </select>
          </div>
        }
      />

      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <Card className="p-4">
          <div className="flex items-center justify-between text-xs text-[#666660]">
            <span>Pending review</span>
            <Clock className="h-4 w-4" />
          </div>
          <div className="mt-2 text-2xl font-semibold text-[#181818] tabular-nums">
            {(summary?.pending ?? 0) + liveItems.length}
          </div>
          <div className="mt-1 text-[11px] text-[#666660]">
            {summary?.pending ?? 0} simulated · {liveItems.length} live advisory
          </div>
        </Card>
        <Card className="p-4">
          <div className="flex items-center justify-between text-xs text-[#666660]">
            <span>Approved (awaiting run)</span>
            <ShieldCheck className="h-4 w-4" />
          </div>
          <div className="mt-2 text-2xl font-semibold text-[#181818] tabular-nums">
            {summary?.approved ?? 0}
          </div>
          <div className="mt-1 text-[11px] text-[#666660]">
            Ready for simulation gate
          </div>
        </Card>
        <Card className="p-4">
          <div className="flex items-center justify-between text-xs text-[#666660]">
            <span>Executed &amp; verified</span>
            <CheckCircle2 className="h-4 w-4" />
          </div>
          <div className="mt-2 text-2xl font-semibold text-[#181818] tabular-nums">
            {summary?.executed ?? 0}
          </div>
          <div className="mt-1 text-[11px] text-[#666660]">
            {(summary?.blocked ?? 0) + (summary?.failed ?? 0)} blocked / failed
          </div>
        </Card>
        <Card className="p-4">
          <div className="flex items-center justify-between text-xs text-[#666660]">
            <span>Savings identified</span>
            <ShieldAlert className="h-4 w-4" />
          </div>
          <div className="mt-2 text-2xl font-semibold text-[#181818] tabular-nums">
            {money(Number(summary?.verified_usd || 0) + liveSavingsTotal)}
          </div>
          <div className="mt-1 text-[11px] text-[#666660]">
            {money(Number(summary?.verified_usd || 0))} verified ·{" "}
            {money(liveSavingsTotal)} live est.
          </div>
        </Card>
      </div>

      <Card className="p-4 flex flex-wrap items-center justify-between gap-3 bg-[#F6F6F4]">
        <div className="flex items-center gap-2 text-xs text-[#3F3F3F]">
          <ShieldCheck className="h-4 w-4 text-[#181818]" />
          <span>
            <strong>Safety Gate:</strong> Simulated actions require explicit
            approval then a separate execution step. Live AWS recommendations
            remain strictly read-only.
          </span>
        </div>
        <div className="flex items-center gap-3 text-xs font-medium text-[#181818]">
          {run && (
            <Link className="underline underline-offset-4" to="/approvals">
              Show all runs
            </Link>
          )}
          <Link className="underline underline-offset-4" to="/executions">
            Execution history →
          </Link>
        </div>
      </Card>

      <div className="relative">
        <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#666660]" />
        <input
          type="search"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Search by resource ID, account, action, or reasoning…"
          className="w-full rounded-lg border border-[#D4D4D0] bg-white py-2 pl-9 pr-3 text-sm text-[#181818] placeholder:text-[#8A8A84] focus:border-[#181818] focus:outline-none"
        />
      </div>

      {!admin && (
        <p className="text-xs text-[#666660]">
          Read only. A Cloud Administrator or Owner must approve and run
          simulations.
        </p>
      )}
      {error && <p role="alert">{error}</p>}
      {message && (
        <p
          role="status"
          className="rounded-lg border border-[#D4D4D0] bg-[#F6F6F4] px-4 py-2.5 text-sm font-medium text-[#181818]"
        >
          {message}
        </p>
      )}

      {filteredLiveItems.length > 0 && (
        <section className="space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-[#181818]">
              Live AWS Advisory Queue ({filteredLiveItems.length})
            </h2>
            <Badge tone="solid">Read-only · Human review</Badge>
          </div>
          {filteredLiveItems.map((row) => (
            <Card key={row.id} className="p-5 space-y-3">
              <div className="flex flex-wrap items-center gap-2">
                <h3 className="mr-auto font-semibold text-base text-[#181818]">
                  {operations[row.action] || row.title}
                </h3>
                <Badge tone="neutral">{row.risk} risk</Badge>
                <Badge tone="solid">aws_live</Badge>
              </div>
              <p className="break-words text-xs text-[#525252]">
                {row.accountName} ·{" "}
                <strong className="text-[#181818]">
                  {row.evidence.resource}
                </strong>{" "}
                · {row.evidence.environment || "live"} · Run{" "}
                {row.runId.slice(0, 8)}
              </p>
              <div className="flex flex-wrap gap-4 rounded-lg bg-[#F6F6F4] p-3 text-xs">
                {row.evidence.baseline && (
                  <span>
                    Baseline {money(Number(row.evidence.baseline))}/mo
                  </span>
                )}
                <strong className="text-[#181818]">
                  Estimated savings {money(Number(row.estimate))}/mo
                </strong>
                {row.evidence.rate && (
                  <span>Scenario rate {Number(row.evidence.rate) * 100}%</span>
                )}
              </div>
              <p className="text-sm text-[#3F3F3F]">
                {row.reason} {row.impact}
              </p>
              <div className="flex flex-wrap items-center justify-between gap-2 border-t border-[#E5E5E2] pt-3 text-xs text-[#666660]">
                <span>
                  Automatic mutation is disabled for live AWS accounts. Review
                  and apply manually in AWS Console.
                </span>
                <Link
                  to={`/recommendations?account=${row.accountId}&run=${row.runId}`}
                  className="inline-flex items-center gap-1 font-medium text-[#181818] hover:underline"
                >
                  <Eye className="h-3.5 w-3.5" /> Inspect evidence
                </Link>
              </div>
            </Card>
          ))}
        </section>
      )}

      <section className="space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-semibold text-[#181818]">
            Simulation Approval Queue ({filteredSimItems?.length ?? 0})
          </h2>
          <Badge tone="neutral">Simulated AWS</Badge>
        </div>

        {!filteredSimItems && !error && (
          <p className="text-sm text-[#666660]">Loading decisions…</p>
        )}
        {filteredSimItems?.length === 0 && (
          <Card className="p-6 text-center space-y-2">
            <p className="text-sm text-[#3F3F3F]">
              No matching simulation approvals found.
            </p>
            <div className="flex flex-wrap justify-center gap-3 pt-1">
              <Link
                className="inline-flex items-center gap-1.5 rounded-full bg-[#181818] px-4 py-2 text-xs font-medium text-white hover:opacity-90"
                to="/agents"
              >
                <Play className="h-3.5 w-3.5" /> Run Analysis Agents
              </Link>
              <Link
                className="inline-flex items-center gap-1.5 rounded-full border border-[#D4D4D0] bg-white px-4 py-2 text-xs font-medium text-[#181818] hover:bg-[#F6F6F4]"
                to="/recommendations"
              >
                View Recommendations
              </Link>
            </div>
          </Card>
        )}
        {filteredSimItems?.map((row) => {
          const e = row.evidence,
            pending = ["advisory", "pending_approval"].includes(row.status);
          const supported =
            Object.hasOwn(operations, row.action_type) &&
            !!e.resource &&
            !!e.baseline;
          const approved = row.status === "approved" && !!row.decision_id;
          const selected = review === row.id;
          return (
            <Card
              key={row.id}
              className={
                "p-5 space-y-3 " + (selected ? "ring-2 ring-[#181818]" : "")
              }
            >
              <div className="flex flex-wrap gap-2 items-center">
                <h3 className="font-semibold text-base text-[#181818] mr-auto">
                  {operations[row.action_type] || row.title}
                </h3>
                <Badge tone="neutral">{row.risk_level} risk</Badge>
                <Badge tone={row.status === "executed" ? "solid" : "neutral"}>
                  {pending ? "Pending review" : row.status}
                </Badge>
              </div>
              <p className="break-words text-xs text-[#525252]">
                {row.account} ·{" "}
                <strong className="text-[#181818]">{e.resource}</strong> ·{" "}
                {e.environment} · {e.model} · {e.state}
              </p>
              <p className="text-xs text-[#666660]">
                {new Date(row.created_at).toLocaleString()} · Run{" "}
                {row.analysis_run_id.slice(0, 8)}
              </p>
              <div className="flex flex-wrap gap-4 bg-[#F6F6F4] rounded-lg p-3 text-xs">
                {e.baseline && (
                  <span>Baseline {money(Number(e.baseline))}/mo</span>
                )}
                <span>
                  Estimated savings {money(row.estimated_monthly_savings_usd)}
                  /mo
                </span>
                {row.verified_monthly_savings_usd != null && (
                  <strong className="text-[#181818]">
                    Verified simulation{" "}
                    {money(row.verified_monthly_savings_usd)}/mo
                  </strong>
                )}
              </div>
              <p>
                {row.reasoning} {row.performance_impact}
              </p>
              {e.peak && (
                <p className="text-xs text-[#666660]">
                  30-day peaks ·{" "}
                  {Object.entries(e.peak)
                    .map(([k, v]) => k.replaceAll("_", " ") + " " + v)
                    .join(" · ")}
                </p>
              )}
              {row.decided_at && (
                <p className="text-xs break-words text-[#666660]">
                  Decision recorded {new Date(row.decided_at).toLocaleString()}{" "}
                  {row.comment && " · " + row.comment}
                </p>
              )}
              {admin && (pending || approved) && (
                <div className="border-t border-[#E5E5E2] pt-3 flex flex-wrap gap-3 items-center">
                  {!selected ? (
                    <Button
                      variant="outline"
                      disabled={busy}
                      onClick={() => {
                        setReview(row.id);
                        setComment("");
                        setMessage("");
                      }}
                    >
                      {pending ? "Review decision" : "Review execution"}
                    </Button>
                  ) : (
                    <>
                      <p className="w-full font-medium text-[#181818]">
                        {pending ? "Decide on" : "Run"} this simulation for{" "}
                        {e.resource} in {row.account}?
                      </p>
                      {pending ? (
                        <>
                          <input
                            aria-label="Decision comment"
                            className="rounded-lg border border-[#D4D4D0] px-3 py-2 text-sm max-w-full"
                            placeholder="Optional comment"
                            maxLength={1000}
                            value={comment}
                            onChange={(event) => setComment(event.target.value)}
                          />
                          <Button
                            disabled={busy || !supported}
                            onClick={() => act(row, "approved")}
                          >
                            Approve simulation
                          </Button>
                          <Button
                            disabled={busy}
                            variant="danger"
                            onClick={() => act(row, "rejected")}
                          >
                            Reject
                          </Button>
                        </>
                      ) : (
                        <Button
                          disabled={busy || !supported}
                          onClick={() => act(row, "execute")}
                        >
                          Run simulation
                        </Button>
                      )}
                      <Button
                        variant="outline"
                        disabled={busy}
                        onClick={() => setReview("")}
                      >
                        Cancel
                      </Button>
                    </>
                  )}
                </div>
              )}
            </Card>
          );
        })}
      </section>

      <div className="flex gap-3">
        <Button
          disabled={busy || !offset}
          variant="outline"
          onClick={() => setOffset(offset - 25)}
        >
          Previous
        </Button>
        <Button
          disabled={busy || items?.length !== 25}
          variant="outline"
          onClick={() => setOffset(offset + 25)}
        >
          Next
        </Button>
      </div>
    </div>
  );
}
