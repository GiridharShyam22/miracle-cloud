import { useEffect, useState } from "react";
import { Cloud, RefreshCw } from "lucide-react";
import { Link } from "react-router-dom";
import { api, request } from "../services/api";
import { useAuth } from "../context/AuthContext";
import type { CloudAccount } from "../types/api";
import { Button, Card, Input, PageHeader } from "../components/ui/primitives";
export function CloudAccountsPage() {
  const { hasRole } = useAuth();
  const allowed = hasRole("cloud_admin");
  const [accounts, setAccounts] = useState<CloudAccount[]>([]),
    [busy, setBusy] = useState(false),
    [error, setError] = useState(""),
    [result, setResult] = useState("");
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
  return (
    <>
      <PageHeader
        title="Cloud accounts"
        subtitle="AWS simulation only. Use fictional references. No credentials or external connections."
      />
      {allowed && (
        <Card className="p-6 mb-6">
          <form
            className="flex gap-4 flex-wrap items-end"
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
              required
              minLength={2}
              maxLength={160}
            />
            <Input
              label="Sample reference"
              name="reference"
              required
              minLength={3}
              maxLength={128}
            />
            <Button disabled={busy}>Add simulation</Button>
          </form>
          <p className="text-sm text-slate-500 mt-4">
            Sync an account to generate 90 days of billing and 30 days of
            resource metrics through yesterday (UTC).
          </p>
        </Card>
      )}
      {error && <p role="alert">{error}</p>}
      {result && <p role="status">{result}</p>}
      {!accounts.length && !busy && <p>No accounts yet.</p>}
      {accounts.map((a) => (
        <Card key={a.id} className="my-3 p-5 flex flex-wrap gap-4 items-center">
          <Cloud className="text-[#181818]" strokeWidth={1.75} />
          <div className="mr-auto">
            <h3 className="font-semibold">{a.name}</h3>
            <p className="text-sm text-slate-500">
              {a.account_ref} ·{" "}
              {a.last_synced_at
                ? "Synced " + new Date(a.last_synced_at).toLocaleString()
                : "Awaiting first sync"}
            </p>
          </div>
          {a.last_synced_at && (
            <Link
              className="text-[#181818] text-sm font-medium underline underline-offset-4"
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
                      through: string;
                    }>("/api/v1/cloud-accounts/" + a.id + "/sync", {
                      method: "POST",
                      body: "{}",
                    });
                    setResult(
                      "Synced " +
                        r.resources +
                        " simulated resources through " +
                        r.through,
                    );
                  })
                }
              >
                <RefreshCw size={15} />
                Sync simulation
              </Button>
              <Button
                disabled={busy}
                variant="outline"
                onClick={() => {
                  if (
                    confirm(
                      "Remove this simulation and its billing, resources and metrics?",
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
    </>
  );
}
