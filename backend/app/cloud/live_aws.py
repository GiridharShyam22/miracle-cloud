"""Read-only Live AWS adapter using STS AssumeRole with required ExternalId.

Security invariants:
- Never stores long-lived customer AWS credentials; assumes a read-only role for 1 hour max.
- Always requires a unique ExternalId to prevent confused-deputy attacks.
- Gracefully skips individual services if a customer scopes down the read-only policy.
- Respects AWS Cost Explorer API costs ($0.01/request) via caller-enforced sync cooldown.
"""

from __future__ import annotations

import re
import secrets
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

from app.cloud.simulation import Snapshot
from app.core.config import get_settings

ACCOUNT_ID_RE = re.compile(r"^\d{12}$")
ROLE_ARN_RE = re.compile(r"^arn:aws:iam::(\d{12}):role/[\w+=,.@/-]{1,128}$")

READ_ONLY_POLICY_ACTIONS = [
    "ce:GetCostAndUsage",
    "ce:GetCostForecast",
    "ec2:DescribeInstances",
    "ec2:DescribeVolumes",
    "rds:DescribeDBInstances",
    "s3:ListAllMyBuckets",
    "elasticloadbalancing:DescribeLoadBalancers",
    "elasticloadbalancing:DescribeTargetGroups",
    "cloudwatch:GetMetricData",
    "cloudwatch:ListMetrics",
]


def generate_external_id() -> str:
    return f"nimbus-{secrets.token_urlsafe(24)}"


def validate_aws_role_inputs(
    account_id: str, read_role_arn: str, external_id: str
) -> tuple[str, str, str]:
    acc = account_id.strip()
    arn = read_role_arn.strip()
    ext = external_id.strip()
    if not ACCOUNT_ID_RE.match(acc):
        raise ValueError("AWS Account ID must be exactly 12 digits.")
    match = ROLE_ARN_RE.match(arn)
    if not match:
        raise ValueError(
            "Role ARN must look like arn:aws:iam::<12-digit-account-id>:role/<RoleName>."
        )
    if match.group(1) != acc:
        raise ValueError("Role ARN account ID must match the provided AWS Account ID.")
    if len(ext) < 16 or len(ext) > 128:
        raise ValueError("External ID must be between 16 and 128 characters.")
    return acc, arn, ext


def build_read_only_policy() -> dict[str, Any]:
    return {
        "Version": "2012-10-17",
        "Statement": [
            {
                "Effect": "Allow",
                "Action": READ_ONLY_POLICY_ACTIONS,
                "Resource": "*",
            }
        ],
    }


def build_trust_policy(nimbus_aws_account_id: str, external_id: str) -> dict[str, Any]:
    principal_id = nimbus_aws_account_id.strip() or "<NIMBUS_AWS_ACCOUNT_ID>"
    return {
        "Version": "2012-10-17",
        "Statement": [
            {
                "Effect": "Allow",
                "Principal": {"AWS": f"arn:aws:iam::{principal_id}:root"},
                "Action": "sts:AssumeRole",
                "Condition": {"StringEquals": {"sts:ExternalId": external_id}},
            }
        ],
    }


def is_live_aws_configured() -> bool:
    s = get_settings()
    return bool(
        s.nimbus_aws_account_id.strip()
        and ACCOUNT_ID_RE.match(s.nimbus_aws_account_id.strip())
        and s.nimbus_aws_access_key_id.strip()
        and s.nimbus_aws_secret_access_key.strip()
    )


def _import_boto3():
    try:
        import boto3  # type: ignore[import-untyped]
        from botocore.exceptions import BotoCoreError, ClientError  # type: ignore[import-untyped]

        return boto3, BotoCoreError, ClientError
    except ImportError as exc:
        raise RuntimeError(
            "boto3 is not installed. Run `pip install boto3` in the backend environment."
        ) from exc


def assume_read_only_session(
    role_arn: str, external_id: str, region: str | None = None
):
    s = get_settings()
    if not is_live_aws_configured():
        raise RuntimeError(
            "Live AWS connector is not configured on the server. "
            "Set NIMBUS_AWS_ACCOUNT_ID, NIMBUS_AWS_ACCESS_KEY_ID, and NIMBUS_AWS_SECRET_ACCESS_KEY."
        )
    boto3, BotoCoreError, ClientError = _import_boto3()
    target_region = region or s.nimbus_aws_region or "us-east-1"
    sts = boto3.client(
        "sts",
        aws_access_key_id=s.nimbus_aws_access_key_id,
        aws_secret_access_key=s.nimbus_aws_secret_access_key,
        region_name=target_region,
    )
    try:
        creds = sts.assume_role(
            RoleArn=role_arn,
            RoleSessionName="nimbus-readonly-sync",
            ExternalId=external_id,
            DurationSeconds=3600,
        )["Credentials"]
    except (ClientError, BotoCoreError) as exc:
        raise RuntimeError(f"STS AssumeRole failed: {exc}") from exc

    return boto3.Session(
        aws_access_key_id=creds["AccessKeyId"],
        aws_secret_access_key=creds["SecretAccessKey"],
        aws_session_token=creds["SessionToken"],
        region_name=target_region,
    )


def _tag_map(tags: list[dict[str, str]] | None, default_name: str) -> dict[str, str]:
    parsed = {t.get("Key", ""): t.get("Value", "") for t in (tags or []) if t.get("Key")}
    return {
        "Name": parsed.get("Name") or default_name,
        "Team": parsed.get("Team") or parsed.get("Owner") or "default",
    }


def _short_service(service_name: str) -> str:
    low = service_name.lower()
    if "elastic compute" in low or "ec2" in low:
        return "EC2"
    if "storage" in low or "simple storage" in low or "s3" in low:
        return "S3"
    if "relational database" in low or "rds" in low:
        return "RDS"
    if "load balancing" in low or "elb" in low:
        return "ALB"
    if "ebs" in low:
        return "EBS"
    return service_name[:120]


class LiveAWS:
    def __init__(self, role_arn: str, external_id: str, region: str | None = None):
        self.role_arn = role_arn
        self.external_id = external_id
        self.region = region or get_settings().nimbus_aws_region or "us-east-1"

    def verify(self) -> dict[str, str]:
        session = assume_read_only_session(self.role_arn, self.external_id, self.region)
        identity = session.client("sts").get_caller_identity()
        return {
            "account": str(identity.get("Account", "")),
            "arn": str(identity.get("Arn", "")),
        }

    def snapshot(self, reference: str, end: date, *, days: int = 90) -> Snapshot:
        session = assume_read_only_session(self.role_arn, self.external_id, self.region)
        billing = self._fetch_billing(session, end, days=days)
        resources = self._fetch_resources(session)
        metrics = self._fetch_metrics(session, resources, end, days=30)
        return Snapshot(resources=resources, billing=billing, metrics=metrics)

    def _fetch_billing(self, session, end: date, *, days: int = 90) -> list[dict]:
        # Cost Explorer end date is exclusive
        start_day = end - timedelta(days=max(1, days - 1))
        end_exclusive = end + timedelta(days=1)
        rows: list[dict] = []
        try:
            ce = session.client("ce", region_name="us-east-1")
            resp = ce.get_cost_and_usage(
                TimePeriod={
                    "Start": start_day.isoformat(),
                    "End": end_exclusive.isoformat(),
                },
                Granularity="DAILY",
                Metrics=["UnblendedCost"],
                GroupBy=[{"Type": "DIMENSION", "Key": "SERVICE"}],
            )
            for period in resp.get("ResultsByTime", []):
                usage_day = date.fromisoformat(period["TimePeriod"]["Start"])
                for group in period.get("Groups", []):
                    raw_svc = (group.get("Keys") or ["Other"])[0]
                    amount_str = (
                        group.get("Metrics", {})
                        .get("UnblendedCost", {})
                        .get("Amount", "0")
                    )
                    cost = Decimal(str(amount_str)).quantize(Decimal("0.0001"))
                    if cost <= 0:
                        continue
                    rows.append(
                        {
                            "usage_date": usage_day,
                            "service_name": _short_service(raw_svc),
                            "cost_usd": cost,
                        }
                    )
        except Exception:
            # Skip gracefully if Cost Explorer isn't enabled or permitted yet
            return []
        return rows

    def _fetch_resources(self, session) -> list[dict]:
        resources: list[dict] = []
        region = self.region

        # EC2 instances
        try:
            ec2 = session.client("ec2", region_name=region)
            for page in ec2.get_paginator("describe_instances").paginate():
                for res in page.get("Reservations", []):
                    for inst in res.get("Instances", []):
                        inst_id = inst["InstanceId"]
                        state = (inst.get("State") or {}).get("Name", "unknown")
                        resources.append(
                            {
                                "external_id": inst_id,
                                "resource_type": "EC2",
                                "instance_type": inst.get("InstanceType"),
                                "region": region,
                                "state": state,
                                "monthly_cost_usd": Decimal("0.00"),
                                "tags": _tag_map(inst.get("Tags"), inst_id),
                                "utilization_summary": {},
                            }
                        )
        except Exception:
            pass

        # EBS volumes
        try:
            ec2 = session.client("ec2", region_name=region)
            for page in ec2.get_paginator("describe_volumes").paginate():
                for vol in page.get("Volumes", []):
                    vol_id = vol["VolumeId"]
                    resources.append(
                        {
                            "external_id": vol_id,
                            "resource_type": "EBS",
                            "instance_type": vol.get("VolumeType"),
                            "region": region,
                            "state": vol.get("State", "unknown"),
                            "monthly_cost_usd": Decimal("0.00"),
                            "tags": _tag_map(vol.get("Tags"), vol_id),
                            "utilization_summary": {
                                "storage_gb": vol.get("Size"),
                                "iops": vol.get("Iops"),
                            },
                        }
                    )
        except Exception:
            pass

        # RDS instances
        try:
            rds = session.client("rds", region_name=region)
            for page in rds.get_paginator("describe_db_instances").paginate():
                for db in page.get("DBInstances", []):
                    db_id = db["DBInstanceIdentifier"]
                    resources.append(
                        {
                            "external_id": db_id,
                            "resource_type": "RDS",
                            "instance_type": db.get("DBInstanceClass"),
                            "region": region,
                            "state": db.get("DBInstanceStatus", "available"),
                            "monthly_cost_usd": Decimal("0.00"),
                            "tags": {"Name": db_id, "Team": "default"},
                            "utilization_summary": {
                                "storage_gb": db.get("AllocatedStorage")
                            },
                        }
                    )
        except Exception:
            pass

        # S3 buckets
        try:
            s3 = session.client("s3")
            for bucket in s3.list_buckets().get("Buckets", []):
                name = bucket["Name"]
                resources.append(
                    {
                        "external_id": f"s3-{name}"[:128],
                        "resource_type": "S3",
                        "instance_type": "Standard",
                        "region": "global",
                        "state": "available",
                        "monthly_cost_usd": Decimal("0.00"),
                        "tags": {"Name": name, "Team": "default"},
                        "utilization_summary": {},
                    }
                )
        except Exception:
            pass

        # ALB load balancers
        try:
            elb = session.client("elbv2", region_name=region)
            for lb in elb.describe_load_balancers().get("LoadBalancers", []):
                name = lb["LoadBalancerName"]
                resources.append(
                    {
                        "external_id": f"alb-{name}"[:128],
                        "resource_type": "ALB",
                        "instance_type": lb.get("Type", "application"),
                        "region": region,
                        "state": (lb.get("State") or {}).get("Code", "active"),
                        "monthly_cost_usd": Decimal("0.00"),
                        "tags": {"Name": name, "Team": "default"},
                        "utilization_summary": {},
                    }
                )
        except Exception:
            pass

        return resources

    def _fetch_metrics(
        self, session, resources: list[dict], end: date, *, days: int = 30
    ) -> list[dict]:
        ec2_ids = [
            r["external_id"]
            for r in resources
            if r["resource_type"] == "EC2"
        ][:40]
        if not ec2_ids:
            return []

        cw = session.client("cloudwatch", region_name=self.region)
        start_dt = datetime.combine(
            end - timedelta(days=max(1, days - 1)),
            datetime.min.time(),
            tzinfo=timezone.utc,
        )
        end_dt = datetime.combine(
            end + timedelta(days=1), datetime.min.time(), tzinfo=timezone.utc
        )

        queries = []
        id_map: dict[str, str] = {}
        for idx, inst_id in enumerate(ec2_ids):
            qid = f"cpu_{idx}"
            id_map[qid] = inst_id
            queries.append(
                {
                    "Id": qid,
                    "MetricStat": {
                        "Metric": {
                            "Namespace": "AWS/EC2",
                            "MetricName": "CPUUtilization",
                            "Dimensions": [{"Name": "InstanceId", "Value": inst_id}],
                        },
                        "Period": 86400,
                        "Stat": "Average",
                    },
                    "ReturnData": True,
                }
            )

        metrics: list[dict] = []
        try:
            resp = cw.get_metric_data(
                MetricDataQueries=queries,
                StartTime=start_dt,
                EndTime=end_dt,
            )
            for result in resp.get("MetricDataResults", []):
                ext_id = id_map.get(result["Id"])
                if not ext_id:
                    continue
                for ts, val in zip(result.get("Timestamps", []), result.get("Values", [])):
                    metrics.append(
                        {
                            "external_id": ext_id,
                            "observed_on": ts.date(),
                            "cpu_pct": round(min(max(float(val), 0.0), 100.0), 2),
                            "memory_pct": None,
                            "network_mb": None,
                            "storage_gb": None,
                            "iops": None,
                        }
                    )
        except Exception:
            return []
        return metrics
