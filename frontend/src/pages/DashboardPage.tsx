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
function Glossary() {
  const [text, set] = useState(""),
    [busy, setBusy] = useState(false);
  async function explain(topic: string) {
    setBusy(true);
    try {
      const r = await request<{ explanation: string; source: string }>(
        "/api/v1/assistant/explain",
        { method: "POST", body: JSON.stringify({ topic }) },
      );
      set(
        r.explanation + " · " + (r.source === "local" ? "Local guide" : "Groq"),
      );
    } catch (e) {
      set((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <Card className="mt-5 p-5">
      <h3 className="font-semibold">Cost glossary</h3>
      <p className="text-sm my-3 text-slate-500">
        If enabled, Groq receives only the selected definition.
      </p>
      <div className="flex gap-2 flex-wrap">
        {["Budget", "Savings", "Forecast"].map((name) => (
          <Button
            disabled={busy}
            variant="outline"
            key={name}
            onClick={() => explain(name.toLowerCase())}
          >
            {name}
          </Button>
        ))}
      </div>
      {text && <p role="status">{text}</p>}
    </Card>
  );
}
function Empty() {
  return (
    <Card className="p-9 text-center">
      <Cloud className="mx-auto text-blue-600 mb-4" />
      <h2 className="font-semibold">Waiting for billing data</h2>
      <p className="text-sm my-3 text-slate-500">
        An administrator can sync a simulated AWS account to populate this
        workspace.
      </p>
      <Link className="text-sm font-semibold text-blue-700" to="/connections">
        View cloud accounts →
      </Link>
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
  return (
    <>
      <PageHeader
        title={billing ? "Billing Intelligence" : org?.name || "Overview"}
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
      {error ? (
        <p role="alert">{error}</p>
      ) : !data ? (
        <p>Loading…</p>
      ) : (
        <>
          {simError && <p role="alert">{simError}</p>}
          {sim && (
            <Card className="p-4 mb-4 flex flex-wrap gap-4 items-center text-sm">
              <div className="mr-auto">
                <p className="text-slate-600 text-xs">
                  Verified simulated savings / month
                </p>
                <strong className="text-emerald-700 text-xl">
                  {usd(sim.verified_usd)}
                </strong>
              </div>
              <Link className="text-blue-700 hover:underline" to="/approvals">
                {sim.pending} pending · {sim.approved} approved
              </Link>
              <Link className="text-blue-700 hover:underline" to="/executions">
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
                <div className="flex gap-2 items-center text-sm font-medium text-slate-500">
                  <Icon size={17} className="text-blue-600" />
                  {label}
                </div>
                <strong className="block mt-3 text-2xl tracking-tight">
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
                  <h2 className="font-semibold">Daily spend</h2>
                  <p className="mt-1 text-xs text-slate-500">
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
                  <h2 className="font-semibold">Spend by service</h2>
                  {data.services.map((s, i) => (
                    <div key={s.service} className="mt-5 text-sm">
                      <div className="flex justify-between mb-2">
                        <span>{s.service}</span>
                        <strong>{usd(s.cost_usd)}</strong>
                      </div>
                      <div className="h-2 rounded bg-slate-100">
                        <div
                          className="h-full rounded"
                          style={{
                            background: [
                              "#2563eb",
                              "#0891b2",
                              "#7c3aed",
                              "#0d9488",
                              "#d97706",
                            ][i],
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
                className="flex items-center gap-2 mt-5 font-semibold text-sm text-blue-700"
                to={"/resources?" + search}
              >
                Explore resources <ArrowRight size={16} />
              </Link>
            </>
          )}
        </>
      )}
      {admin && !billing && <Glossary />}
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
                      "border-t " + (selected.id === r.id ? "bg-blue-50" : "")
                    }
                  >
                    <td className="p-4">
                      <button
                        className="text-blue-700 font-semibold"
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
