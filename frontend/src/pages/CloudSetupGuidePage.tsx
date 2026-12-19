import { useEffect, useState, type FormEvent } from "react";
import { ArrowRight, Check, Copy } from "lucide-react";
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
  requiredInputs: string[];
  steps: CloudStep[];
}

const CLOUD_GUIDES: CloudGuide[] = [
  {
    id: "aws",
    name: "Amazon Web Services",
    shortName: "AWS",
    availability: "Simulation ready · Live onboarding supported",
    summary:
      "Grant read-only Cost Explorer, EC2/EBS inventory, and CloudWatch metrics access so all six Nimbus agents can analyze spend and forecast costs.",
    requiredInputs: [
      "12-digit AWS Account ID",
      "Read-only IAM Role ARN (no write or delete permissions)",
      "Cost and Usage Report (CUR) or Cost Explorer enabled",
      "CloudWatch metrics history (minimum 30 days recommended)",
    ],
    steps: [
      {
        title: "Enable Cost Explorer & Cost and Usage Reports",
        where: "AWS Console → Billing and Cost Management",
        description:
          "Open Billing preferences and activate Cost Explorer. Create a daily Cost and Usage Report (CUR) export in Parquet or CSV format stored in a dedicated S3 bucket so Nimbus can inspect 90 days of daily service spend.",
      },
      {
        title: "Create a read-only IAM policy",
        where: "AWS Console → IAM → Policies → Create policy",
        description:
          "Switch to the JSON tab and paste the least-privilege read-only policy below. Name it NimbusReadOnlyAccess.",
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
        "cloudwatch:GetMetricData",
        "cloudwatch:ListMetrics"
      ],
      "Resource": "*"
    }
  ]
}`,
      },
      {
        title: "Create an IAM Role for Nimbus",
        where: "AWS Console → IAM → Roles → Create role",
        description:
          "Choose Trusted entity type: AWS account, attach the NimbusReadOnlyAccess policy, and name the role NimbusInspectorRole. Copy the Role ARN shown after creation.",
      },
      {
        title: "Collect your Account ID & submit or sync",
        where: "AWS Console → Top-right account menu",
        description:
          "Copy your 12-digit AWS Account ID. You can test immediately using Simulation mode in Cloud Accounts, or send the Account ID and Role ARN in the request form below for live onboarding.",
      },
    ],
  },
  {
    id: "azure",
    name: "Microsoft Azure",
    shortName: "Azure",
    availability: "Onboarding via request",
    summary:
      "Provide read-only Cost Management and Monitor metrics access using a dedicated Microsoft Entra ID Service Principal.",
    requiredInputs: [
      "Azure Tenant ID and Subscription ID",
      "App Registration (Client ID)",
      "Cost Management Reader role assignment",
      "Monitoring Reader role assignment",
    ],
    steps: [
      {
        title: "Locate your Tenant ID and Subscription ID",
        where: "Azure Portal → Subscriptions",
        description:
          "Select the subscription running your workloads and copy both the Subscription ID and Directory (Tenant) ID from the Overview page.",
      },
      {
        title: "Register a read-only application",
        where: "Azure Portal → Microsoft Entra ID → App registrations",
        description:
          "Click New registration, name it nimbus-cost-reader, and copy the Application (Client) ID once created.",
      },
      {
        title: "Assign read-only Cost & Monitoring roles",
        where: "Azure Portal → Subscription → Access control (IAM)",
        description:
          "Assign the built-in Reader, Cost Management Reader, and Monitoring Reader roles to nimbus-cost-reader using the portal or Azure CLI:",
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
        title: "Enable Cost Export and submit your reference",
        where: "Azure Portal → Cost Management → Exports",
        description:
          "Create a daily amortized cost export if you want historical cost data beyond 90 days. Then submit your Subscription ID and Tenant ID using the request form below.",
      },
    ],
  },
  {
    id: "gcp",
    name: "Google Cloud Platform",
    shortName: "GCP",
    availability: "Onboarding via request",
    summary:
      "Connect your GCP billing account and project metrics using a read-only Service Account and BigQuery billing export.",
    requiredInputs: [
      "GCP Project ID",
      "Cloud Billing Export BigQuery dataset ID",
      "Read-only Service Account email",
      "Monitoring Viewer & Billing Viewer IAM roles",
    ],
    steps: [
      {
        title: "Enable Cloud Billing export to BigQuery",
        where: "GCP Console → Billing → Billing export",
        description:
          "Create a dedicated BigQuery dataset (for example nimbus_billing) and enable both Standard usage cost and Detailed usage cost exports.",
      },
      {
        title: "Create a read-only Service Account",
        where: "GCP Console → IAM & Admin → Service Accounts",
        description:
          "Create a service account named nimbus-reader with no owner or editor permissions.",
      },
      {
        title: "Grant least-privilege IAM roles",
        where: "GCP Console → Cloud Shell or IAM",
        description:
          "Grant Billing Viewer, BigQuery Data Viewer (on the export dataset), and Monitoring Viewer:",
        snippet: `gcloud projects add-iam-policy-binding <PROJECT_ID> \\
  --member="serviceAccount:nimbus-reader@<PROJECT_ID>.iam.gserviceaccount.com" \\
  --role="roles/monitoring.viewer"

gcloud projects add-iam-policy-binding <PROJECT_ID> \\
  --member="serviceAccount:nimbus-reader@<PROJECT_ID>.iam.gserviceaccount.com" \\
  --role="roles/compute.viewer"`,
      },
      {
        title: "Submit your Project ID and dataset name",
        where: "Nimbus → Request form below",
        description:
          "Paste your GCP Project ID and BigQuery dataset name into the integration request form so the Admin can enable ingestion for your workspace.",
      },
    ],
  },
  {
    id: "oci",
    name: "Oracle Cloud Infrastructure",
    shortName: "OCI",
    availability: "Onboarding via request",
    summary:
      "Allow read-only inspection of compartments, compute instances, block volumes, and usage reports in OCI.",
    requiredInputs: [
      "Tenancy OCID",
      "Compartment OCID",
      "Read-only IAM group and policy",
      "Usage report bucket name",
    ],
    steps: [
      {
        title: "Locate your Tenancy and Compartment OCIDs",
        where: "OCI Console → Profile → Tenancy",
        description:
          "Copy the Tenancy OCID and the OCID of each compartment containing compute, database, or storage resources you want Nimbus to analyze.",
      },
      {
        title: "Create a read-only policy",
        where: "OCI Console → Identity & Security → Policies",
        description:
          "Create a group named nimbus-readers and add a policy granting read-only access to usage reports, compute, and monitoring metrics:",
        snippet: `Allow group nimbus-readers to read usage-reports in tenancy
Allow group nimbus-readers to inspect instances in tenancy
Allow group nimbus-readers to read metrics in tenancy
Allow group nimbus-readers to inspect volumes in tenancy`,
      },
      {
        title: "Submit your Tenancy OCID",
        where: "Nimbus → Request form below",
        description:
          "Share your Tenancy OCID and target compartment names via the integration request form below.",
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
    const trimmedRef = accountRef.trim();
    if (!trimmedRef) {
      setError(`${selected.shortName} account / project / subscription reference is required.`);
      return;
    }
    setSubmitting(true);
    setError("");
    setMessage("");
    try {
      const created = await api.createRequest({
        provider: selected.id,
        request_type: "cloud_integration",
        account_ref: trimmedRef,
        details,
      });
      setRequests((prev) => [created, ...prev]);
      setAccountRef("");
      setDetails("");
      setMessage(
        `Request submitted for ${selected.shortName}. You can track its status below.`,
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
        subtitle="Select your cloud provider to see the exact inputs our agents need and step-by-step instructions to collect them safely."
        action={
          <Link
            to="/cloud-accounts"
            className="inline-flex items-center gap-2 rounded-full border border-[#D4D4D0] bg-white px-4 py-2 text-sm font-medium text-[#181818] hover:bg-[#F6F6F4]"
          >
            Open Cloud Accounts
            <ArrowRight className="h-4 w-4" />
          </Link>
        }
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
          {selected.id === "aws" && (
            <Link
              to="/cloud-accounts"
              className="inline-flex items-center gap-2 rounded-full bg-[#181818] px-4 py-2 text-xs font-medium text-white hover:bg-[#2E2E2E]"
            >
              Use AWS Simulation now
              <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          )}
        </div>

        {/* Inputs Required */}
        <div>
          <h3 className="text-sm font-semibold text-[#181818]">
            Inputs needed by Nimbus agents
          </h3>
          <ul className="mt-3 grid gap-2 sm:grid-cols-2">
            {selected.requiredInputs.map((item) => (
              <li
                key={item}
                className="flex items-start gap-2.5 rounded-xl border border-[#E5E5E2] bg-[#F6F6F4] px-3.5 py-2.5 text-xs text-[#3F3F3F]"
              >
                <span className="mt-0.5 inline-block h-1.5 w-1.5 shrink-0 rounded-full bg-[#181818]" />
                <span>{item}</span>
              </li>
            ))}
          </ul>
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
                              onClick={() => void handleCopy(snippetKey, step.snippet!)}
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
      </Card>

      {/* Request Integration Form */}
      <Card className="p-6 space-y-4">
        <div>
          <h3 className="text-base font-semibold text-[#181818]">
            Submit {selected.shortName} integration request
          </h3>
          <p className="mt-1 text-xs text-[#666660]">
            Do not paste secret keys or passwords. Share only non-sensitive
            account/project references and read-only role names.
          </p>
        </div>

        {error && <p role="alert">{error}</p>}
        {message && <p role="status">{message}</p>}

        <form onSubmit={(e) => void handleSubmit(e)} className="space-y-4">
          <Input
            required
            label={`${selected.shortName} account / project / subscription reference`}
            placeholder={
              selected.id === "aws"
                ? "123456789012"
                : selected.id === "azure"
                  ? "subscription-id"
                  : selected.id === "gcp"
                    ? "my-gcp-project-id"
                    : "ocid1.tenancy.oc1..."
            }
            value={accountRef}
            onChange={(e) => setAccountRef(e.target.value)}
            maxLength={160}
          />
          <label className="block space-y-1.5">
            <span className="text-xs font-medium text-[#3F3F3F]">
              What would you like to analyze?
            </span>
            <textarea
              required
              minLength={5}
              maxLength={2000}
              rows={3}
              placeholder="Example: Read-only IAM role created, Cost Explorer enabled, looking for compute and storage optimization reports."
              value={details}
              onChange={(e) => setDetails(e.target.value)}
              className="w-full rounded-xl border border-[#D4D4D0] bg-white px-3.5 py-2 text-sm text-[#181818] placeholder:text-[#9A9A95] focus:border-[#181818] focus:outline-none focus:ring-2 focus:ring-[#181818]/10"
            />
          </label>
          <Button type="submit" disabled={submitting}>
            {submitting ? "Submitting…" : "Send request to admin"}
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
                      Admin note: {r.admin_note}
                    </div>
                  )}
                </div>
                <span className="rounded-full border border-[#D4D4D0] bg-[#F6F6F4] px-2.5 py-0.5 text-[11px] font-medium capitalize text-[#181818]">
                  {r.status}
                </span>
              </div>
            ))}
          </div>
        </Card>
      )}
    </div>
  );
}
