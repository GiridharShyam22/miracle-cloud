"""Pure, reproducible analysis of one account snapshot. No I/O or model access."""

from collections import defaultdict
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from statistics import mean, median
from typing import TypedDict

D = Decimal
ZERO = D(0)


def usd(amount: Decimal) -> str:
    return str(amount.quantize(D(".01"), rounding=ROUND_HALF_UP))


class Snapshot(TypedDict):
    end: date
    budget: Decimal
    account_count: int
    bills: list[tuple[date, str, Decimal]]
    resources: list[dict]


def series(snapshot: Snapshot) -> dict[date, Decimal]:
    daily = defaultdict(Decimal)
    for day, _, amount in snapshot["bills"]:
        daily[day] += amount
    return dict(sorted(daily.items()))


def billing(snapshot: Snapshot) -> dict:
    daily = series(snapshot)
    dates = list(daily)
    end = snapshot["end"]
    services = defaultdict(Decimal)
    anomalies = []
    for day, service, cost in snapshot["bills"]:
        if day > end - timedelta(days=30):
            services[service] += cost
    for i, day in enumerate(dates):
        if i < 28:
            continue
        reference = [daily[dates[i - j]] for j in (7, 14, 21, 28)]
        baseline = median(reference)
        mad = median(abs(x - baseline) for x in reference)
        delta = daily[day] - baseline
        if delta > max(D(10), baseline * D(".12"), 6 * mad):
            anomalies.append(
                {
                    "day": str(day),
                    "actual": usd(daily[day]),
                    "baseline": usd(baseline),
                    "increase": usd(delta),
                }
            )
    vals = list(daily.values())
    mtd = sum((v for day, v in daily.items() if day >= end.replace(day=1)), ZERO)
    return {
        "latest": usd(vals[-1]),
        "week": usd(sum(vals[-7:])),
        "prior_week": usd(sum(vals[-14:-7])),
        "month_to_date": usd(mtd),
        "last_30": usd(sum(vals[-30:])),
        "budget_exceeded": mtd > snapshot["budget"],
        "services": [
            {"name": s, "cost": usd(v)}
            for s, v in sorted(services.items(), key=lambda x: -x[1])
        ],
        "anomalies": sorted(anomalies, key=lambda x: D(x["increase"]), reverse=True),
    }


def seasonal(values: list[Decimal], horizon: int) -> list[Decimal]:
    return [mean(values[-28 + j :: 7]) for j in range(7)] * (horizon // 7) + [
        mean(values[-28 + j :: 7]) for j in range(horizon % 7)
    ]


def ridge(values: list[Decimal], horizon: int) -> list[Decimal]:
    import numpy as np
    import pandas as pd
    from sklearn.linear_model import Ridge

    indices = np.arange(len(values) + horizon)
    features = pd.get_dummies(indices % 7, dtype=float)
    features["weeks"] = indices / 7
    model = Ridge(alpha=2).fit(
        features.iloc[: len(values)].values, np.array(values, dtype=float)
    )
    return [
        D(str(max(0.0, x))) for x in model.predict(features.iloc[len(values) :].values)
    ]


def forecast(snapshot: Snapshot) -> dict:
    daily = series(snapshot)
    values = list(daily.values())
    end = snapshot["end"]
    start = (end.replace(day=28) + timedelta(days=4)).replace(day=1)
    stop = (start.replace(day=28) + timedelta(days=4)).replace(day=1)
    if len(values) < 56 or list(daily) != [
        end - timedelta(days=i) for i in reversed(range(len(values)))
    ]:
        avg = (sum(values, ZERO) / D(len(values))) if values else ZERO
        rows = []
        d = start
        while d < stop:
            rows.append({"day": str(d), "cost": usd(avg)})
            d += timedelta(days=1)
        total = sum(D(row["cost"]) for row in rows)
        budget = snapshot["budget"]
        return {
            "month": start.strftime("%Y-%m"),
            "model": "Observed daily average (sparse AWS history)",
            "mae": "0.00",
            "days": len(values),
            "predicted": usd(total),
            "low": usd(max(ZERO, total * D("0.85"))),
            "high": usd(total * D("1.15")),
            "budget": usd(budget),
            "scope": "organization" if snapshot["account_count"] == 1 else "single_account",
            "risk": "high" if total > budget else "low",
            "backtest": {},
            "daily": rows,
        }
    horizon = (stop - end).days - 1
    # Four rolling folds, each predicting a held-out week from earlier days only.
    scores = {}
    for name, method in (
        ("Weekday average", seasonal),
        ("Ridge trend with weekday effects", ridge),
    ):
        errors = []
        try:
            for cutoff in range(len(values) - 28, len(values), 7):
                pred = method(values[:cutoff], 7)
                errors.extend(
                    abs(a - b)
                    for a, b in zip(values[cutoff : cutoff + 7], pred, strict=True)
                )
            scores[name] = (mean(errors), method, errors)
        except ImportError:
            continue
    name = min(scores, key=lambda k: scores[k][0])
    mae, chosen, errors = scores[name]
    predicted = chosen(values, horizon)
    rows = []
    for i, value in enumerate(predicted, 1):
        day = end + timedelta(days=i)
        if day >= start:
            rows.append({"day": str(day), "cost": usd(value)})
    total = sum(D(row["cost"]) for row in rows)
    # A sensitivity band, not a statistical confidence interval.
    margin = mae * len(rows)
    budget = snapshot["budget"]
    return {
        "month": start.strftime("%Y-%m"),
        "model": name,
        "mae": usd(mae),
        "days": len(values),
        "predicted": usd(total),
        "low": usd(max(ZERO, total - margin)),
        "high": usd(total + margin),
        "budget": usd(budget),
        "scope": "organization" if snapshot["account_count"] == 1 else "single_account",
        "risk": "high"
        if total > budget
        else "partial"
        if snapshot["account_count"] > 1
        else "medium"
        if total >= budget * D(".85")
        else "low",
        "daily": rows,
        "backtest": {k: usd(v[0]) for k, v in scores.items()},
    }


def monitor(snapshot: Snapshot) -> dict:
    findings = []
    counts = {
        "idle": 0,
        "oversized": 0,
        "unattached": 0,
        "incomplete": 0,
        "protected": 0,
        "memory_pressure": 0,
    }
    for r in snapshot["resources"]:
        service = r["service"]
        if service not in ("EC2", "EBS"):
            continue
        samples = r["samples"]
        is_live = bool(r.get("live"))
        peak: dict[str, float] = {}
        kind = None

        if is_live:
            if service == "EBS" and r["state"] == "available":
                kind = "unattached"
                iops_vals = [p["iops"] for p in samples if p.get("iops") is not None]
                peak = {"iops": float(max(iops_vals)) if iops_vals else 0.0}
            elif service == "EC2" and r["state"] == "running":
                cpu_vals = [float(p["cpu_pct"]) for p in samples if p.get("cpu_pct") is not None]
                if not cpu_vals:
                    # Brand-new instance with no CloudWatch points yet — still surface as review candidate
                    counts["incomplete"] += 1
                    continue
                peak_cpu = max(cpu_vals)
                peak = {"cpu_pct": round(peak_cpu, 2)}
                if peak_cpu < 5:
                    kind = "idle"
                elif peak_cpu < 30:
                    kind = "oversized"
            else:
                continue
        else:
            fields = (
                ["iops"]
                if service == "EBS"
                else ["cpu_pct", "memory_pct", "network_mb", "iops"]
            )
            if len(samples) != 30 or any(p.get(k) is None for p in samples for k in fields):
                counts["incomplete"] += 1
                continue
            peak = {k: max(p[k] for p in samples) for k in fields}
            if service == "EBS" and r["state"] == "available" and peak["iops"] == 0:
                kind = "unattached"
            if service == "EC2" and r["state"] == "running":
                if peak["cpu_pct"] < 30 and peak["memory_pct"] >= 70:
                    counts["memory_pressure"] += 1
                if (
                    peak["cpu_pct"] < 5
                    and peak["memory_pct"] < 25
                    and peak["network_mb"] < 10
                    and peak["iops"] < 10
                ):
                    kind = "idle"
                elif (
                    peak["cpu_pct"] < 30
                    and peak["memory_pct"] < 45
                    and peak["network_mb"] < 12000
                    and peak["iops"] < 300
                ):
                    kind = "oversized"
        if not kind:
            continue
        counts[kind] += 1
        if r["protected"]:
            counts["protected"] += 1
            continue
        evidence = {
            "days": len(samples) if is_live else 30,
            "environment": r["environment"],
            "state": r["state"],
            "model": r["model"],
            "cost_basis": r.get("cost_basis", "reported"),
            "peak": {k: float(v) for k, v in peak.items()},
        }
        if service == "EC2":
            cpu_vals = [float(p["cpu_pct"]) for p in samples if p.get("cpu_pct") is not None]
            if len(cpu_vals) >= 14:
                evidence["cpu_week_change"] = round(
                    float(mean(cpu_vals[-7:]) - mean(cpu_vals[:7])),
                    2,
                )
        else:
            last_gb = samples[-1].get("storage_gb") if samples else None
            evidence["storage_gb"] = float(last_gb or 0)
        findings.append(
            {
                "resource_id": r["id"],
                "external_id": r["external_id"],
                "kind": kind,
                "cost": usd(r["cost"]),
                "evidence": evidence,
            }
        )
    return dict(**counts, examined=len(snapshot["resources"]), findings=findings)


# Illustrative scenario rates, never verified savings or executable instructions.
SCENARIOS = {
    "schedule": (
        "Review an off-hours schedule",
        "0.40",
        "low",
        "Workloads may be unavailable outside the agreed window.",
        "Confirm the owner and working hours. Model a forty percent reduction in billed runtime.",
    ),
    "resize": (
        "Evaluate a smaller instance",
        "0.25",
        "medium",
        "Less headroom during bursts.",
        "Load-test a smaller configuration and confirm memory and network limits. Model a quarter lower rate.",
    ),
    "storage": (
        "Review unattached storage",
        "0.80",
        "high",
        "Data loss if retention or recovery requirements are missed.",
        "Check ownership, backups and retention. Assume retained copies cost one fifth of current storage.",
    ),
}


def optimize(monitoring: dict) -> list[dict]:
    options = []
    for item in monitoring["findings"]:
        actions = {
            "idle": ["schedule", "resize"],
            "oversized": ["resize"],
            "unattached": ["storage"],
        }[item["kind"]]
        for action in actions:
            title, fraction, risk, impact, reason = SCENARIOS[action]
            estimate = usd(D(item["cost"]) * D(fraction))
            if D(estimate) > 0:
                options.append(
                    dict(
                        **item,
                        action=action,
                        title=title,
                        rate=fraction,
                        risk=risk,
                        impact=impact,
                        reason=reason,
                        estimate=estimate,
                    )
                )
    return options


def coordinate(options: list[dict]) -> dict:
    def priority(item):
        risk = {"low": 1, "medium": 2, "high": 4}[item["risk"]]
        importance = 2 if item["evidence"]["environment"] == "staging" else 1
        return (
            -D(item["estimate"]) / (risk * importance),
            item["resource_id"],
            item["action"],
        )

    selected = {}
    for item in sorted(options, key=priority):
        selected.setdefault(item["resource_id"], item)
    return {
        "items": list(selected.values()),
        "conflicts": len(options) - len(selected),
        "estimated_monthly_usd": usd(
            sum((D(r["estimate"]) for r in selected.values()), ZERO)
        ),
    }
