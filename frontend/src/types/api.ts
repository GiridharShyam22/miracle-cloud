export type RoleType = 'viewer' | 'analyst' | 'cloud_admin' | 'owner' | 'org_admin' | 'platform_admin'

export interface AuthUser {
  user_id: string
  org_id: string
  email: string
  full_name: string
  role: RoleType
  mfa_enabled: boolean
  mfa_verified: boolean
  csrf_token?: string | null
}

export interface Organization {
  id: string
  name: string
  slug: string
  monthly_budget_usd: string
  mode: 'simulation' | 'live'
  created_at: string
}

export interface OrgUser {
  id: string
  org_id: string
  email: string
  full_name: string
  role: RoleType
  is_active: boolean
  mfa_enabled: boolean
  created_at: string
}

export interface CloudAccount {
  id: string
  org_id: string
  provider: 'aws'
  last_synced_at: string|null
  name: string
  account_ref: string
  mode: 'simulation' | 'live'
  has_credentials: boolean
  read_role_arn: string | null
  exec_role_arn: string | null
  created_at: string
}

export interface ReportItem {
  id: string
  org_id: string
  title: string
  data_source: 'simulated' | 'aws_live'
  created_at: string
}

export interface AuditLogItem {
  id: string
  org_id: string
  actor_user_id: string | null
  event_type: string
  entity_type: string | null
  entity_id: string | null
  ip_address: string | null
  metadata: Record<string, unknown>
  created_at: string
}

export interface MfaSetupResponse {
  provisioning_uri: string

}
