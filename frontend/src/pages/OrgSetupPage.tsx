import React, { useState } from "react";
import { CheckCircle2, Cloud } from "lucide-react";
import { useNavigate } from "react-router-dom";
import { Button, Card, Input, PageHeader } from "../components/ui/primitives";
import { useAuth } from "../context/AuthContext";
import { api } from "../services/api";

export function OrgSetupPage() {
  const { org, refresh, hasRole } = useAuth();
  const navigate = useNavigate();
  const [name, setName] = useState(org?.name || "");
  const [budget, setBudget] = useState(
    String(org?.monthly_budget_usd || "10000"),
  );
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSaved(false);
    setSaving(true);
    try {
      await api.updateOrg({
        name: name.trim(),
        monthly_budget_usd: Number(budget),
      });
      await refresh();
      setSaved(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to save settings");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div>
      <PageHeader
        title="Organization Setup"
        subtitle="Configure your tenant profile and monthly cloud budget threshold."
      />
      <div className="grid gap-6 lg:grid-cols-2">
        <Card className="p-6">
          <h2 className="text-base font-semibold text-[#111827]">
            Workspace Profile
          </h2>
          <form onSubmit={(e) => void handleSave(e)} className="mt-4 space-y-4">
            <Input
              label="Organization Name"
              value={name}
              onChange={(e) => setName(e.target.value)}
              required
              disabled={!hasRole("org_admin")}
            />
            <Input
              label="Monthly Cloud Budget (USD)"
              type="number"
              min="1"
              step="0.01"
              value={budget}
              onChange={(e) => setBudget(e.target.value)}
              required
              disabled={!hasRole("org_admin")}
            />
            {error && (
              <div role="alert">
                {error}
              </div>
            )}
            {saved && (
              <div role="status" className="flex items-center gap-2">
                <CheckCircle2 className="h-4 w-4 text-[#181818]" />
                Organization settings saved to PostgreSQL.
              </div>
            )}
            {hasRole("org_admin") && (
              <Button type="submit" disabled={saving}>
                {saving ? "Saving..." : "Save Configuration"}
              </Button>
            )}
          </form>
        </Card>

        <Card className="flex flex-col justify-between p-6">
          <div>
            <div className="mb-3 flex h-10 w-10 items-center justify-center rounded-full border border-[#E5E5E2] bg-[#F6F6F4] text-[#181818]">
              <Cloud className="h-5 w-5" strokeWidth={1.75} />
            </div>
            <h2 className="text-base font-semibold text-[#111827]">
              Simulated AWS accounts
            </h2>
            <p className="mt-2 text-sm text-slate-600">
              Create fictional accounts and sync local datasets. Live AWS access
              is disabled.
            </p>
          </div>
          <div className="mt-6 flex gap-3">
            <Button onClick={() => navigate("/cloud-accounts")}>
              Manage Cloud Accounts
            </Button>
            <Button variant="outline" onClick={() => navigate("/dashboard")}>
              Go to Dashboard
            </Button>
          </div>
        </Card>
      </div>
    </div>
  );
}
