import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Badge, Button, Card, PageHeader } from "../components/ui/primitives";
import { useAuth } from "../context/AuthContext";
import { api, type ApprovalItem } from "../services/api";

const operations: Record<string, string> = {
  schedule: "Schedule EC2 off-hours · 60% billed runtime",
  resize: "Resize EC2 · 75% of baseline cost",
  storage: "Archive unattached EBS · 20% retained cost",
};
const money = (value: number) =>
  value.toLocaleString("en-US", { style: "currency", currency: "USD" });

export function ApprovalCenterPage() {
  const [params] = useSearchParams();
  const run = params.get("run_id") || "";
  return <Queue key={run} run={run} />;
}

function Queue({ run }: { run: string }) {
  const { hasRole } = useAuth();
  const admin = hasRole("cloud_admin");
  const [filter, setFilter] = useState("");
  const [offset, setOffset] = useState(0);
  const [revision, refresh] = useState(0);
  const [items, setItems] = useState<ApprovalItem[]>();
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
    return () => {
      active = false;
    };
  }, [run, filter, offset, revision]);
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
  return (
    <div className="space-y-4 text-sm text-slate-700">
      <PageHeader
        title="Approval Center"
        subtitle="Simulated AWS only · Approval and execution are separate steps."
        action={
          <select
            aria-label="Decision status"
            disabled={busy}
            className="rounded-md bg-white border p-2"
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
        }
      />
      <div className="flex flex-wrap gap-4 text-[#181818]">
        {run && <Link className="underline underline-offset-4" to="/approvals">Show all runs</Link>}
        <Link className="underline underline-offset-4" to="/executions">View execution history →</Link>
      </div>
      {!admin && (
        <p className="text-[#666660]">
          Read only. An administrator with MFA must approve and run simulations.
        </p>
      )}
      {error && (
        <p role="alert">
          {error}
        </p>
      )}
      {message && (
        <p role="status">
          {message}
        </p>
      )}
      {!items && !error && <p>Loading decisions…</p>}
      {items?.length === 0 && (
        <Card className="p-6">
          No matching recommendations.{" "}
          <Link className="font-medium text-[#181818] underline underline-offset-4" to="/agents">
            Open Analysis Center
          </Link>
        </Card>
      )}
      {items?.map((row) => {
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
              <h2 className="font-semibold text-base text-[#181818] mr-auto">
                {operations[row.action_type] || row.title}
              </h2>
              <Badge tone="neutral">
                {row.risk_level} risk
              </Badge>
              <Badge tone={row.status === "executed" ? "solid" : "neutral"}>
                {pending ? "Pending review" : row.status}
              </Badge>
            </div>
            <p className="break-words">
              {row.account} · <strong>{e.resource}</strong> · {e.environment} ·{" "}
              {e.model} · {e.state}
            </p>
            <p className="text-xs text-slate-500">
              {new Date(row.created_at).toLocaleString()} · Run{" "}
              {row.analysis_run_id.slice(0, 8)}
            </p>
            <div className="flex flex-wrap gap-4 bg-slate-50 rounded p-3">
              {e.baseline && (
                <span>Baseline {money(Number(e.baseline))}/mo</span>
              )}
              <span>
                Estimated savings {money(row.estimated_monthly_savings_usd)}/mo
              </span>
              {row.verified_monthly_savings_usd != null && (
                <strong className="text-[#181818]">
                  Verified simulation {money(row.verified_monthly_savings_usd)}
                  /mo
                </strong>
              )}
            </div>
            <p>
              {row.reasoning} {row.performance_impact}
            </p>
            {e.peak && (
              <p className="text-xs">
                30-day peaks ·{" "}
                {Object.entries(e.peak)
                  .map(([k, v]) => k.replaceAll("_", " ") + " " + v)
                  .join(" · ")}
              </p>
            )}
            {row.decided_at && (
              <p className="text-xs break-words">
                Decision recorded {new Date(row.decided_at).toLocaleString()}{" "}
                {row.comment && " · " + row.comment}
              </p>
            )}
            {admin && (pending || approved) && (
              <div className="border-t pt-3 flex flex-wrap gap-3 items-center">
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
                    <p className="w-full font-medium">
                      {pending ? "Decide on" : "Run"} this simulation for{" "}
                      {e.resource} in {row.account}?
                    </p>
                    {pending ? (
                      <>
                        <input
                          aria-label="Decision comment"
                          className="rounded border p-2 max-w-full"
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
