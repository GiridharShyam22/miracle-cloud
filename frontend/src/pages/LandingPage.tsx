import {
  Cloud,
  ChartNoAxesCombined,
  Database,
  ArrowRight,
  Server,
  Wallet,
  Activity,
  ShieldCheck,
  Layers3,
} from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { Trend } from "./DashboardPage";
import "../style.css";
const sample = [
  320, 378, 345, 425, 465, 420, 476, 510, 460, 418, 385, 431, 440, 392, 350,
  382, 335, 310, 365, 398, 379, 414, 384, 351, 370, 317, 285, 328, 302, 270,
];
export function LandingPage() {
  const [days, setDays] = useState(30);
  const rows = sample
    .slice(-days)
    .map((amount, i) => ({
      day: "2026-11-" + String(31 - days + i).padStart(2, "0"),
      amount,
    }));
  const total = rows.reduce((s, r) => s + r.amount, 0);
  return (
    <div className="landing">
      <header className="top">
        <Link to="/" className="brand">
          <Cloud color="#2155e9" size={34} />
          Nimbus<span>IQ</span>
        </Link>
        <nav>
          <a href="#preview">Overview</a>
          <a href="#security">Security</a>
          <a href="#faq">FAQ</a>
        </nav>
        <div>
          <Link to="/login">Sign in</Link>
          <Link
            to="/register"
            className="inline-flex items-center gap-2 bg-blue-700 text-white px-4 py-3 rounded-lg"
          >
            Get started <ArrowRight size={16} />
          </Link>
        </div>
      </header>
      <main>
        <div className="sky">
          <div className="hero">
            <span className="eyebrow">
              <Activity size={16} />
              Cloud cost intelligence
            </span>
            <h1>
              Cloud costs, <em>under control.</em>
            </h1>
            <p>
              Explore simulated AWS spending, compare services, and see how your
              resources perform over time.
            </p>
            <div>
              <Link
                className="inline-flex gap-2 items-center bg-blue-700 text-white h-12 px-6 font-semibold rounded-lg"
                to="/register"
              >
                Create workspace <ArrowRight size={17} />
              </Link>
              <a
                className="inline-flex items-center gap-2 bg-white h-12 px-6 border rounded-lg font-semibold"
                href="#preview"
              >
                <ChartNoAxesCombined size={18} />
                Explore sample
              </a>
            </div>
          </div>
          <section className="preview" id="preview">
            <header>
              <h2>Cloud overview</h2>
              <span className="tag">Sample data</span>
              <select
                className="ml-auto"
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
            </header>
            <div className="stats">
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
                <article key={label}>
                  <span>
                    <Icon size={18} />
                    {label}
                  </span>
                  <strong>{value}</strong>
                </article>
              ))}
            </div>
            <h3>Daily spend · November 2026</h3>
            <Trend rows={rows} label="USD" />
          </section>
        </div>
        <section id="security" className="info">
          {[
            {
              icon: ShieldCheck,
              title: "Isolated workspaces",
              text: "Access is checked against your organization and role.",
            },
            {
              icon: ChartNoAxesCombined,
              title: "90 days of billing",
              text: "Explore costs across EC2, EBS, RDS, S3 and load balancers.",
            },
            {
              icon: Cloud,
              title: "Offline simulation",
              text: "No AWS keys, live cloud access or infrastructure changes.",
            },
          ].map(({ icon: Icon, title, text }) => (
            <div key={title}>
              <Icon />
              <h3>{title}</h3>
              <p>{text}</p>
            </div>
          ))}
        </section>
        <section id="faq">
          <h2>Frequently asked questions</h2>
          <details>
            <summary>How do I load data?</summary>
            <p>
              Open Cloud accounts, add a fictional account, then choose Sync
              simulation. Owners and cloud or organization administrators can
              sync.
            </p>
          </details>
          <details>
            <summary>What does Groq receive?</summary>
            <p>
              When enabled, glossary requests send only a predefined concept.
              Billing and monitoring data stay local.
            </p>
          </details>
        </section>
      </main>
    </div>
  );
}
