import { useEffect, useState } from "react";
import { Check, Cloud, Copy, RefreshCw } from "lucide-react";
import { Link } from "react-router-dom";
import { api, request } from "../services/api";
import { useAuth } from "../context/AuthContext";
import type { CloudAccount } from "../types/api";
import {
  Badge,
  Button,
  Card,
  Input,
  PageHeader,
} from "../components/ui/primitives";

type LiveAwsSetup = {
  configured: boolean;
  nimbus_aws_account_id: string;
  external_id: string;
  region: string;
  cost_explorer_min_interval_hours: number;
  read_only_policy: Record<string, unknown>;
  trust_policy: Record<string, unknown>;
};

export function CloudAccountsPage() {
  const { hasRole } = useAuth();
  const allowed = hasRole("cloud_admin");
  const [accounts, setAccounts] = useState<CloudAccount[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState("");
  const [tab, setTab] = useState<"live" | "simulation">("live");
  const [liveSetup, setLiveSetup] = useState<LiveAwsSetup | null>(null);
  const [copied, setCopied] = useState<string | null>(null);

  async function load(action?: () => Promise<void>) {
    setBusy(true);
    setError("");
    setResult("");
    try {
      await action?.();
      setAccounts(await api.listCloudAccounts());
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  useEffect(() => {
    void load();
  }, []);

  const startLiveSetup = async () => {
    setBusy(true);
    setError("");
    try {
      setLiveSetup(await api.prepareLiveAws());
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const copyText = async (key: string, value: string) => {
    try {
      await navigator.clipboard.writeText(value);
      setCopied(key);
      window.setTimeout(() => setCopied(null), 1800);
    } catch {
      // ignore clipboard errors
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Cloud accounts"
        subtitle="Connect a live read-only AWS account via STS AssumeRole + External ID, or use an AWS simulation account."
      />

      {allowed && (
        <div className="flex gap-2">
          <button
            type="button"
            onClick={() => setTab("live")}
            className={`rounded-full px-4 py-2 text-sm font-medium transition-colors ${
              tab === "live"
                ? "bg-[#181818] text-white"
                : "border border-[#D4D4D0] bg-white text-[#181818] hover:bg-[#F6F6F4]"
            }`}
          >
            Connect live AWS
          </button>
          <button
            type="button"
            onClick={() => setTab("simulation")}
            className={`rounded-full px-4 py-2 text-sm font-medium transition-colors ${
              tab === "simulation"
                ? "bg-[#181818] text-white"
                : "border border-[#D4D4D0] bg-white text-[#181818] hover:bg-[#F6F6F4]"
            }`}
          >
            Add simulation
          </button>
        </div>
      )}

      {allowed && tab === "live" && (
        <Card className="p-6 space-y-5">
          {!liveSetup ? (
            <div className="flex flex-wrap items-center justify-between gap-4">
              <div className="max-w-xl">
                <h2 className="text-base font-semibold text-[#181818]">
                  Live read-only AWS connection
                </h2>
                <p className="mt-1 text-xs text-[#666660]">
                  Generates a unique External ID plus ready-to-copy IAM Trust &amp;
                  Permissions policies covering Cost Explorer, EC2, EBS, RDS, S3,
                  ALB, and CloudWatch. Zero write access or permanent keys.
                </p>
              </div>
              <Button disabled={busy} onClick={() => void startLiveSetup()}>
                Generate AWS setup
              </Button>
            </div>
          ) : (
            <>
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#E5E5E2] pb-4">
                <div>
                  <h2 className="text-base font-semibold text-[#181818]">
                    Step 1 — Create your read-only IAM Role in AWS
                  </h2>
                  <p className="mt-0.5 text-xs text-[#666660]">
                    Cost Explorer API syncs are rate-limited to once every{" "}
                    {liveSetup.cost_explorer_min_interval_hours} hours to protect
                    you from AWS API fees ($0.01/request).
                  </p>
                </div>
                <Badge tone="neutral">
                  {liveSetup.configured ? "Connector ready" : "Server keys pending"}
                </Badge>
              </div>

              {!liveSetup.configured && (
                <p role="alert">
                  The server has not configured{" "}
                  <code>NIMBUS_AWS_ACCOUNT_ID</code>,{" "}
                  <code>NIMBUS_AWS_ACCESS_KEY_ID</code>, and{" "}
                  <code>NIMBUS_AWS_SECRET_ACCESS_KEY</code> yet. You can prepare
                  the IAM Role now and finish connecting once those environment
                  variables are set.
                </p>
              )}

              <div className="grid gap-3 sm:grid-cols-2">
                <div className="rounded-xl border border-[#E5E5E2] bg-[#F6F6F4] p-3.5 text-xs">
                  <div className="text-[#666660]">Nimbus AWS Account ID</div>
                  <div className="mt-1 flex items-center justify-between gap-2 font-mono font-semibold text-[#181818]">
                    <span>
                      {liveSetup.nimbus_aws_account_id || "<Set NIMBUS_AWS_ACCOUNT_ID>"}
                    </span>
                    {liveSetup.nimbus_aws_account_id && (
                      <button
                        type="button"
                        onClick={() =>
                          void copyText("acc", liveSetup.nimbus_aws_account_id)
                        }
                        className="inline-flex items-center gap-1 font-sans text-[11px] font-medium hover:underline"
                      >
                        {copied === "acc" ? <Check size={13} /> : <Copy size={13} />}
                        {copied === "acc" ? "Copied" : "Copy"}
                      </button>
                    )}
                  </div>
                </div>
                <div className="rounded-xl border border-[#E5E5E2] bg-[#F6F6F4] p-3.5 text-xs">
                  <div className="text-[#666660]">
                    Unique External ID (required)
                  </div>
                  <div className="mt-1 flex items-center justify-between gap-2 font-mono font-semibold text-[#181818]">
                    <span className="truncate">{liveSetup.external_id}</span>
                    <button
                      type="button"
                      onClick={() => void copyText("ext", liveSetup.external_id)}
                      className="inline-flex shrink-0 items-center gap-1 font-sans text-[11px] font-medium hover:underline"
                    >
                      {copied === "ext" ? <Check size={13} /> : <Copy size={13} />}
                      {copied === "ext" ? "Copied" : "Copy"}
                    </button>
                  </div>
                </div>
              </div>

              <div className="grid gap-4 lg:grid-cols-2">
                {(
                  [
                    ["trust", "Trust policy JSON", liveSetup.trust_policy],
                    ["perm", "Permissions policy JSON", liveSetup.read_only_policy],
                  ] as const
                ).map(([key, label, jsonObj]) => {
                  const text = JSON.stringify(jsonObj, null, 2);
                  return (
                    <div
                      key={key}
                      className="overflow-hidden rounded-xl border border-[#E5E5E2] bg-[#F6F6F4]"
                    >
                      <div className="flex items-center justify-between border-b border-[#E5E5E2] px-3.5 py-2 text-[11px] font-medium text-[#666660]">
                        <span>{label}</span>
                        <button
                          type="button"
                          onClick={() => void copyText(key, text)}
                          className="inline-flex items-center gap-1 text-[#181818] hover:underline"
                        >
                          {copied === key ? <Check size={13} /> : <Copy size={13} />}
                          {copied === key ? "Copied" : "Copy"}
                        </button>
                      </div>
                      <pre className="max-h-56 overflow-auto p-3.5 font-mono text-[11px] text-[#181818]">
                        <code>{text}</code>
                      </pre>
                    </div>
                  );
                })}
              </div>

              <form
                className="space-y-4 border-t border-[#E5E5E2] pt-5"
                onSubmit={(e) => {
                  e.preventDefault();
                  const form = e.currentTarget;
                  void load(async () => {
                    const created = await api.connectLiveAws({
                      name: form.accountLabel.value,
                      account_id: form.awsAccountId.value,
                      read_role_arn: form.roleArn.value,
                      external_id: liveSetup.external_id,
                      region: form.awsRegion.value,
                    });
                    setResult(
                      `Verified and connected live AWS account ${created.account_ref}. Click Sync now to pull billing and metrics.`,
                    );
                    setLiveSetup(null);
                    form.reset();
                  });
                }}
              >
                <h3 className="text-sm font-semibold text-[#181818]">
                  Step 2 — Verify &amp; connect your Role ARN
                </h3>
                <div className="grid gap-4 sm:grid-cols-2">
                  <Input
                    label="Account label"
                    name="accountLabel"
                    placeholder="Production AWS"
                    required
                    minLength={2}
                    maxLength={160}
                  />
                  <Input
                    label="Your 12-digit AWS Account ID"
                    name="awsAccountId"
                    placeholder="123456789012"
                    pattern="[0-9]{12}"
                    required
                  />
                  <Input
                    label="Read-only Role ARN"
                    name="roleArn"
                    placeholder="arn:aws:iam::123456789012:role/NimbusInspectorRole"
                    required
                  />
                  <Input
                    label="Primary AWS region"
                    name="awsRegion"
                    defaultValue={liveSetup.region}
                    required
                  />
                </div>
                <Button disabled={busy || !liveSetup.configured}>
                  Verify &amp; connect AWS
                </Button>
              </form>
            </>
          )}
        </Card>
      )}

      {allowed && tab === "simulation" && (
        <Card className="p-6">
          <form
            className="flex flex-wrap items-end gap-4"
            onSubmit={(e) => {
              e.preventDefault();
              const form = e.currentTarget;
              void load(async () => {
                await api.createCloudAccount({
                  name: form.accountLabel.value,
                  account_ref: form.reference.value,
                });
                form.reset();
              });
            }}
          >
            <Input
              label="Account label"
              name="accountLabel"
              placeholder="AWS Demo Sandbox"
              required
              minLength={2}
              maxLength={160}
            />
            <Input
              label="Sample reference"
              name="reference"
              placeholder="123456789012"
              required
              minLength={3}
              maxLength={128}
            />
            <Button disabled={busy}>Add simulation</Button>
          </form>
          <p className="mt-4 text-xs text-[#666660]">
            Sync a simulation account to generate 90 days of billing and 30 days
            of resource metrics through yesterday (UTC).
          </p>
        </Card>
      )}

      {error && <p role="alert">{error}</p>}
      {result && <p role="status">{result}</p>}
      {!accounts.length && !busy && (
        <p className="text-sm text-[#666660]">No accounts connected yet.</p>
      )}

      <div className="space-y-3">
        {accounts.map((a) => (
          <Card key={a.id} className="flex flex-wrap items-center gap-4 p-5">
            <Cloud className="text-[#181818]" strokeWidth={1.75} />
            <div className="mr-auto">
              <div className="flex items-center gap-2">
                <h3 className="font-semibold text-[#181818]">{a.name}</h3>
                <Badge tone={a.mode === "live" ? "solid" : "neutral"}>
                  {a.mode === "live" ? "Live AWS" : "Simulation"}
                </Badge>
              </div>
              <p className="text-xs text-[#666660]">
                {a.account_ref} ·{" "}
                {a.last_synced_at
                  ? "Synced " + new Date(a.last_synced_at).toLocaleString()
                  : "Awaiting first sync"}
              </p>
            </div>
            {a.last_synced_at && (
              <Link
                className="text-sm font-medium text-[#181818] underline underline-offset-4"
                to={"/billing?account=" + a.id}
              >
                View billing
              </Link>
            )}
            {allowed && (
              <>
                <Button
                  disabled={busy}
                  onClick={() =>
                    load(async () => {
                      const r = await request<{
                        resources: number;
                        billing_records?: number;
                        through: string;
                      }>("/api/v1/cloud-accounts/" + a.id + "/sync", {
                        method: "POST",
                        body: "{}",
                      });
                      setResult(
                        `Synced ${r.resources} resources (${r.billing_records ?? 0} billing rows) through ${r.through}`,
                      );
                    })
                  }
                >
                  <RefreshCw size={15} />
                  {a.mode === "live" ? "Sync live AWS" : "Sync simulation"}
                </Button>
                <Button
                  disabled={busy}
                  variant="outline"
                  onClick={() => {
                    if (
                      confirm(
                        "Remove this account and its synced billing, resources, and metrics?",
                      )
                    )
                      void load(() => api.deleteCloudAccount(a.id));
                  }}
                >
                  Remove
                </Button>
              </>
            )}
          </Card>
        ))}
      </div>
    </div>
  );
}
