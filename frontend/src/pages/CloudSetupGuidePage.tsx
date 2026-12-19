import { useEffect, useState, type FormEvent } from "react";
import { Check, Copy } from "lucide-react";
import { Link } from "react-router-dom";
import { CloudLogo } from "../components/CloudLogos";
import { Button, Card, Input, PageHeader } from "../components/ui/primitives";
import { api } from "../services/api";
import type { PortalRequestRecord } from "../types/api";

type ProviderId = "aws" | "azure" | "gcp" | "oci";

interface CloudStep {
  title: string;
  where: string;
  description: string;
  snippet?: string;
}

interface CloudGuide {
  id: ProviderId;
  name: string;
  shortName: string;
  availability: string;
  summary: string;
  requiredDetails: { label: string; example: string; purpose: string }[];
  visibilityNote: string;
  refLabel: string;
  refPlaceholder: string;
  steps: CloudStep[];
}

const CLOUD_GUIDES: CloudGuide[] = [
  {
    id: "aws",
    name: "Amazon Web Services",
    shortName: "AWS",
    availability: "Live read-only & simulation ready",
    summary:
      "Connect your real AWS account safely with zero passwords or permanent access keys. Create a read-only cross-account IAM Role trusting Nimbus AWS Account 401811812356 with a unique External ID generated in Cloud Accounts.",
    requiredDetails: [
      {
        label: "Your 12-digit AWS Account ID",
        example: "123456789012",
        purpose:
          "Identifies your AWS account and must match the account ID inside your Role ARN.",
      },
      {
        label: "Read-only IAM Role ARN + External ID",
        example: "arn:aws:iam::123456789012:role/NimbusInspectorRole",
        purpose:
          "Grants Nimbus short-lived (1 hour), read-only access via STS AssumeRole protected by your unique External ID.",
      },
    ],
    visibilityNote:
      "Open Billing and Cost Management → Cost Explorer and confirm it is enabled (console viewing is free). Cost Explorer API calls cost $0.01 per request, so Nimbus automatically limits live syncs to once every 24 hours.",
    refLabel: "AWS Account ID",
    refPlaceholder: "123456789012",
    steps: [
      {
        title: "Generate your unique External ID & policies in Nimbus",
        where: "Nimbus → Cloud accounts → Connect live AWS",
        description:
          "Open Cloud accounts, switch to the Connect live AWS tab, and click Generate AWS setup. Nimbus generates a unique External ID for your account along with ready-to-copy Trust Policy and Permissions Policy JSON (pre-filled with Nimbus AWS Account ID 401811812356).",
      },
      {
        title: "Copy your 12-digit AWS Account ID",
        where: "AWS Management Console → Top-right account menu",
        description:
          "Sign in to your AWS Console, click your account name in the top-right corner, and copy the 12-digit Account ID (no dashes).",
      },
      {
        title: "Create the read-only IAM policy (NimbusReadOnlyAccess)",
        where: "AWS Console → IAM → Policies → Create policy → JSON tab",
        description:
          "Switch to the JSON tab, paste the read-only policy below (covers Cost Explorer, EC2, EBS, RDS, S3, ALB, and CloudWatch with zero write or delete rights), click Next, name it NimbusReadOnlyAccess, and click Create policy.",
        snippet: `{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": [
        "ce:GetCostAndUsage",
        "ce:GetCostForecast",
        "ec2:DescribeInstances",
        "ec2:DescribeVolumes",
        "rds:DescribeDBInstances",
        "s3:ListAllMyBuckets",
        "elasticloadbalancing:DescribeLoadBalancers",
        "elasticloadbalancing:DescribeTargetGroups",
        "cloudwatch:GetMetricData",
        "cloudwatch:ListMetrics"
      ],
      "Resource": "*"
    }
  ]
}`,
      },
      {
        title: "Create the cross-account IAM Role (NimbusInspectorRole)",
        where: "AWS Console → IAM → Roles → Create role → Custom trust policy",
        description:
          "Select Custom trust policy and paste the exact Trust Policy JSON shown in Cloud accounts (or choose AWS account → Another AWS account, enter 401811812356, check Require external ID, and paste your unique External ID). Click Next, attach NimbusReadOnlyAccess, name the role NimbusInspectorRole, and click Create role.",
        snippet: `{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Principal": {
        "AWS": "arn:aws:iam::401811812356:root"
      },
      "Action": "sts:AssumeRole",
      "Condition": {
        "StringEquals": {
          "sts:ExternalId": "<YOUR_UNIQUE_EXTERNAL_ID_FROM_NIMBUS>"
        }
      }
    }
  ]
}`,
      },
      {
        title: "Enable Cost Explorer in your AWS Console",
        where: "AWS Console → Billing and Cost Management → Cost Explorer",
        description:
          "Open Cost Explorer once to activate daily cost reporting (AWS may take up to 24 hours to populate data on brand-new accounts). Viewing in the console is free; Nimbus rate-limits API syncs to once every 24 hours to minimize $0.01/request API fees.",
      },
      {
        title: "Verify, connect & sync inside Nimbus",
        where: "Nimbus → Cloud accounts → Connect live AWS → Step 2",
        description:
          "Copy the Role ARN from IAM → Roles → NimbusInspectorRole (e.g., arn:aws:iam::123456789012:role/NimbusInspectorRole). Enter your Account label, 12-digit AWS Account ID, Role ARN, and primary AWS region (e.g., ap-south-1 or us-east-1), then click Verify & connect AWS. Click Sync live AWS to pull billing, inventory, and metrics for all 6 agents.",
      },
    ],
  },
  {
    id: "azure",
    name: "Microsoft Azure",
    shortName: "Azure",
    availability: "Supported via request",
    summary:
      "You never need to share your Azure login password. Collect your Subscription ID and register a read-only Microsoft Entra ID app with Cost Management Reader and Monitoring Reader roles.",
    requiredDetails: [
      {
        label: "Subscription ID & Tenant ID",
        example: "xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx",
        purpose: "Identifies your Azure directory and billing subscription.",
      },
      {
        label: "App Registration (Client ID)",
        example: "nimbus-cost-reader client ID",
        purpose: "Read-only service identity assigned Cost & Monitoring Reader roles.",
      },
    ],
    visibilityNote:
      "Open Cost Management + Billing → Exports and enable a daily amortized cost export so Nimbus can read historical service spend and Azure Monitor metrics.",
    refLabel: "Azure Subscription ID",
    refPlaceholder: "xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx",
    steps: [
      {
        title: "Copy your Subscription ID and Tenant ID",
        where: "Azure Portal → Subscriptions → Overview",
        description:
          "Open Subscriptions, select the subscription running your workloads, and copy both the Subscription ID and Directory (Tenant) ID from the Overview page.",
      },
      {
        title: "Register a read-only application",
        where: "Azure Portal → Microsoft Entra ID → App registrations → New registration",
        description:
          "Name the registration nimbus-cost-reader, leave redirect URIs blank, click Register, and copy the Application (Client) ID.",
      },
      {
        title: "Assign read-only Cost & Monitoring roles",
        where: "Azure Portal → Subscription → Access control (IAM) — or Azure CLI",
        description:
          "Assign Cost Management Reader and Monitoring Reader to nimbus-cost-reader at the subscription scope:",
        snippet: `az role assignment create \\
  --assignee "<CLIENT_ID>" \\
  --role "Cost Management Reader" \\
  --scope "/subscriptions/<SUBSCRIPTION_ID>"

az role assignment create \\
  --assignee "<CLIENT_ID>" \\
  --role "Monitoring Reader" \\
  --scope "/subscriptions/<SUBSCRIPTION_ID>"`,
      },
      {
        title: "Enable Cost Export and submit below",
        where: "Azure Portal → Cost Management → Exports",
        description:
          "Create a daily export if you need long-term history. Paste your Subscription ID below and include your Tenant ID and Client ID in the details box. Once approved, your workspace is automatically provisioned and synced for all 6 agents.",
      },
    ],
  },
  {
    id: "gcp",
    name: "Google Cloud Platform",
    shortName: "GCP",
    availability: "Supported via request",
    summary:
      "Never share personal Google credentials or Owner keys. Enable Cloud Billing export to BigQuery and create a read-only Service Account with viewer permissions only.",
    requiredDetails: [
      {
        label: "GCP Project ID",
        example: "my-production-project",
        purpose: "Identifies the GCP project containing your compute and storage resources.",
      },
      {
        label: "BigQuery Dataset & Service Account Email",
        example: "nimbus-reader@my-project.iam.gserviceaccount.com",
        purpose: "Provides read-only access to billing export tables and monitoring metrics.",
      },
    ],
    visibilityNote:
      "Open Billing → Billing export and turn on both Standard usage cost and Detailed usage cost exports into a dedicated BigQuery dataset (e.g., nimbus_billing).",
    refLabel: "GCP Project ID",
    refPlaceholder: "my-production-project",
    steps: [
      {
        title: "Copy your GCP Project ID",
        where: "GCP Console → Top project selector",
        description:
          "Click the project dropdown in the top bar and copy the ID column (not the display name) for the project you want analyzed.",
      },
      {
        title: "Enable Cloud Billing export to BigQuery",
        where: "GCP Console → Billing → Billing export",
        description:
          "Create a BigQuery dataset named nimbus_billing and enable both Standard usage cost and Detailed usage cost exports.",
      },
      {
        title: "Create a read-only Service Account and bind roles",
        where: "GCP Console → IAM & Admin → Service Accounts / Cloud Shell",
        description:
          "Create a service account named nimbus-reader with no Editor/Owner roles, then grant read-only viewer permissions:",
        snippet: `gcloud projects add-iam-policy-binding <PROJECT_ID> \\
  --member="serviceAccount:nimbus-reader@<PROJECT_ID>.iam.gserviceaccount.com" \\
  --role="roles/monitoring.viewer"

gcloud projects add-iam-policy-binding <PROJECT_ID> \\
  --member="serviceAccount:nimbus-reader@<PROJECT_ID>.iam.gserviceaccount.com" \\
  --role="roles/compute.viewer"

gcloud projects add-iam-policy-binding <PROJECT_ID> \\
  --member="serviceAccount:nimbus-reader@<PROJECT_ID>.iam.gserviceaccount.com" \\
  --role="roles/bigquery.dataViewer"`,
      },
      {
        title: "Submit your Project ID and dataset name below",
        where: "Nimbus → Request form below",
        description:
          "Enter your GCP Project ID in the reference field and include the BigQuery dataset name and service account email in the details box. After Admin approval, your workspace is automatically provisioned and synced for all 6 agents.",
      },
    ],
  },
  {
    id: "oci",
    name: "Oracle Cloud Infrastructure",
    shortName: "OCI",
    availability: "Supported via request",
    summary:
      "Use a read-only IAM group and policy scoped to your tenancy so Nimbus can inspect usage reports, compute instances, block volumes, and metrics without modification rights.",
    requiredDetails: [
      {
        label: "Tenancy OCID",
        example: "ocid1.tenancy.oc1..aaaa...",
        purpose: "Identifies your OCI tenancy containing usage reports and compartments.",
      },
      {
        label: "Compartment OCID & Policy Name",
        example: "nimbus-readers-policy",
        purpose: "Defines read-only access to usage reports, instances, volumes, and metrics.",
      },
    ],
    visibilityNote:
      "Open Governance & Administration → Cost Analysis and verify usage reporting is active for the compartments you want analyzed.",
    refLabel: "OCI Tenancy OCID",
    refPlaceholder: "ocid1.tenancy.oc1..",
    steps: [
      {
        title: "Copy your Tenancy OCID",
        where: "OCI Console → Profile menu → Tenancy",
        description:
          "Open your Tenancy details page and click Copy next to the OCID field. Also note the OCIDs of the specific compartments running your workloads.",
      },
      {
        title: "Create a read-only IAM group",
        where: "OCI Console → Identity & Security → Groups → Create group",
        description:
          "Create a group named nimbus-readers. Do not attach Administrator or write-level policies to this group.",
      },
      {
        title: "Add a read-only policy",
        where: "OCI Console → Identity & Security → Policies → Create policy",
        description:
          "Name the policy nimbus-readers-policy and add the four read/inspect statements below:",
        snippet: `Allow group nimbus-readers to read usage-reports in tenancy
Allow group nimbus-readers to inspect instances in tenancy
Allow group nimbus-readers to read metrics in tenancy
Allow group nimbus-readers to inspect volumes in tenancy`,
      },
      {
        title: "Submit your Tenancy OCID below",
        where: "Nimbus → Request form below",
        description:
          "Paste your Tenancy OCID in the reference field and list the target compartment names in the details box. Once the Admin approves, your account is automatically provisioned and synced for all 6 agents.",
      },
    ],
  },
];

export function CloudSetupGuidePage() {
  const [selectedId, setSelectedId] = useState<ProviderId>("aws");
  const [copiedKey, setCopiedKey] = useState<string | null>(null);
  const [accountRef, setAccountRef] = useState("");
  const [details, setDetails] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [requests, setRequests] = useState<PortalRequestRecord[]>([]);

  const selected =
    CLOUD_GUIDES.find((g) => g.id === selectedId) ?? CLOUD_GUIDES[0];

  useEffect(() => {
    api
      .listMyRequests()
      .then((res) => setRequests(res.items))
      .catch(() => {
        // non-blocking
      });
  }, []);

  const handleCopy = async (key: string, text: string) => {
    try {
      await navigator.clipboard.writeText(text);
      setCopiedKey(key);
      window.setTimeout(() => setCopiedKey(null), 1800);
    } catch {
      // ignore clipboard errors
    }
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    setError("");
    setMessage("");
    try {
      const created = await api.createRequest({
        provider: selected.id,
        request_type: "cloud_integration",
        account_ref: accountRef,
        details,
      });
      setRequests((prev) => [created, ...prev]);
      setAccountRef("");
      setDetails("");
      setMessage(
        `Request submitted for ${selected.shortName}. Once approved by the admin, your account will be automatically added and synced.`,
      );
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Connect a cloud"
        subtitle="Select your cloud provider to follow the exact steps inside your cloud console to prepare read-only inputs for all 6 agents."
      />

      {/* Eligible Clouds Grid */}
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {CLOUD_GUIDES.map((cloud) => {
          const isSelected = cloud.id === selected.id;
          return (
            <button
              key={cloud.id}
              type="button"
              onClick={() => {
                setSelectedId(cloud.id);
                setMessage("");
                setError("");
              }}
              className={`rounded-2xl border p-4 text-left transition-colors ${
                isSelected
                  ? "border-[#181818] bg-white ring-1 ring-[#181818]"
                  : "border-[#E5E5E2] bg-white hover:border-[#181818]/50"
              }`}
            >
              <div className="flex items-center justify-between gap-3">
                <CloudLogo provider={cloud.id} size={42} />
                {isSelected && (
                  <span className="text-[11px] font-medium text-[#181818]">
                    Selected
                  </span>
                )}
              </div>
              <div className="mt-3 text-sm font-semibold text-[#181818]">
                {cloud.name}
              </div>
              <div className="mt-1 text-xs text-[#666660]">
                {cloud.availability}
              </div>
            </button>
          );
        })}
      </div>

      {/* Selected Cloud Detailed Guide */}
      <Card className="p-6 space-y-6">
        <div className="flex flex-wrap items-start gap-4 border-b border-[#E5E5E2] pb-5">
          <CloudLogo provider={selected.id} size={48} />
          <div className="min-w-0 flex-1">
            <h2 className="text-xl font-semibold tracking-tight text-[#181818]">
              {selected.name} setup guide
            </h2>
            <p className="mt-1 text-sm text-[#666660]">{selected.summary}</p>
          </div>
        </div>

        {/* Exact Required Details */}
        <div>
          <h3 className="text-sm font-semibold text-[#181818]">
            Two required details for the 6 agents
          </h3>
          <div className="mt-3 grid gap-3 sm:grid-cols-2">
            {selected.requiredDetails.map((item, idx) => (
              <div
                key={item.label}
                className="rounded-xl border border-[#E5E5E2] bg-[#F6F6F4] p-4"
              >
                <div className="text-xs font-semibold text-[#181818]">
                  Detail {idx + 1}: {item.label}
                </div>
                <div className="mt-1 font-mono text-[11px] text-[#3F3F3F]">
                  {item.example}
                </div>
                <p className="mt-1.5 text-xs text-[#666660]">{item.purpose}</p>
              </div>
            ))}
          </div>
        </div>

        {/* Step-by-step Instructions */}
        <div className="space-y-4">
          <h3 className="text-sm font-semibold text-[#181818]">
            Step-by-step instructions inside {selected.shortName}
          </h3>
          <ol className="space-y-4">
            {selected.steps.map((step, index) => {
              const snippetKey = `${selected.id}-${index}`;
              return (
                <li
                  key={step.title}
                  className="rounded-2xl border border-[#E5E5E2] bg-white p-5"
                >
                  <div className="flex items-start gap-3">
                    <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-[#181818] text-xs font-semibold text-white">
                      {index + 1}
                    </span>
                    <div className="min-w-0 flex-1">
                      <div className="text-sm font-semibold text-[#181818]">
                        {step.title}
                      </div>
                      <div className="mt-0.5 text-xs text-[#737373]">
                        Location: {step.where}
                      </div>
                      <p className="mt-2 text-sm leading-relaxed text-[#3F3F3F]">
                        {step.description}
                      </p>

                      {step.snippet && (
                        <div className="mt-3 overflow-hidden rounded-xl border border-[#E5E5E2] bg-[#F6F6F4]">
                          <div className="flex items-center justify-between border-b border-[#E5E5E2] px-3.5 py-1.5 text-[11px] font-medium text-[#666660]">
                            <span>Configuration snippet</span>
                            <button
                              type="button"
                              onClick={() =>
                                void handleCopy(snippetKey, step.snippet!)
                              }
                              className="inline-flex items-center gap-1 text-[#181818] hover:underline"
                            >
                              {copiedKey === snippetKey ? (
                                <>
                                  <Check className="h-3.5 w-3.5" />
                                  Copied
                                </>
                              ) : (
                                <>
                                  <Copy className="h-3.5 w-3.5" />
                                  Copy
                                </>
                              )}
                            </button>
                          </div>
                          <pre className="overflow-x-auto p-3.5 font-mono text-xs text-[#181818]">
                            <code>{step.snippet}</code>
                          </pre>
                        </div>
                      )}
                    </div>
                  </div>
                </li>
              );
            })}
          </ol>
        </div>

        {/* Billing & Metrics visibility check */}
        <div className="rounded-xl border border-[#E5E5E2] bg-[#F6F6F4] px-4 py-3 text-xs text-[#3F3F3F]">
          <strong className="text-[#181818]">
            Billing &amp; metrics check:
          </strong>{" "}
          {selected.visibilityNote}
        </div>
      </Card>

      {/* Request Integration Form */}
      <Card className="p-6 space-y-4">
        <div>
          <h3 className="text-base font-semibold text-[#181818]">
            Submit {selected.shortName} details for approval
          </h3>
          <p className="mt-1 text-xs text-[#666660]">
            Do not paste passwords or secret keys. Once the admin approves your
            request, your account is automatically added and synced so you can
            run all 6 agents immediately.
          </p>
        </div>

        {error && <p role="alert">{error}</p>}
        {message && <p role="status">{message}</p>}

        <form onSubmit={(e) => void handleSubmit(e)} className="space-y-4">
          <Input
            label={selected.refLabel}
            placeholder={selected.refPlaceholder}
            value={accountRef}
            onChange={(e) => setAccountRef(e.target.value)}
            required
            minLength={3}
            maxLength={160}
          />
          <label className="block space-y-1.5">
            <span className="text-xs font-medium text-[#3F3F3F]">
              Role ARN / Client ID / Dataset &amp; notes
            </span>
            <textarea
              required
              minLength={5}
              maxLength={2000}
              rows={3}
              placeholder={`Paste your second required ${selected.shortName} detail (e.g., read-only Role ARN, Client ID, or Service Account email) and any notes.`}
              value={details}
              onChange={(e) => setDetails(e.target.value)}
              className="w-full rounded-xl border border-[#D4D4D0] bg-white px-3.5 py-2 text-sm text-[#181818] placeholder:text-[#9A9A95] focus:border-[#181818] focus:outline-none focus:ring-2 focus:ring-[#181818]/10"
            />
          </label>
          <Button type="submit" disabled={submitting}>
            {submitting ? "Submitting…" : "Submit for approval"}
          </Button>
        </form>
      </Card>

      {/* User's Submitted Requests */}
      {requests.length > 0 && (
        <Card className="p-5 space-y-3">
          <h3 className="text-sm font-semibold text-[#181818]">
            Your submitted requests
          </h3>
          <div className="divide-y divide-[#E5E5E2]">
            {requests.map((r) => (
              <div
                key={r.id}
                className="flex flex-wrap items-center justify-between gap-2 py-3 text-sm"
              >
                <div>
                  <div className="font-medium text-[#181818]">
                    {r.provider.toUpperCase()} ·{" "}
                    {r.account_ref || "Integration request"}
                  </div>
                  <div className="text-xs text-[#666660]">{r.details}</div>
                  {r.admin_note && (
                    <div className="mt-1 text-xs text-[#3F3F3F]">
                      {r.admin_note}
                    </div>
                  )}
                </div>
                <div className="flex items-center gap-3">
                  <span className="rounded-full border border-[#D4D4D0] bg-[#F6F6F4] px-2.5 py-0.5 text-[11px] font-medium capitalize text-[#181818]">
                    {r.status}
                  </span>
                  {r.status === "approved" && (
                    <Link
                      to="/agents"
                      className="text-xs font-medium text-[#181818] underline underline-offset-4"
                    >
                      Open agents
                    </Link>
                  )}
                </div>
              </div>
            ))}
          </div>
        </Card>
      )}
    </div>
  );
}
