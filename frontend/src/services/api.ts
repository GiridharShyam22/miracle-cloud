import type {
  AdminOverviewResponse,
  AuditLogItem,
  AuthUser,
  CloudAccount,
  MfaSetupResponse,
  Organization,
  OrgUser,
  PortalRequestRecord,
  ReportItem,
  RoleType,
} from "../types/api";

const SAFE_METHODS = new Set(["GET", "HEAD", "OPTIONS"]);

function readCookie(name: string): string | null {
  const escaped = name.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const match = document.cookie.match(new RegExp(`(?:^|; )${escaped}=([^;]*)`));
  return match ? decodeURIComponent(match[1]) : null;
}

let inMemoryCsrf: string | null = null;

export function setCsrfToken(token: string | null): void {
  inMemoryCsrf = token;
}

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

const tabs = new BroadcastChannel("nimbusiq-session");
tabs.onmessage = () => location.reload();
window.addEventListener("pageshow", (e) => {
  if (e.persisted) location.reload();
});
export function changeSession(path: string) {
  tabs.postMessage("changed");
  location.replace(path);
}
let activeOrg = "";
export function bindOrg(id: string) {
  activeOrg = id;
}
export async function request<T>(
  path: string,
  init: RequestInit = {},
): Promise<T> {
  const method = (init.method || "GET").toUpperCase();
  const headers = new Headers(init.headers);
  if (!headers.has("Content-Type") && init.body) {
    headers.set("Content-Type", "application/json");
  }

  if (activeOrg) headers.set("X-Organization-Id", activeOrg);
  if (!SAFE_METHODS.has(method)) {
    const csrf = inMemoryCsrf || readCookie("nimbusiq_csrf");
    if (csrf) {
      headers.set("X-CSRF-Token", csrf);
    }
  }

  const res = await fetch(path, {
    ...init,
    method,
    headers,
    credentials: "same-origin",
    cache: "no-store",
    redirect: "error",
  });

  if (!res.ok) {
    if (res.status === 401 && activeOrg && path != "/api/v1/auth/mfa/verify")
      changeSession("/login");
    let detail = `Request failed (${res.status})`;
    try {
      const body = await res.json();
      if (typeof body?.detail === "string") {
        detail = body.detail;
      } else if (Array.isArray(body?.detail) && body.detail[0]?.msg) {
        detail = body.detail[0].msg;
      }
    } catch {
      // keep fallback detail
    }
    throw new ApiError(res.status, detail);
  }

  if (res.status === 204) {
    return undefined as T;
  }
  return (await res.json()) as T;
}

export const api = {
  health: () =>
    request<{ status: string; service: string; mode: string }>("/health"),

  logout: async (): Promise<void> => {
    await request<void>("/api/v1/auth/logout", { method: "POST" });
    setCsrfToken(null);
  },

  me: () => request<AuthUser>("/api/v1/auth/me"),

  mfaSetup: () =>
    request<MfaSetupResponse>("/api/v1/auth/mfa/setup", { method: "POST" }),

  mfaVerify: (totp_code: string) =>
    request<{ recovery_codes: string[] }>("/api/v1/auth/mfa/verify", {
      method: "POST",
      body: JSON.stringify({ totp_code }),
    }),

  getOrg: () => request<Organization>("/api/v1/org"),

  updateOrg: (payload: { name?: string; monthly_budget_usd?: number }) =>
    request<Organization>("/api/v1/org", {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  listOrgUsers: () => request<OrgUser[]>("/api/v1/org/users"),

  createOrgUser: (payload: {
    full_name: string;
    email: string;

    role: Exclude<RoleType, "platform_admin" | "owner">;
  }) =>
    request<OrgUser>("/api/v1/org/users", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  updateUserRole: (
    userId: string,
    role: Exclude<RoleType, "platform_admin" | "owner">,
  ) =>
    request<OrgUser>(`/api/v1/org/users/${encodeURIComponent(userId)}/role`, {
      method: "PATCH",
      body: JSON.stringify({ role }),
    }),

  deactivateOrgUser: (userId: string) =>
    request<void>(`/api/v1/org/users/${encodeURIComponent(userId)}`, {
      method: "DELETE",
    }),

  listCloudAccounts: () => request<CloudAccount[]>("/api/v1/cloud-accounts"),

  createCloudAccount: (payload: { name: string; account_ref: string }) =>
    request<CloudAccount>("/api/v1/cloud-accounts", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  prepareLiveAws: () =>
    request<{
      configured: boolean;
      nimbus_aws_account_id: string;
      external_id: string;
      region: string;
      cost_explorer_min_interval_hours: number;
      read_only_policy: Record<string, unknown>;
      trust_policy: Record<string, unknown>;
    }>("/api/v1/cloud-accounts/aws/live/prepare", { method: "POST" }),

  connectLiveAws: (payload: {
    name: string;
    account_id: string;
    read_role_arn: string;
    external_id: string;
    region: string;
  }) =>
    request<CloudAccount>("/api/v1/cloud-accounts/aws/live", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  deleteCloudAccount: (accountId: string) =>
    request<void>(`/api/v1/cloud-accounts/${encodeURIComponent(accountId)}`, {
      method: "DELETE",
    }),

  listReports: () => request<ReportItem[]>("/api/v1/reports"),

  createReport: (payload: {
    title: string;
    payload: Record<string, unknown>;
    data_source?: "simulated" | "aws_live";
  }) =>
    request<ReportItem>("/api/v1/reports", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  deleteReport: (reportId: string) =>
    request<void>(`/api/v1/reports/${encodeURIComponent(reportId)}`, {
      method: "DELETE",
    }),

  downloadReportUrl: (reportId: string) =>
    `/api/v1/reports/${encodeURIComponent(reportId)}/download`,

  listAuditLogs: (limit = 100) =>
    request<AuditLogItem[]>(`/api/v1/audit-logs?limit=${limit}`),

  listApprovals: (status: string, run: string, offset: number) => {
    const query = new URLSearchParams({ offset: String(offset), limit: "25" });
    if (status) query.set("status", status);
    if (run) query.set("run_id", run);
    return request<{ items: ApprovalItem[] }>("/api/v1/approvals?" + query);
  },
  simulate: (id: string, decision_id: string) =>
    request<{ execution: ExecutionItem }>(
      "/api/v1/approvals/" + encodeURIComponent(id) + "/execute",
      {
        method: "POST",
        body: JSON.stringify({ decision_id, mode: "simulation" }),
      },
    ),

  decideApproval: (
    recommendationId: string,
    payload: { decision: "approved" | "rejected"; comment?: string },
  ) =>
    request<{ recommendation: ApprovalItem; execution: ExecutionItem | null }>(
      `/api/v1/approvals/${encodeURIComponent(recommendationId)}/decide`,
      { method: "POST", body: JSON.stringify(payload) },
    ),

  getApprovalsSummary: (accountId?: string) =>
    request<{
      pending: number;
      approved: number;
      executed: number;
      blocked: number;
      failed: number;
      verified_usd: string;
    }>(
      "/api/v1/approvals/summary" +
        (accountId ? `?account_id=${encodeURIComponent(accountId)}` : ""),
    ),

  listExecutions: (offset: number) =>
    request<{ items: ExecutionItem[] }>(
      "/api/v1/executions?limit=25&offset=" + offset,
    ),

  listMyRequests: () =>
    request<{ items: PortalRequestRecord[] }>("/api/v1/requests"),

  createRequest: (payload: {
    provider: "aws" | "azure" | "gcp" | "oci" | "other";
    request_type: "cloud_integration" | "report_access" | "support";
    account_ref?: string;
    details: string;
  }) =>
    request<PortalRequestRecord>("/api/v1/requests", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  getAdminOverview: () =>
    request<AdminOverviewResponse>("/api/v1/admin/overview"),

  updateAdminRequest: (
    requestId: string,
    payload: {
      status: "approved" | "rejected" | "reviewed" | "pending";
      admin_note?: string;
    },
  ) =>
    request<PortalRequestRecord>(
      `/api/v1/admin/requests/${encodeURIComponent(requestId)}`,
      { method: "PATCH", body: JSON.stringify(payload) },
    ),

  chatAssistant: (message: string) =>
    request<{
      reply: string;
      topic: string;
      source: string;
      has_data: boolean;
      suggestions: string[];
    }>("/api/v1/assistant/chat", {
      method: "POST",
      body: JSON.stringify({ message }),
    }),
};

export interface ApprovalItem {
  account: string;
  decision_id: string | null;
  decided_at: string | null;
  comment: string | null;
  id: string;
  org_id: string;
  analysis_run_id: string;
  resource_id: string | null;
  action_type: string;
  title: string;
  estimated_monthly_savings_usd: number;
  verified_monthly_savings_usd: number | null;
  risk_level: string;
  performance_impact: string;
  reasoning: string;
  evidence: {
    resource?: string;
    environment?: string;
    state?: string;
    baseline?: string;
    peak?: Record<string, number>;
    model?: string;
    rate?: string;
  };
  status: string;
  data_source: string;
  created_at: string;
}

export interface ExecutionItem {
  id: string;
  org_id: string;
  recommendation_id: string;
  mode: string;
  status: string;
  pre_check_result: {
    passed?: boolean;
    reasons?: string[];
    action_type?: string;
    resource_external_id?: string | null;
  };
  verification_result: {
    verified?: boolean;
    previous_cost?: number;
    new_cost?: number;
    previous_state?: string | null;
    new_state?: string | null;
    verified_monthly_savings_usd?: number;
    reason?: string;
  };
  executed_at: string;
}
