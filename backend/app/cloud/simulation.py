"""Offline AWS-shaped data. No network, SDK, role, credentials or actor context."""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from hashlib import sha256
from random import Random
from typing import Protocol


@dataclass(frozen=True)
class Snapshot:
    resources: list[dict]
    billing: list[dict]
    metrics: list[dict]


class SnapshotProvider(Protocol):
    def snapshot(self, reference: str, end: date) -> Snapshot: ...


# Fixture prices in USD per 30 days. They are not AWS quotes.
FLEET = {
    "EC2": (
        50,
        "i",
        (
            ("t3.medium", 31),
            ("m6i.large", 71),
            ("c6i.xlarge", 125),
            ("r6i.2xlarge", 368),
        ),
    ),
    "EBS": (35, "vol", (("gp3", 12), ("gp3", 32), ("io2", 150))),
    "RDS": (10, "db", (("db.m6g.large", 230), ("db.r6g.xlarge", 510))),
    "S3": (15, "bucket", (("Standard", 66), ("Standard-IA", 25))),
    "ALB": (6, "app", (("application", 42),)),
}
REGIONS = ("us-east-1", "us-west-2", "eu-west-1", "ap-south-1")


def money(cents: int) -> Decimal:
    return Decimal(cents).scaleb(-2)


def sample(
    service: str, index: int, day: date, load: float, state: str, rate: int
) -> dict:
    compute = service in ("EC2", "RDS")
    idle = service == "EC2" and index % 11 == 0
    unused = state == "available"
    cpu = (1.2 if idle else 9 if index % 5 == 0 else 46) * load
    memory = (6 if idle else 74 if index % 5 == 0 else 51) * load
    return dict(
        observed_on=day,
        cpu_pct=round(min(cpu, 99), 2) if compute else None,
        memory_pct=round(min(memory, 98), 2) if compute and index % 7 != 3 else None,
        network_mb=None if service == "EBS" else round((2 if idle else 5800) * load, 2),
        storage_gb=round(rate * (38 if service == "S3" else 4) * (0.9 + 0.1 * load), 2)
        if service in ("S3", "RDS")
        else rate * 10
        if service == "EBS"
        else None,
        iops=None
        if service in ("S3", "ALB")
        else 0
        if unused
        else int((2 if idle else 165) * load),
    )


class SimulatedAWS:
    def snapshot(self, reference: str, end: date) -> Snapshot:
        resources, metrics = [], []
        totals = defaultdict(int)
        for service, (size, prefix, prices) in FLEET.items():
            for i in range(size):
                key = sha256(f"v1:{reference}:{service}:{i}".encode()).hexdigest()[:17]
                external_id = f"{prefix}-{key}"
                model, rate = prices[int(key[:4], 16) % len(prices)]
                state = {
                    "EBS": "available" if i % 8 == 0 else "in-use",
                    "S3": "active",
                    "ALB": "active",
                }.get(service, "running")
                env = ("development", "staging", "production", "production")[i % 4]
                cost = 0
                rng = Random(key)
                # Calendar keyed load keeps overlapping days identical across refreshes.
                base = rng.uniform(0.65, 1.12)
                for age in range(89, -1, -1):
                    day = end - timedelta(days=age)
                    noise = (
                        int.from_bytes(
                            sha256(f"{key}:{day}".encode()).digest()[:2], "big"
                        )
                        / 65535
                    )
                    burst = day.toordinal() % 23 == 0 and service in (
                        "S3",
                        "ALB",
                        "EC2",
                    )
                    load = (
                        base
                        * (0.64 if day.weekday() >= 5 else 1)
                        * (0.8 + 0.4 * noise)
                        * (2.7 if burst else 1)
                    )
                    factor = {
                        "EBS": 1,
                        "RDS": 0.95 + 0.05 * load,
                        "EC2": 0.75 + 0.25 * load if env != "production" else 1,
                    }.get(service, 0.5 + 0.5 * load)
                    cents = round(rate * 100 * factor / 30)
                    totals[day, service] += cents
                    if age < 30:
                        cost += cents
                        point = sample(service, i, day, load, state, rate)
                        metrics.append(dict(external_id=external_id, **point))
                resources.append(
                    dict(
                        external_id=external_id,
                        resource_type=service,
                        instance_type=model,
                        region=REGIONS[int(key[-2:], 16) % len(REGIONS)],
                        state=state,
                        monthly_cost_usd=money(cost),
                        tags={
                            "Name": f"{env}-{service.lower()}-{i + 1:02}",
                            "Environment": env,
                            "Team": ("data", "platform", "payments")[i % 3],
                        },
                        utilization_summary={
                            k: v for k, v in point.items() if k != "observed_on"
                        },
                    )
                )
        return Snapshot(
            resources,
            [
                dict(usage_date=d, service_name=s, cost_usd=money(c))
                for (d, s), c in sorted(totals.items())
            ],
            metrics,
        )
