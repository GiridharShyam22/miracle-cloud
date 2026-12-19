import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { lazy, Suspense, type ComponentProps } from "react";
const LazyTrend = lazy(() => import("../components/Trend"));
export function Trend(props: ComponentProps<typeof LazyTrend>) {
  return (
    <Suspense fallback={<div className="h-60">Loading chart…</div>}>
      <LazyTrend {...props} />
    </Suspense>
  );
}
import {
  Cloud,
  Server,
  Wallet,
  CalendarDays,
  Users,
  ArrowRight,
} from "lucide-react";
import { Button, Card, PageHeader } from "../components/ui/primitives";
import { useAuth } from "../context/AuthContext";
import { request } from "../services/api";
import type { CloudAccount, OrgUser } from "../types/api";
type Billing = {
  daily: { date: string; cost_usd: string }[];
  services: { service: string; cost_usd: string }[];
  total_usd: string;
  month_to_date_usd: string;
  resources: number;
};
const units = {
  cpu_pct: "CPU %",
  memory_pct: "Memory %",
  network_mb: "Network MB",
  storage_gb: "Storage GB",
  iops: "IOPS",
};
type Key = keyof typeof units;
type Point = Record<Key, number | null>;
type Resource = {
  id: string;
  account_id: string;
  external_id: string;
  service: string;
  model: string;
  region: string;
  state: string;
  tags: { Name: string; Team: string };
  cost_usd: string;
  latest: Point;
  updated_at: string;
};
type Sample = Point & { observed_on: string };
const usd = (v: string | number) =>
  Number(v).toLocaleString("en-US", { style: "currency", currency: "USD" });
function useData<T>(path: string): { data?: T; error?: string } {
  const [state, set] = useState<{ path: string; data?: T; error?: string }>();
  useEffect(() => {
    let active = true;
    if (path)
      request<T>("/api/v1/" + path)
        .then((data) => {
          if (active) set({ path, data });
        })
        .catch((e) => {
          if (active) set({ path, error: e.message });
        });
    return () => {
      active = false;
    };
  }, [path]);
  return state?.path === path ? state : {};
}
function AccountPicker({ accounts }: { accounts: CloudAccount[] }) {
  const [search, set] = useSearchParams();
  return (
    <select
      aria-label="Filter by account"
      value={search.get("account") || ""}
      onChange={(e) => set(e.target.value ? { account: e.target.value } : {})}
    >
      <option value="">All accounts</option>
      {accounts.map((a) => (
        <option key={a.id} value={a.id}>
          {a.name} · {a.account_ref}
        </option>
      ))}
    </select>
  );
}
function Empty() {
  return (
    <Card className="p-9 text-center">
      <Cloud className="mx-auto text-[#181818] mb-4" strokeWidth={1.75} />
      <h2 className="font-semibold text-[#181818]">No cloud data yet</h2>
      <p className="text-sm my-3 text-[#666660] max-w-md mx-auto">
        Start by choosing your cloud provider to see exactly what inputs our
        agents need, or add a simulated AWS account to run the workflow now.
      </p>
      <div className="flex flex-wrap items-center justify-center gap-3 mt-4">
        <Link
          className="rounded-full bg-[#181818] px-4 py-2 text-sm font-medium text-white hover:bg-[#2E2E2E]"
          to="/setup-guides"
        >
          Connect a cloud
        </Link>
        <Link
          className="rounded-full border border-[#D4D4D0] bg-white px-4 py-2 text-sm font-medium text-[#181818] hover:bg-[#F6F6F4]"
          to="/cloud-accounts"
        >
          Open cloud accounts
        </Link>
      </div>
    </Card>
  );
}
export function DashboardPage({ billing = false }: { billing?: boolean }) {
  const { org, hasRole } = useAuth(),
    admin = hasRole("org_admin");
  const [search] = useSearchParams(),
    account = search.get("account");
  const [days, setDays] = useState(30);
  const { data, error } = useData<Billing>(
    "billing/summary?days=" +
      days +
      (account ? "&account_id=" + encodeURIComponent(account) : ""),
  );
  const { data: accounts = [] } = useData<CloudAccount[]>("cloud-accounts");
  const { data: members = [] } = useData<OrgUser[]>(admin ? "org/users" : "");
  const { data: sim, error: simError } = useData<{
    pending: number;
    approved: number;
    executed: number;
    failed: number;
    blocked: number;
    verified_usd: string;
  }>(
    billing
      ? ""
      : "approvals/summary" +
          (account ? "?account_id=" + encodeURIComponent(account) : ""),
  );
  const last = data?.daily.at(-1);
  const synced = accounts.filter(
    (a) => a.last_synced_at && (!account || account === a.id),
  );
  const stale = synced.some(
    (a) =>
      a.last_synced_at?.slice(0, 10) !== new Date().toISOString().slice(0, 10),
  );
  const activeStep =
    synced.length === 0
      ? 1
      : !sim || (sim.pending === 0 && sim.approved === 0 && sim.executed === 0)
        ? 2
        : sim.pending > 0 || sim.approved > 0
          ? 3
          : 4;
  const workflowStages = [
    {
      step: 1,
      title: "Connect",
      detail: synced.length
        ? `${synced.length} account${synced.length === 1 ? "" : "s"} synced`
        : "Sync an account",
      to: "/cloud-accounts",
    },
    {
      step: 2,
      title: "Analyze",
      detail: data?.resources ? `${data.resources} resources` : "Run analysis",
      to: "/agents",
    },
    {
      step: 3,
      title: "Approve",
      detail: sim
        ? `${sim.pending} pending · ${sim.approved} approved`
        : "Review decisions",
      to: "/approvals",
    },
    {
      step: 4,
      title: "Execute",
      detail: sim
        ? `${sim.executed} verified · ${usd(sim.verified_usd)}/mo`
        : "Track history",
      to: "/executions",
    },
  ];
  return (
    <>
      <PageHeader
        title={billing ? "Billing" : org?.name || "Overview"}
        subtitle="Simulated AWS spend · USD · Complete UTC days"
        action={
          <div className="flex flex-wrap gap-2">
            <AccountPicker accounts={accounts} />
            <select
              aria-label="Period"
              value={days}
              onChange={(e) => setDays(Number(e.target.value))}
            >
              {[7, 30, 90].map((d) => (
                <option key={d} value={d}>
                  Last {d} days
                </option>
              ))}
            </select>
          </div>
        }
      />
      {!billing && (
        <div className="mb-5 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
          {workflowStages.map((stage) => {
            const isCurrent = stage.step === activeStep;
            const isDone = stage.step < activeStep;
            return (
              <Link
                key={stage.step}
                to={stage.to}
                className={`group rounded-2xl border p-4 transition-colors ${
                  isCurrent
                    ? "border-[#181818] bg-[#181818] text-white"
                    : "border-[#E5E5E2] bg-white text-[#181818] hover:border-[#181818]"
                }`}
              >
                <div className="flex items-center justify-between text-[11px] font-medium uppercase tracking-wider">
                  <span className={isCurrent ? "text-[#C4C4BF]" : "text-[#737373]"}>
                    Step {stage.step} {isDone ? "· Done" : isCurrent ? "· Next" : ""}
                  </span>
                  <ArrowRight
                    size={14}
                    className={isCurrent ? "text-white" : "text-[#737373] group-hover:text-[#181818]"}
                  />
                </div>
                <div className="mt-2 text-base font-semibold">{stage.title}</div>
                <div className={`mt-0.5 text-xs ${isCurrent ? "text-[#D4D4D0]" : "text-[#666660]"}`}>
                  {stage.detail}
                </div>
              </Link>
            );
          })}
        </div>
      )}
      {error ? (
        <p role="alert">{error}</p>
      ) : !data ? (
        <p className="text-sm text-[#666660]">Loading…</p>
      ) : (
        <>
          {simError && <p role="alert">{simError}</p>}
          {sim && (
            <Card className="p-5 mb-5 flex flex-wrap gap-4 items-center text-sm">
              <div className="mr-auto">
                <p className="text-[#666660] text-xs">
                  Verified simulated savings / month
                </p>
                <strong className="text-[#181818] text-2xl tracking-tight">
                  {usd(sim.verified_usd)}
                </strong>
              </div>
              <Link
                className="rounded-full border border-[#D4D4D0] bg-[#F6F6F4] px-3.5 py-1.5 text-xs font-medium text-[#181818] hover:bg-[#ECECE8]"
                to="/approvals"
              >
                {sim.pending} pending · {sim.approved} approved
              </Link>
              <Link
                className="rounded-full border border-[#D4D4D0] bg-white px-3.5 py-1.5 text-xs font-medium text-[#181818] hover:bg-[#F6F6F4]"
                to="/executions"
              >
                {sim.executed} verified · {sim.blocked} blocked · {sim.failed}{" "}
                failed
              </Link>
            </Card>
          )}
          {stale && (
            <p role="alert">
              Some accounts need a refresh. Sync them before comparing totals.
            </p>
          )}
          <div className="grid sm:grid-cols-2 xl:grid-cols-4 gap-4 mb-5">
            {[
              {
                label: days + "-day spend",
                value: last ? usd(data.total_usd) : "—",
                icon: Wallet,
              },
              {
                label: "Month to date",
                value: last ? usd(data.month_to_date_usd) : "—",
                icon: CalendarDays,
              },
              { label: "Resources", value: data.resources, icon: Server },
              admin && !billing
                ? {
                    label: "Active members",
                    value: members.filter((m) => m.is_active).length,
                    icon: Users,
                  }
                : {
                    label: "Synced accounts",
                    value: synced.length,
                    icon: Cloud,
                  },
            ].map(({ label, value, icon: Icon }) => (
              <Card key={label} className="p-5">
                <div className="flex gap-2 items-center text-xs font-medium text-[#666660]">
                  <Icon size={15} className="text-[#181818]" strokeWidth={1.75} />
                  {label}
                </div>
                <strong className="block mt-3 text-2xl font-semibold tracking-tight text-[#181818]">
                  {value}
                </strong>
              </Card>
            ))}
          </div>
          {!last ? (
            <Empty />
          ) : (
            <>
              <div className="grid lg:grid-cols-5 gap-4">
                <Card className="p-5 lg:col-span-3 min-w-0">
                  <h2 className="font-semibold text-[#181818]">Daily spend</h2>
                  <p className="mt-1 text-xs text-[#666660]">
                    {data.daily[0].date} — {last.date} · Latest{" "}
                    {usd(last.cost_usd)}
                  </p>
                  <Trend
                    label="USD"
                    rows={data.daily.map((d) => ({
                      day: d.date,
                      amount: Number(d.cost_usd),
                    }))}
                  />
                </Card>
                <Card className="p-5 lg:col-span-2">
                  <h2 className="font-semibold text-[#181818]">Spend by service</h2>
                  {data.services.map((s, i) => (
                    <div key={s.service} className="mt-5 text-sm">
                      <div className="flex justify-between mb-2">
                        <span className="text-[#3F3F3F]">{s.service}</span>
                        <strong className="text-[#181818]">{usd(s.cost_usd)}</strong>
                      </div>
                      <div className="h-2 rounded-full bg-[#F3F3F1]">
                        <div
                          className="h-full rounded-full"
                          style={{
                            background: [
                              "#181818",
                              "#404040",
                              "#6B6B68",
                              "#9A9A95",
                              "#C4C4BF",
                            ][i % 5],
                            width:
                              (100 * Number(s.cost_usd)) /
                                Number(data.total_usd) +
                              "%",
                          }}
                        />
                      </div>
                    </div>
                  ))}
                </Card>
              </div>
              <Link
                className="inline-flex items-center gap-2 mt-5 font-semibold text-sm text-[#181818] underline-offset-4 hover:underline"
                to={"/resources?" + search}
              >
                Explore resources <ArrowRight size={16} />
              </Link>
            </>
          )}
        </>
      )}
    </>
  );
}
function History({ resource: r }: { resource: Resource }) {
  const { data, error } = useData<{ items: Sample[] }>(
    "resources/" + r.id + "/metrics",
  );
  const available = (Object.keys(units) as Key[]).filter(
    (k) => r.latest[k] != null,
  );
  const [metric, set] = useState(available[0]);
  return (
    <Card className="p-5 mb-5">
      <div className="flex gap-2 items-center justify-between flex-wrap">
        <div>
          <h2 className="font-semibold">{r.tags.Name}</h2>
          <p className="text-xs text-slate-500">
            {r.external_id} · {r.model} · {r.tags.Team}
          </p>
        </div>
        <select
          aria-label="Metric"
          value={metric}
          onChange={(e) => set(e.target.value as Key)}
        >
          {available.map((k) => (
            <option key={k} value={k}>
              {units[k]}
            </option>
          ))}
        </select>
      </div>
      {error ? (
        <p role="alert">{error}</p>
      ) : (
        data && (
          <>
            <Trend
              rows={data.items.map((s) => ({
                day: s.observed_on,
                amount: s[metric] == null ? null : Number(s[metric]),
              }))}
              label={units[metric]}
            />
            <p className="text-xs text-slate-500">
              {data.items.length} daily samples through{" "}
              {data.items.at(-1)?.observed_on} · Latest {units[metric]}:{" "}
              {r.latest[metric]}
            </p>
          </>
        )
      )}
    </Card>
  );
}
export function Resources() {
  const [search] = useSearchParams(),
    account = search.get("account");
  const [service, setService] = useState(""),
    [offset, setOffset] = useState(0),
    [target, setTarget] = useState("");
  const { data: accounts = [] } = useData<CloudAccount[]>("cloud-accounts");
  const path =
    "resources?limit=12&offset=" +
    offset +
    (service ? "&service=" + service : "") +
    (account ? "&account_id=" + encodeURIComponent(account) : "");
  const { data, error } = useData<{ items: Resource[]; has_more: boolean }>(
    path,
  );
  useEffect(() => {
    setTarget("");
    setOffset(0);
  }, [account, service]);
  const selected = data?.items.find((r) => r.id === target) || data?.items[0];
  return (
    <>
      <PageHeader
        title="Resource Monitoring"
        subtitle="Simulated AWS inventory · Select a resource to inspect its last 30 daily samples."
        action={
          <div className="flex gap-2 flex-wrap">
            <AccountPicker accounts={accounts} />
            <select
              aria-label="Service"
              value={service}
              onChange={(e) => setService(e.target.value)}
            >
              <option value="">All services</option>
              {["EC2", "EBS", "RDS", "S3", "ALB"].map((s) => (
                <option key={s}>{s}</option>
              ))}
            </select>
          </div>
        }
      />
      {error ? (
        <p role="alert">{error}</p>
      ) : !data ? (
        <p>Loading…</p>
      ) : !selected ? (
        <Empty />
      ) : (
        <>
          <History resource={selected} key={selected.id} />
          <Card className="overflow-auto">
            <table className="w-full text-sm text-left whitespace-nowrap">
              <thead className="bg-slate-50 text-xs text-slate-500">
                <tr>
                  {[
                    "Resource",
                    "Account",
                    "Region",
                    "State",
                    "CPU",
                    "Memory",
                    "30-day cost",
                  ].map((k) => (
                    <th className="px-4 py-3" key={k}>
                      {k}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {data.items.map((r) => (
                  <tr
                    key={r.id}
                    className={
                      "border-t border-[#E5E5E2] " + (selected.id === r.id ? "bg-[#F3F3F1]" : "")
                    }
                  >
                    <td className="p-4">
                      <button
                        className="text-[#181818] font-semibold underline-offset-4 hover:underline"
                        onClick={() => setTarget(r.id)}
                      >
                        {r.tags.Name}
                      </button>
                    </td>
                    {[
                      accounts.find((a) => a.id === r.account_id)?.name ||
                        r.account_id,
                      r.region,
                      r.state,
                      ...[r.latest.cpu_pct, r.latest.memory_pct].map((v) =>
                        v == null ? "—" : v + "%",
                      ),
                      usd(r.cost_usd),
                    ].map((v, i) => (
                      <td className="px-4" key={i}>
                        {v}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </Card>
          <div className="mt-4 flex justify-between items-center text-xs gap-3 flex-wrap">
            <span>
              Rows {offset + 1}–{offset + data.items.length} · — means
              unavailable
            </span>
            <div className="flex gap-2">
              <Button
                variant="outline"
                disabled={!offset}
                onClick={() => setOffset(offset - 12)}
              >
                Previous
              </Button>
              <Button
                variant="outline"
                disabled={!data.has_more}
                onClick={() => setOffset(offset + 12)}
              >
                Next
              </Button>
            </div>
          </div>
        </>
      )}
    </>
  );
}
