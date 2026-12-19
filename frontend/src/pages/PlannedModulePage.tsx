import { Badge, Card, PageHeader } from "../components/ui/primitives";

export function PlannedModulePage({
  title,
  phase,
  description,
}: {
  title: string;
  phase: string;
  description: string;
}) {
  return (
    <div>
      <PageHeader title={title} subtitle={description} />
      <Card className="p-8">
        <Badge tone="neutral">{phase}</Badge>
        <h2 className="mt-3 text-lg font-semibold text-[#111827]">
          Scheduled Module
        </h2>
        <p className="mt-2 max-w-2xl text-sm text-slate-600">
          This screen is wired into Nimbus&apos;s RBAC navigation and will
          connect to live tenant-isolated backend APIs in{" "}
          <strong>{phase}</strong>. No fabricated cloud metrics or mock
          execution states are displayed here.
        </p>
      </Card>
    </div>
  );
}
