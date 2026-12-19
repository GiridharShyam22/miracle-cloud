import { useEffect, useState } from "react";
import { History } from "lucide-react";
import { Badge, Button, Card, PageHeader } from "../components/ui/primitives";
import { api, type ExecutionItem } from "../services/api";

export function ExecutionHistoryPage() {
  const [offset, setOffset] = useState(0);
  const [items, setItems] = useState<ExecutionItem[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    const load = async () => {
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
      }
    };
    setItems([]);
    setError(null);
    void load();
    return () => {
      active = false;
    };
  }, [offset]);

  return (
    <div>
      <PageHeader
        title="Execution History"
        subtitle="Simulated AWS only · Savings reflect verified changes to simulated monthly costs."
      />

      {error && (
        <div className="mb-4 rounded-md border border-red-200 bg-red-50 px-4 py-2 text-sm text-red-700">
          {error}
        </div>
      )}

      <Card className="overflow-hidden">
        <div className="flex items-center gap-2 border-b border-slate-200 px-6 py-4">
          <History className="h-4 w-4 text-[#1D4ED8]" />
          <h2 className="text-sm font-semibold text-[#111827]">
            Recorded simulations
          </h2>
        </div>
        {items.length === 0 ? (
          <div className="p-8 text-center text-sm text-slate-500">
            No executions recorded yet. Use the Approval Center to simulate an
            approved operation.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-50 text-xs font-medium uppercase text-slate-500">
                <tr>
                  <th className="px-6 py-3">Executed</th>
                  <th className="px-6 py-3">Action</th>
                  <th className="px-6 py-3">Mode</th>
                  <th className="px-6 py-3">Status</th>
                  <th className="px-6 py-3">State Change</th>
                  <th className="px-6 py-3">Verified Savings</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200">
                {items.map((ex) => (
                  <tr key={ex.id}>
                    <td className="px-6 py-3 text-xs text-slate-500">
                      {new Date(ex.executed_at).toLocaleString()}
                    </td>
                    <td className="px-6 py-3 font-mono text-xs text-[#111827]">
                      {ex.pre_check_result?.action_type || "—"}
                      <br />
                      {ex.pre_check_result?.resource_external_id}
                    </td>
                    <td className="px-6 py-3">
                      <Badge tone="amber">{ex.mode}</Badge>
                    </td>
                    <td className="px-6 py-3">
                      <Badge tone={ex.status === "verified" ? "green" : "red"}>
                        {ex.status}
                      </Badge>
                    </td>
                    <td className="px-6 py-3 text-xs text-slate-600">
                      {ex.status !== "verified"
                        ? (ex.pre_check_result?.reasons || ["Blocked"]).join(
                            " · ",
                          )
                        : `${ex.verification_result?.previous_state || "—"} → ${ex.verification_result?.new_state || "—"}`}
                      {ex.status === "verified" && (
                        <div>
                          ${ex.verification_result.previous_cost?.toFixed(2)} →
                          ${ex.verification_result.new_cost?.toFixed(2)}
                        </div>
                      )}
                    </td>
                    <td className="px-6 py-3 text-xs font-semibold text-emerald-700">
                      {ex.verification_result?.verified_monthly_savings_usd !==
                      undefined
                        ? `$${ex.verification_result.verified_monthly_savings_usd.toFixed(2)}/mo`
                        : "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
      <div className="flex gap-2 mt-4">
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
