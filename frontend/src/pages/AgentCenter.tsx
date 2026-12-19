import { useEffect, useState, useRef } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { CircleCheck, Play, ArrowUpRight } from "lucide-react";
import { Button, Card, PageHeader } from "../components/ui/primitives";
import { useAuth } from "../context/AuthContext";
import { api, request } from "../services/api";
import type { CloudAccount } from "../types/api";
import { Trend } from "./DashboardPage";

const runs = "/api/v1/agents/runs";
const titles: Record<string, string> = {
  agents: "Analysis Agents",
  forecasting: "Forecasting",
  recommendations: "Recommendations",
};
const AGENT_CATALOG = [
  {
    key: "billing",
    name: "Billing Intelligence Agent",
    role: "Analyzes daily spend, top services, and unusual cost spikes.",
  },
  {
    key: "resource",
    name: "Resource Monitoring Agent",
    role: "Inspects CPU, memory, network, storage, and idle volumes.",
  },
  {
    key: "forecast",
    name: "Cost Forecasting Agent",
    role: "Projects monthly spend and evaluates budget overrun risk.",
  },
  {
    key: "optimization",
    name: "Optimization Intelligence Agent",
    role: "Identifies rightsizing, scheduling, and storage savings.",
  },
  {
    key: "coordinator",
    name: "Cloud Coordinator Agent",
    role: "Combines all findings into a single prioritized summary.",
  },
  {
    key: "approval_gate",
    name: "Approval & Execution Gate Agent",
    role: "Blocks automatic changes until an explicit human approval is recorded.",
  },
];
const money = (s: string) =>
  Number(s).toLocaleString("en-US", { style: "currency", currency: "USD" });
const readable = (s: string) => s.replaceAll("_", " ");
type History = {
  items: { id: string; started_at: string }[];
  groq_enabled: boolean;
};
type Report = {
  through: string;
  conflicts: number;
  opportunities: number;
  estimated_monthly_usd: string;
  brief: { question: string; source: string; reason?: string };
  billing: {
    latest: string;
    week: string;
    prior_week: string;
    month_to_date: string;
    budget_exceeded: boolean;
    services: { name: string; cost: string }[];
    anomalies: {
      day: string;
      actual: string;
      baseline: string;
      increase: string;
    }[];
  };
  monitoring: Record<string, number>;
  forecast: {
    month: string;
    model: string;
    low: string;
    high: string;
    budget: string;
    scope: string;
    risk: string;
    predicted: string;
    backtest: Record<string, string>;
    daily: { day: string; cost: string }[];
  };
};
type Task = { agent: string; mode: string; latency_ms: number };
type Advice = {
  status: string;
  id: string;
  title: string;
  risk: string;
  estimate: string;
  impact: string;
  reason: string;
  evidence: {
    rank: number;
    resource: string;
    environment: string;
    baseline: string;
    rate: string;
    peak: Record<string, number>;
    cpu_week_change?: number;
    storage_gb?: number;
  };
};
const field = "border border-[#D4D4D0] rounded-full bg-white px-3.5 py-2 max-w-full text-sm text-[#181818]";
const link =
  "text-[#181818] inline-flex items-center gap-1 font-medium underline underline-offset-4 hover:text-[#525252]";
const errorText = (e: Error) => e.message;

export function AgentCenter({ view }: { view: string }) {
  const [accounts, setAccounts] = useState<CloudAccount[]>();
  const [params, setParams] = useSearchParams();
  const [error, setError] = useState("");
  useEffect(() => {
    api
      .listCloudAccounts()
      .then((rows) => setAccounts(rows.filter((a) => a.last_synced_at)))
      .catch((e) => setError(errorText(e)));
  }, []);
  const active =
    accounts?.find((a) => a.id === params.get("account")) ?? accounts?.[0];
  return (
    <div className="space-y-5 text-sm text-slate-700">
      <PageHeader
        title={titles[view]}
        subtitle="Simulated AWS · Admin approval required · Live access disabled"
        action={
          active && (
            <select
              className={field}
              aria-label="Simulation account"
              value={active.id}
              onChange={(e) => setParams({ account: e.target.value })}
            >
              {accounts?.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.name} · {a.account_ref}
                </option>
              ))}
            </select>
          )
        }
      />
      {error ? (
        <p role="alert">{error}</p>
      ) : !accounts ? (
        "Loading accounts…"
      ) : !active ? (
        <Card className="p-6">
          No cloud account is synced yet. Submit your cloud details in{" "}
          <Link className={link} to="/setup-guides">
            Connect cloud
          </Link>{" "}
          or sync directly in{" "}
          <Link className={link} to="/cloud-accounts">
            Cloud accounts
          </Link>
          .
        </Card>
      ) : (
        <Account key={active.id} account={active.id} view={view} />
      )}
    </div>
  );
}

function Account({ account, view }: { account: string; view: string }) {
  const { hasRole } = useAuth();
  const [params, setParams] = useSearchParams();
  const [history, setHistory] = useState<History>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const mounted = useRef(false);
  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);
  const [reload, setReload] = useState(0);
  useEffect(() => {
    let current = true;
    request<History>(runs + "?account_id=" + account)
      .then((rows) => {
        if (current) setHistory(rows);
      })
      .catch((e) => {
        if (current) setError(e.message);
      });
    return () => {
      current = false;
    };
  }, [account, reload]);
  const run =
    history?.items.find((i) => i.id === params.get("run"))?.id ??
    history?.items[0]?.id;
  async function start() {
    setBusy(true);
    setError("");
    try {
      const result = await request<{ id: string }>(runs, {
        method: "POST",
        body: JSON.stringify({ account_id: account, use_groq: false }),
      });
      if (!mounted.current) return;
      setHistory(undefined);
      setParams({ account, run: result.id });
      setReload((x) => x + 1);
    } catch (e) {
      setError(errorText(e as Error));
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <Card className="p-4 flex flex-wrap items-center justify-between gap-4">
        {run ? (
          <select
            aria-label="Analysis history"
            className={field}
            value={run}
            onChange={(e) => setParams({ account, run: e.target.value })}
          >
            {history?.items.map((i) => (
              <option key={i.id} value={i.id}>
                {new Date(i.started_at).toLocaleString()}
              </option>
            ))}
          </select>
        ) : (
          <span>{history ? "No analysis yet" : "Loading history…"}</span>
        )}
        {hasRole("analyst") ? (
          <Button onClick={start} disabled={busy || !history}>
            <Play size={15} />
            {busy ? "Running agents…" : "Run analysis"}
          </Button>
        ) : (
          <span>Read only</span>
        )}
      </Card>
      {error && (
        <p role="alert">
          {error}{" "}
          <Link className={link} to="/cloud-accounts">
            Cloud accounts
          </Link>
        </p>
      )}
      {run && (
        <Results key={run + view} run={run} account={account} view={view} />
      )}
    </>
  );
}

function Results({
  run,
  view,
  account,
}: {
  run: string;
  view: string;
  account: string;
}) {
  const [data, setData] = useState<[Report, Task[], Advice[]]>();
  const [error, setError] = useState("");
  useEffect(() => {
    const path = runs + "/" + run;
    Promise.all([
      request<Report>(path),
      view === "agents" ? request<Task[]>(path + "/tasks") : [],
      view === "recommendations"
        ? request<Advice[]>("/api/v1/recommendations?run_id=" + run)
        : [],
    ])
      .then(setData)
      .catch((e) => setError(e.message));
  }, [view, run]);
  if (error) return <p role="alert">{error}</p>;
  if (!data) return <p>Loading findings…</p>;
  const [r, tasks, items] = data,
    f = r.forecast,
    b = r.billing;
  const details = "?account=" + account + "&run=" + run;
  return (
    <>
      <div className="flex flex-wrap gap-3 items-center text-xs">
        <span className="mr-auto">Data through {r.through} UTC</span>
        {Object.keys(titles)
          .filter((v) => v !== view)
          .map((v) => (
            <Link key={v} className={link} to={"/" + v + details}>
              {titles[v]} <ArrowUpRight size={14} />
            </Link>
          ))}
      </div>
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        {[
          ["Month to date", money(b.month_to_date)],
          ["Forecast · " + f.month, money(f.predicted)],
          ["Potential savings / month", money(r.estimated_monthly_usd)],
          ["Opportunities", r.opportunities],
        ].map(([label, value]) => (
          <Card key={label} className="p-4">
            <div className="text-xs text-slate-500">{label}</div>
            <div className="text-xl font-semibold text-slate-900 mt-2 tabular-nums">
              {value}
            </div>
          </Card>
        ))}
      </div>
      {view === "agents" ? (
        <>
          <Card className="p-5">
            <h2 className="font-semibold mb-3 text-[#181818]">
              Active agents ({AGENT_CATALOG.length})
            </h2>
            <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-3">
              {AGENT_CATALOG.map((agent) => {
                const match = tasks.find((t) =>
                  t.agent.toLowerCase().includes(agent.key.split("_")[0]),
                );
                return (
                  <div
                    className="rounded-xl border border-[#E5E5E2] bg-[#F6F6F4] p-4"
                    key={agent.key}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <div className="flex items-center gap-2 font-medium text-[#181818]">
                        <CircleCheck size={16} className="shrink-0 text-[#181818]" />
                        <span>{agent.name}</span>
                      </div>
                    </div>
                    <p className="mt-1.5 text-xs text-[#666660] leading-relaxed">
                      {agent.role}
                    </p>
                    <div className="mt-2.5 text-[11px] font-medium text-[#3F3F3F]">
                      {match
                        ? `${match.mode} · ${match.latency_ms} ms`
                        : "Enforced on approval step"}
                    </div>
                  </div>
                );
              })}
            </div>
            <p className="mt-5 text-[#181818] font-medium">{r.brief.question}</p>
          </Card>
          <div className="grid lg:grid-cols-2 gap-4">
            <Card className="p-5 space-y-3">
              <h2 className="font-semibold">Spending patterns</h2>
              <p>
                Latest day {money(b.latest)} · Last week {money(b.week)} ·
                Previous week {money(b.prior_week)}
              </p>
              {b.budget_exceeded && (
                <p className="rounded-lg border border-[#181818] bg-[#F6F6F4] px-3 py-2 text-xs font-medium text-[#181818]">
                  This account exceeded the organization budget.
                </p>
              )}
              <h3 className="font-medium">
                Spending spikes ({b.anomalies.length})
              </h3>
              {b.anomalies.map((a) => (
                <p key={a.day}>
                  {a.day} · {money(a.actual)} vs {money(a.baseline)} weekday
                  baseline{" "}
                  <strong className="text-[#181818]">
                    +{money(a.increase)}
                  </strong>
                </p>
              ))}
              <h3 className="font-medium">Services · 30 days</h3>
              {b.services.map((s) => (
                <div className="flex justify-between" key={s.name}>
                  {s.name}
                  <span>{money(s.cost)}</span>
                </div>
              ))}
            </Card>
            <Card className="p-5 space-y-3">
              <h2 className="font-semibold">Resource findings · 30 days</h2>
              {Object.entries(r.monitoring).map(([k, v]) => (
                <div
                  key={k}
                  className="capitalize flex justify-between border-b py-1"
                >
                  {readable(k)}
                  <strong>{v}</strong>
                </div>
              ))}
              <p className="text-xs">
                Sizing checks cover EC2 and unattached EBS volumes. Protected
                candidates and incomplete samples are excluded from savings.
              </p>
            </Card>
          </div>
        </>
      ) : view === "forecasting" ? (
        <Card className="p-5 space-y-4">
          <h2 className="font-semibold">Daily forecast · {f.month}</h2>
          <p>
            {f.model} · Sensitivity range {money(f.low)} to {money(f.high)}
          </p>
          <Trend
            label="Daily cost (USD)"
            rows={f.daily.map((d) => ({ day: d.day, amount: Number(d.cost) }))}
          />
          <p>
            Organization budget {money(f.budget)} · Budget risk {f.risk}
            {f.scope === "single_account" &&
              " · Only this account is included."}
          </p>
          <h3 className="font-semibold">
            Mean daily error over four held-out weeks
          </h3>
          {Object.entries(f.backtest).map(([name, value]) => (
            <div key={name} className="flex justify-between">
              {name}
              <span>{money(value)}</span>
            </div>
          ))}
          <p className="text-xs">
            The lowest-error model projects 90 days of history forward, assuming
            similar usage patterns. The range varies each day by one mean
            absolute error and has no guaranteed coverage.
          </p>
        </Card>
      ) : (
        <>
          <p>
            Ranked by risk-adjusted savings and environment. {r.conflicts}{" "}
            competing options excluded. All estimates use simulated monthly
            costs.
          </p>
          <Link to={"/approvals?run_id=" + run} className={link}>
            Review this run in Approval Center →
          </Link>
          {items.map((item) => {
            const e = item.evidence;
            return (
              <Card key={item.id} className="p-5 space-y-2">
                <div className="flex justify-between flex-wrap gap-2">
                  <h2 className="font-semibold">
                    {e.rank}. {item.title}{" "}
                    <span className="text-xs text-slate-500 font-normal">
                      {item.status === "advisory"
                        ? "Pending review"
                        : item.status}
                    </span>
                  </h2>
                  <strong className="text-[#181818]">
                    {money(item.estimate)} / month
                  </strong>
                </div>
                <p className="text-xs break-all">
                  {e.resource} · {e.environment} · {money(e.baseline)} ×{" "}
                  {Number(e.rate) * 100}%
                </p>
                <p>{item.reason}</p>
                <p>
                  <strong className="capitalize">{item.risk} risk</strong> ·{" "}
                  {item.impact}
                </p>
                <p className="text-xs">
                  30-day peaks ·{" "}
                  {Object.entries(e.peak)
                    .map(([k, v]) => readable(k) + " " + v)
                    .join(" · ")}
                  {e.cpu_week_change != null
                    ? " · CPU change " + e.cpu_week_change + " pp"
                    : e.storage_gb != null
                      ? " · " + e.storage_gb + " GB"
                      : ""}
                </p>
              </Card>
            );
          })}
          {!items.length && <p>No eligible opportunities found.</p>}
        </>
      )}
    </>
  );
}
