import {
  Activity,
  ArrowRight,
  CheckSquare,
  Cloud,
  LineChart,
  Lock,
  Play,
  ShieldCheck,
} from "lucide-react";
import { Link } from "react-router-dom";
import { Brand } from "../components/Brand";
import { CloudLogo } from "../components/CloudLogos";

const SUPPORTED_CLOUDS: {
  id: "aws" | "azure" | "gcp" | "oci";
  name: string;
  label: string;
  detail: string;
}[] = [
  {
    id: "aws",
    name: "AWS",
    label: "Amazon Web Services",
    detail: "Cost Explorer, EC2, EBS, CloudWatch",
  },
  {
    id: "azure",
    name: "AZURE",
    label: "Microsoft Azure",
    detail: "Cost Management Reader, Azure Monitor",
  },
  {
    id: "gcp",
    name: "GCP",
    label: "Google Cloud Platform",
    detail: "BigQuery Billing Export, Monitoring",
  },
  {
    id: "oci",
    name: "OCI",
    label: "Oracle Cloud Infrastructure",
    detail: "Usage Reports, Compute, Volumes",
  },
];

const METRICS = [
  { value: "6", label: "Specialized FinOps agents" },
  { value: "4", label: "Eligible cloud providers" },
  { value: "90+", label: "Days of cost & usage history" },
  { value: "100%", label: "Read-only access model" },
];

const PROCESS_STEPS = [
  {
    step: "01",
    icon: Cloud,
    title: "Connect",
    text: "Pick your cloud provider and follow step-by-step console guides to gather read-only inputs safely.",
  },
  {
    step: "02",
    icon: LineChart,
    title: "Analyze",
    text: "Six coordinated agents inspect billing records, anomalies, utilization peaks, and monthly forecasts.",
  },
  {
    step: "03",
    icon: CheckSquare,
    title: "Approve",
    text: "Review evidence, estimated monthly savings, and risk level before recording an explicit decision.",
  },
  {
    step: "04",
    icon: Play,
    title: "Execute",
    text: "Apply verified optimization runs and preserve every action in an append-only audit trail.",
  },
];

const AGENTS = [
  {
    name: "Billing Intelligence Agent",
    role: "Breaks down daily spend, top services, and unexpected cost spikes.",
  },
  {
    name: "Resource Monitoring Agent",
    role: "Tracks CPU, memory, network, storage, and idle unattached volumes.",
  },
  {
    name: "Cost Forecasting Agent",
    role: "Projects month-end spend and evaluates budget overrun risk.",
  },
  {
    name: "Optimization Intelligence Agent",
    role: "Ranks rightsizing, off-hours scheduling, and storage archival options.",
  },
  {
    name: "Cloud Coordinator Agent",
    role: "Merges specialist outputs into one clear, prioritized report.",
  },
  {
    name: "Approval & Execution Gate Agent",
    role: "Blocks automatic changes until explicit human approval is recorded.",
  },
];

export function LandingPage() {
  return (
    <div className="min-h-screen bg-[#FBF9F6] text-[#141312] selection:bg-[#A6896E]/25">
      {/* Navigation */}
      <header className="mx-auto flex h-20 max-w-7xl items-center justify-between px-6 lg:px-10">
        <Brand to="/" size={28} />

        <nav className="hidden items-center gap-9 text-sm font-medium text-[#5E5A55] md:flex">
          <a href="#process" className="transition-colors hover:text-[#141312]">
            Process
          </a>
          <a href="#clouds" className="transition-colors hover:text-[#141312]">
            Clouds
          </a>
          <a href="#agents" className="transition-colors hover:text-[#141312]">
            Agents
          </a>
          <a href="#security" className="transition-colors hover:text-[#141312]">
            Security
          </a>
        </nav>

        <div className="flex items-center gap-4 text-sm font-medium">
          <Link
            to="/login"
            className="text-[#5E5A55] transition-colors hover:text-[#141312]"
          >
            Sign in
          </Link>
          <Link
            to="/register"
            className="inline-flex items-center gap-2 rounded-full bg-[#141312] px-5 py-2.5 text-sm font-medium text-[#FBF9F6] transition-colors hover:bg-[#2A2826]"
          >
            Get started
          </Link>
        </div>
      </header>

      <main>
        {/* Asymmetric Editorial Hero */}
        <section className="mx-auto max-w-7xl px-6 pt-8 pb-12 lg:px-10 lg:pt-12 lg:pb-14">
          <div className="grid items-center gap-10 lg:grid-cols-12 lg:gap-8">
            {/* Left Copy Column */}
            <div className="lg:col-span-6">
              <p className="text-[11px] font-medium uppercase tracking-[0.22em] text-[#9A7E64]">
                Connect &nbsp;/&nbsp; Analyze &nbsp;/&nbsp; Optimize
              </p>

              <h1 className="mt-5 text-4xl font-semibold leading-[1.06] tracking-[-0.03em] text-[#141312] sm:text-5xl lg:text-[62px]">
                Clear control for
                <span className="block text-[#A6896E]">cloud efficiency</span>
              </h1>

              <p className="mt-6 max-w-md text-[15px] leading-relaxed text-[#6E6A65] sm:text-base">
                Connect AWS, Azure, GCP, or Oracle Cloud with step-by-step
                read-only guides. Let six coordinated agents turn raw spend into
                verified savings.
              </p>

              <div className="mt-8 flex flex-wrap items-center gap-3.5">
                <Link
                  to="/register"
                  className="inline-flex items-center gap-2 rounded-full bg-[#141312] px-7 py-3 text-sm font-medium text-[#FBF9F6] transition-colors hover:bg-[#2A2826]"
                >
                  Get started
                  <ArrowRight className="h-4 w-4" />
                </Link>
                <a
                  href="#clouds"
                  className="inline-flex items-center rounded-full border border-[#D8D1C8] bg-transparent px-7 py-3 text-sm font-medium text-[#141312] transition-colors hover:border-[#141312]"
                >
                  Explore clouds
                </a>
              </div>
            </div>

            {/* Right Organic Masked Image Column */}
            <div className="relative flex justify-center lg:col-span-6 lg:justify-end">
              <div
                className="relative h-[360px] w-full max-w-[520px] overflow-hidden bg-[#EAE4DC] sm:h-[430px] lg:h-[470px]"
                style={{
                  borderRadius: "58% 42% 38% 62% / 44% 52% 48% 56%",
                }}
              >
                <img
                  src="/nimbus-hero.jpg"
                  alt="Cloud engineer reviewing infrastructure cost analysis in a calm studio"
                  className="h-full w-full object-cover object-center"
                />
              </div>
            </div>
          </div>

          {/* Subtle Clouds Strip */}
          <div className="mt-14 flex flex-wrap items-center gap-x-9 gap-y-4 border-t border-[#EAE4DC] pt-7">
            <span className="text-xs font-medium text-[#9A948D]">
              Works with
            </span>
            {SUPPORTED_CLOUDS.map((cloud) => (
              <span
                key={cloud.id}
                className="text-sm font-semibold tracking-[0.14em] text-[#8C8680]"
              >
                {cloud.name}
              </span>
            ))}
          </div>
        </section>

        {/* Full-Width Dark Metrics Band */}
        <section className="w-full bg-[#141312] text-[#FBF9F6]">
          <div className="mx-auto grid max-w-7xl grid-cols-2 divide-y divide-[#2A2826] px-6 lg:grid-cols-4 lg:divide-x lg:divide-y-0 lg:px-10">
            {METRICS.map((m) => (
              <div
                key={m.label}
                className="flex flex-col items-center justify-center px-6 py-10 text-center"
              >
                <div className="text-3xl font-medium tracking-tight text-[#B89A7E] sm:text-4xl lg:text-[44px]">
                  {m.value}
                </div>
                <div className="mt-2 text-xs text-[#A39D95]">{m.label}</div>
              </div>
            ))}
          </div>
        </section>

        {/* Process Section */}
        <section
          id="process"
          className="mx-auto max-w-7xl px-6 py-20 lg:px-10 lg:py-24"
        >
          <div className="max-w-xl">
            <p className="text-[11px] font-medium uppercase tracking-[0.22em] text-[#9A7E64]">
              Structured workflow
            </p>
            <h2 className="mt-3 text-3xl font-semibold tracking-[-0.02em] text-[#141312] sm:text-4xl">
              Four clear steps from cloud inputs to verified savings
            </h2>
          </div>

          <div className="mt-12 grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
            {PROCESS_STEPS.map(({ step, icon: Icon, title, text }) => (
              <div
                key={step}
                className="rounded-2xl border border-[#E8E2DA] bg-white p-6"
              >
                <div className="flex items-center justify-between">
                  <span className="text-xs font-medium tracking-widest text-[#9A7E64]">
                    {step}
                  </span>
                  <Icon
                    className="h-[18px] w-[18px] text-[#141312]"
                    strokeWidth={1.6}
                  />
                </div>
                <h3 className="mt-6 text-lg font-semibold text-[#141312]">
                  {title}
                </h3>
                <p className="mt-2 text-sm leading-relaxed text-[#6E6A65]">
                  {text}
                </p>
              </div>
            ))}
          </div>
        </section>

        {/* Eligible Clouds Section */}
        <section
          id="clouds"
          className="border-y border-[#E8E2DA] bg-white py-20 lg:py-24"
        >
          <div className="mx-auto max-w-7xl px-6 lg:px-10">
            <div className="flex flex-wrap items-end justify-between gap-6">
              <div className="max-w-xl">
                <p className="text-[11px] font-medium uppercase tracking-[0.22em] text-[#9A7E64]">
                  Eligible providers
                </p>
                <h2 className="mt-3 text-3xl font-semibold tracking-[-0.02em] text-[#141312] sm:text-4xl">
                  Guided setup for every major cloud
                </h2>
              </div>
              <Link
                to="/register"
                className="inline-flex items-center gap-2 rounded-full border border-[#D8D1C8] px-5 py-2.5 text-sm font-medium text-[#141312] transition-colors hover:border-[#141312]"
              >
                View setup guides
                <ArrowRight className="h-4 w-4" />
              </Link>
            </div>

            <div className="mt-12 grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
              {SUPPORTED_CLOUDS.map((cloud) => (
                <div
                  key={cloud.id}
                  className="rounded-2xl border border-[#E8E2DA] bg-[#FBF9F6] p-6"
                >
                  <CloudLogo provider={cloud.id} size={44} />
                  <h3 className="mt-5 text-base font-semibold text-[#141312]">
                    {cloud.label}
                  </h3>
                  <p className="mt-1.5 text-xs leading-relaxed text-[#6E6A65]">
                    {cloud.detail}
                  </p>
                </div>
              ))}
            </div>
          </div>
        </section>

        {/* Six Agents Section */}
        <section
          id="agents"
          className="mx-auto max-w-7xl px-6 py-20 lg:px-10 lg:py-24"
        >
          <div className="max-w-xl">
            <p className="text-[11px] font-medium uppercase tracking-[0.22em] text-[#9A7E64]">
              Multi-agent analysis
            </p>
            <h2 className="mt-3 text-3xl font-semibold tracking-[-0.02em] text-[#141312] sm:text-4xl">
              Six specialized agents working from one shared dataset
            </h2>
          </div>

          <div className="mt-12 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {AGENTS.map((agent) => (
              <div
                key={agent.name}
                className="rounded-2xl border border-[#E8E2DA] bg-white p-6"
              >
                <div className="flex items-center gap-2.5 text-[#141312]">
                  <Activity className="h-4 w-4 shrink-0 text-[#A6896E]" />
                  <h3 className="text-sm font-semibold">{agent.name}</h3>
                </div>
                <p className="mt-2.5 text-sm leading-relaxed text-[#6E6A65]">
                  {agent.role}
                </p>
              </div>
            ))}
          </div>
        </section>

        {/* Security & Governance Section */}
        <section
          id="security"
          className="border-t border-[#E8E2DA] bg-[#141312] py-20 text-[#FBF9F6]"
        >
          <div className="mx-auto max-w-7xl px-6 lg:px-10">
            <div className="grid gap-10 lg:grid-cols-3">
              {[
                {
                  icon: ShieldCheck,
                  title: "Tenant-isolated workspaces",
                  text: "Every query is verified against your organization, role, and session under PostgreSQL row-level security.",
                },
                {
                  icon: CheckSquare,
                  title: "Human approval required",
                  text: "Recommendations never execute automatically. Approval and execution remain strictly separate steps.",
                },
                {
                  icon: Lock,
                  title: "Read-only cloud inputs",
                  text: "No cloud passwords or write permissions are ever required to inspect costs, resources, or forecasts.",
                },
              ].map(({ icon: Icon, title, text }) => (
                <div key={title} className="space-y-3">
                  <div className="flex h-10 w-10 items-center justify-center rounded-full border border-[#2A2826] bg-[#1E1C1A]">
                    <Icon
                      className="h-[18px] w-[18px] text-[#B89A7E]"
                      strokeWidth={1.6}
                    />
                  </div>
                  <h3 className="text-base font-semibold text-[#FBF9F6]">
                    {title}
                  </h3>
                  <p className="text-sm leading-relaxed text-[#A39D95]">
                    {text}
                  </p>
                </div>
              ))}
            </div>

            <div className="mt-16 flex flex-wrap items-center justify-between gap-6 border-t border-[#2A2826] pt-10">
              <div>
                <h2 className="text-2xl font-semibold tracking-tight text-[#FBF9F6]">
                  Ready to structure your cloud costs?
                </h2>
                <p className="mt-1 text-sm text-[#A39D95]">
                  Create a workspace and follow the step-by-step cloud setup
                  guide.
                </p>
              </div>
              <div className="flex flex-wrap gap-3">
                <Link
                  to="/register"
                  className="inline-flex items-center gap-2 rounded-full bg-[#B89A7E] px-6 py-2.5 text-sm font-medium text-[#141312] transition-colors hover:bg-[#C9AE94]"
                >
                  Create workspace
                  <ArrowRight className="h-4 w-4" />
                </Link>
                <Link
                  to="/login"
                  className="inline-flex items-center rounded-full border border-[#3A3633] px-6 py-2.5 text-sm font-medium text-[#FBF9F6] transition-colors hover:border-[#B89A7E]"
                >
                  Sign in
                </Link>
              </div>
            </div>
          </div>
        </section>
      </main>

      <footer className="border-t border-[#2A2826] bg-[#141312] text-[#A39D95]">
        <div className="mx-auto flex h-16 max-w-7xl items-center justify-between px-6 text-xs lg:px-10">
          <span className="font-semibold tracking-wide text-[#FBF9F6]">
            Nimbus
          </span>
          <span>Cloud Cost &amp; Resource Optimization</span>
        </div>
      </footer>
    </div>
  );
}
