import {
  ArrowRight,
  ChartNoAxesCombined,
  CheckSquare,
  Cloud,
  Database,
  History,
  Layers3,
  Play,
  Server,
  ShieldCheck,
  Wallet,
} from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { Brand } from "../components/Brand";
import { Trend } from "./DashboardPage";

const sample = [
  320, 378, 345, 425, 465, 420, 476, 510, 460, 418, 385, 431, 440, 392, 350,
  382, 335, 310, 365, 398, 379, 414, 384, 351, 370, 317, 285, 328, 302, 270,
];

const workflowSteps = [
  {
    step: "01",
    icon: Cloud,
    title: "Connect",
    text: "Register a simulated AWS account and sync 90 days of billing and 30 days of metrics.",
  },
  {
    step: "02",
    icon: ChartNoAxesCombined,
    title: "Analyze",
    text: "Inspect spending trends, forecasts, and ranked cost-reduction opportunities.",
  },
  {
    step: "03",
    icon: CheckSquare,
    title: "Approve",
    text: "Review evidence, risk level, and impact before recording an admin decision.",
  },
  {
    step: "04",
    icon: Play,
    title: "Execute",
    text: "Run verified simulations and track every state change in the audit trail.",
  },
];

export function LandingPage() {
  const [days, setDays] = useState(30);
  const rows = sample.slice(-days).map((amount, i) => ({
    day: "2026-11-" + String(31 - days + i).padStart(2, "0"),
    amount,
  }));
  const total = rows.reduce((s, r) => s + r.amount, 0);

  return (
    <div className="min-h-screen bg-white text-[#181818]">
      {/* Minimal Top Bar */}
      <header className="mx-auto flex h-20 max-w-6xl items-center justify-between px-6">
        <Brand to="/" size={30} />
        <nav className="hidden md:flex items-center gap-8 text-sm font-medium text-[#525252]">
          <a href="#workflow" className="hover:text-[#181818] transition-colors">
            Process
          </a>
          <a href="#preview" className="hover:text-[#181818] transition-colors">
            Overview
          </a>
          <a href="#security" className="hover:text-[#181818] transition-colors">
            Security
          </a>
          <a href="#faq" className="hover:text-[#181818] transition-colors">
            FAQ
          </a>
        </nav>
        <div className="flex items-center gap-4 text-sm font-medium">
          <Link
            to="/login"
            className="text-[#525252] hover:text-[#181818] transition-colors"
          >
            Log In
          </Link>
          <Link
            to="/register"
            className="inline-flex items-center gap-2 rounded-full bg-[#181818] px-5 py-2.5 text-white hover:bg-[#2E2E2E] transition-colors"
          >
            Sign Up <ArrowRight size={15} />
          </Link>
        </div>
      </header>

      <main>
        {/* Hero */}
        <section className="mx-auto max-w-4xl px-6 pt-20 pb-16 text-center">
          <h1 className="text-5xl sm:text-6xl md:text-7xl font-bold tracking-tight leading-[1.06] text-[#181818]">
            Cloud costs,
            <br />
            structured clearly.
          </h1>
          <p className="mx-auto mt-6 max-w-xl text-base sm:text-lg text-[#666660] leading-relaxed">
            Connect simulated AWS accounts, analyze spending and resource
            usage, approve changes, and verify savings in one planned flow.
          </p>
          <div className="mt-9 flex flex-wrap items-center justify-center gap-3">
            <Link
              to="/register"
              className="inline-flex items-center gap-2 rounded-full bg-[#181818] px-7 py-3 text-sm font-semibold text-white hover:bg-[#2E2E2E] transition-colors"
            >
              Get Started <ArrowRight size={16} />
            </Link>
            <a
              href="#workflow"
              className="inline-flex items-center gap-2 rounded-full border border-[#D4D4D0] bg-white px-7 py-3 text-sm font-semibold text-[#181818] hover:bg-[#F6F6F4] transition-colors"
            >
              See the workflow
            </a>
          </div>
        </section>

        {/* Structured 4-Step Process */}
        <section id="workflow" className="mx-auto max-w-6xl px-6 py-12">
          <div className="mb-8 flex flex-wrap items-end justify-between gap-4">
            <div>
              <p className="text-xs font-semibold uppercase tracking-widest text-[#737373]">
                Planned workflow
              </p>
              <h2 className="mt-2 text-2xl sm:text-3xl font-semibold tracking-tight">
                Four clear steps from spend to savings
              </h2>
            </div>
          </div>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {workflowSteps.map(({ step, icon: Icon, title, text }, idx) => (
              <div
                key={step}
                className={`rounded-2xl border p-6 ${
                  idx === 2
                    ? "border-[#181818] bg-[#181818] text-white"
                    : "border-[#E5E5E2] bg-[#F6F6F4] text-[#181818]"
                }`}
              >
                <div className="flex items-center justify-between">
                  <span
                    className={`text-xs font-semibold tracking-wider ${
                      idx === 2 ? "text-[#A3A3A0]" : "text-[#737373]"
                    }`}
                  >
                    {step}
                  </span>
                  <Icon
                    size={18}
                    className={idx === 2 ? "text-white" : "text-[#181818]"}
                    strokeWidth={1.75}
                  />
                </div>
                <h3 className="mt-5 text-lg font-semibold">{title}</h3>
                <p
                  className={`mt-2 text-sm leading-relaxed ${
                    idx === 2 ? "text-[#D4D4D0]" : "text-[#666660]"
                  }`}
                >
                  {text}
                </p>
              </div>
            ))}
          </div>
        </section>

        {/* Interactive Overview Preview */}
        <section id="preview" className="bg-[#F6F6F4] py-16 mt-8 border-y border-[#E5E5E2]">
          <div className="mx-auto max-w-5xl px-6">
            <div className="rounded-3xl border border-[#E5E5E2] bg-white p-6 sm:p-8">
              <div className="flex flex-wrap items-center gap-3 justify-between">
                <div className="flex items-center gap-3">
                  <h2 className="text-xl font-semibold tracking-tight">
                    Cloud overview
                  </h2>
                  <span className="rounded-full border border-[#E5E5E2] bg-[#F3F3F1] px-2.5 py-0.5 text-xs font-medium text-[#525252]">
                    Sample data
                  </span>
                </div>
                <select
                  aria-label="Sample period"
                  value={days}
                  onChange={(e) => setDays(Number(e.target.value))}
                >
                  {[30, 14, 7].map((d) => (
                    <option value={d} key={d}>
                      Last {d} days
                    </option>
                  ))}
                </select>
              </div>

              <div className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
                {[
                  {
                    icon: Wallet,
                    label: "Total spend",
                    value: "$" + total.toLocaleString("en-US"),
                  },
                  {
                    icon: Database,
                    label: "Daily average",
                    value: "$" + (total / days).toFixed(2),
                  },
                  { icon: Layers3, label: "AWS services", value: 5 },
                  { icon: Server, label: "Cloud resources", value: 116 },
                ].map(({ icon: Icon, label, value }) => (
                  <article
                    key={label}
                    className="rounded-2xl border border-[#E5E5E2] bg-[#F6F6F4] p-4"
                  >
                    <span className="flex items-center gap-2 text-xs font-medium text-[#666660]">
                      <Icon size={15} className="text-[#181818]" />
                      {label}
                    </span>
                    <strong className="mt-3 block text-2xl font-semibold tracking-tight text-[#181818]">
                      {value}
                    </strong>
                  </article>
                ))}
              </div>

              <div className="mt-7">
                <h3 className="text-sm font-semibold text-[#181818]">
                  Daily spend · November 2026
                </h3>
                <Trend rows={rows} label="USD" />
              </div>
            </div>
          </div>
        </section>

        {/* Principles / Security */}
        <section id="security" className="mx-auto max-w-6xl px-6 py-20">
          <div className="grid gap-10 md:grid-cols-3">
            {[
              {
                icon: ShieldCheck,
                title: "Isolated workspaces",
                text: "Access is verified against your organization, role, and session.",
              },
              {
                icon: History,
                title: "Append-only audit trail",
                text: "Every approval, rejection, and simulation run is recorded permanently.",
              },
              {
                icon: Cloud,
                title: "Offline simulation",
                text: "No AWS keys, live cloud access, or unapproved infrastructure changes.",
              },
            ].map(({ icon: Icon, title, text }) => (
              <div key={title} className="space-y-3">
                <div className="flex h-10 w-10 items-center justify-center rounded-full border border-[#E5E5E2] bg-[#F6F6F4]">
                  <Icon size={18} className="text-[#181818]" strokeWidth={1.75} />
                </div>
                <h3 className="text-lg font-semibold">{title}</h3>
                <p className="text-sm text-[#666660] leading-relaxed">{text}</p>
              </div>
            ))}
          </div>
        </section>

        {/* FAQ */}
        <section id="faq" className="mx-auto max-w-3xl px-6 pb-20">
          <h2 className="mb-6 text-2xl font-semibold tracking-tight">
            Frequently asked questions
          </h2>
          <div className="divide-y divide-[#E5E5E2] border-y border-[#E5E5E2]">
            <details className="py-5">
              <summary className="cursor-pointer text-sm font-semibold text-[#181818]">
                How do I load data?
              </summary>
              <p className="mt-2.5 text-sm text-[#666660] leading-relaxed">
                Open Cloud accounts, add a fictional account, then select Sync
                simulation. Organization and cloud administrators can sync.
              </p>
            </details>
            <details className="py-5">
              <summary className="cursor-pointer text-sm font-semibold text-[#181818]">
                Do recommendations change anything automatically?
              </summary>
              <p className="mt-2.5 text-sm text-[#666660] leading-relaxed">
                No. Approval and execution are separate steps. An administrator
                with MFA must explicitly approve and then run each simulation.
              </p>
            </details>
          </div>
        </section>
      </main>

      <footer className="border-t border-[#E5E5E2] bg-white">
        <div className="mx-auto flex h-16 max-w-6xl items-center justify-between px-6 text-xs text-[#737373]">
          <Brand to="/" size={22} />
          <span>Nimbus · Cloud Cost &amp; Resource Optimization</span>
        </div>
      </footer>
    </div>
  );
}
