import { requestJson } from '../../../lib/api/client'
import {
  isUserRole,
  isUserSummary,
  type UserRole,
  type UserSummary,
} from '../../auth/services/auth'

export type ContractBucketFilter = 'DUE_SOON' | 'AWAITING_ME' | 'AT_RISK'
export type ContractBucket = ContractBucketFilter | 'EXPIRED' | null
export type ContractStatus =
  | 'DRAFT'
  | 'IN_REVIEW'
  | 'APPROVED'
  | 'SIGNED'
  | 'ACTIVE'
  | 'TERMINATED'
export type ContractType = 'SERVICES' | 'LICENCE' | 'SLA' | 'SUPPLY' | 'OTHER'

export interface ContractListItem {
  id: string
  contract_ref: string
  title: string
  supplier_name: string
  notice_deadline: string
  days_to_notice: number
  bucket: ContractBucket
  awaiting_me: boolean
  status: ContractStatus
}

export interface ContractListResponse {
  items: ContractListItem[]
  page: number
  size: number
  total: number
}

type ApprovalStatus = 'PENDING' | 'IN_REVIEW' | 'DONE' | 'RETURNED'
type VersionStatus = 'DRAFT' | 'APPROVED' | 'SUPERSEDED'

export interface ContractDetail extends ContractListItem {
  owner: UserSummary
  contract_type: ContractType
  start_date: string
  expiry_date: string
  notice_period_days: number
  is_expired: boolean
  next_action: {
    text: string | null
    owner: UserSummary | null
    due_date: string | null
  } | null
  current_version: {
    version_no: number
    version_status: VersionStatus
    file_name: string
  } | null
  current_version_is_approved: boolean
  approvals: {
    id: string
    approver_role: UserRole
    status: ApprovalStatus
    approver: UserSummary
  }[]
}

export interface ContractActivity {
  id: string
  label: string
  actor: UserSummary
  occurred_at: string
}

export interface WorkspaceSummary {
  as_of: string
  due_soon: number
  awaiting_me: number
  at_risk: number
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null
}

function isCount(value: unknown): value is number {
  return typeof value === 'number' && Number.isInteger(value) && value >= 0
}

function isDate(value: unknown): value is string {
  return typeof value === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(value)
}

function isContractStatus(value: unknown): value is ContractStatus {
  return (
    typeof value === 'string' &&
    ['DRAFT', 'IN_REVIEW', 'APPROVED', 'SIGNED', 'ACTIVE', 'TERMINATED'].includes(value)
  )
}

function isContractBucket(value: unknown): value is ContractBucket {
  return (
    value === null ||
    value === 'DUE_SOON' ||
    value === 'AT_RISK' ||
    value === 'EXPIRED'
  )
}

function isContractListItem(value: unknown): value is ContractListItem {
  return (
    isRecord(value) &&
    typeof value.id === 'string' &&
    typeof value.contract_ref === 'string' &&
    typeof value.title === 'string' &&
    typeof value.supplier_name === 'string' &&
    isDate(value.notice_deadline) &&
    typeof value.days_to_notice === 'number' &&
    Number.isInteger(value.days_to_notice) &&
    isContractBucket(value.bucket) &&
    typeof value.awaiting_me === 'boolean' &&
    isContractStatus(value.status)
  )
}

function isContractListResponse(value: unknown): value is ContractListResponse {
  return (
    isRecord(value) &&
    Array.isArray(value.items) &&
    value.items.every(isContractListItem) &&
    isCount(value.page) &&
    isCount(value.size) &&
    isCount(value.total)
  )
}

function isWorkspaceSummary(value: unknown): value is WorkspaceSummary {
  return (
    isRecord(value) &&
    typeof value.as_of === 'string' &&
    isCount(value.due_soon) &&
    isCount(value.awaiting_me) &&
    isCount(value.at_risk)
  )
}

function isApprovalStatus(value: unknown): value is ApprovalStatus {
  return (
    typeof value === 'string' &&
    ['PENDING', 'IN_REVIEW', 'DONE', 'RETURNED'].includes(value)
  )
}

function isVersionStatus(value: unknown): value is VersionStatus {
  return (
    typeof value === 'string' &&
    ['DRAFT', 'APPROVED', 'SUPERSEDED'].includes(value)
  )
}

function isContractDetail(value: unknown): value is ContractDetail {
  if (
    !isRecord(value) ||
    !isContractListItem(value) ||
    !isUserSummary(value.owner) ||
    !isContractType(value.contract_type) ||
    !isDate(value.start_date) ||
    !isDate(value.expiry_date) ||
    typeof value.notice_period_days !== 'number' ||
    typeof value.is_expired !== 'boolean' ||
    typeof value.current_version_is_approved !== 'boolean' ||
    !Array.isArray(value.approvals)
  ) {
    return false
  }

  function isContractType(value: unknown): value is ContractType {
    return (
      typeof value === 'string' &&
      ['SERVICES', 'LICENCE', 'SLA', 'SUPPLY', 'OTHER'].includes(value)
    )
  }

  const validNextAction =
    value.next_action === null ||
    (isRecord(value.next_action) &&
      (typeof value.next_action.text === 'string' ||
        value.next_action.text === null) &&
      (value.next_action.owner === null ||
        isUserSummary(value.next_action.owner)) &&
      (value.next_action.due_date === null ||
        isDate(value.next_action.due_date)))
  const validVersion =
    value.current_version === null ||
    (isRecord(value.current_version) &&
      typeof value.current_version.version_no === 'number' &&
      isVersionStatus(value.current_version.version_status) &&
      typeof value.current_version.file_name === 'string')
  const validApprovals = value.approvals.every(
    (approval) =>
      isRecord(approval) &&
      typeof approval.id === 'string' &&
      isUserRole(approval.approver_role) &&
      isApprovalStatus(approval.status) &&
      isUserSummary(approval.approver),
  )

  return validNextAction && validVersion && validApprovals
}

function isContractActivity(value: unknown): value is ContractActivity {
  return (
    isRecord(value) &&
    typeof value.id === 'string' &&
    typeof value.label === 'string' &&
    isUserSummary(value.actor) &&
    typeof value.occurred_at === 'string'
  )
}

export async function getWorkspaceSummary(
  accessToken: string,
  signal?: AbortSignal,
): Promise<WorkspaceSummary> {
  const payload = await requestJson('/workspace/summary', {
    headers: { Authorization: `Bearer ${accessToken}` },
    signal,
  })

  if (!isWorkspaceSummary(payload)) {
    throw new Error('The API returned an invalid workspace summary.')
  }

  return payload
}

export async function getContracts(
  accessToken: string,
  bucket: ContractBucketFilter | null,
  page: number,
  size: number,
  signal?: AbortSignal,
): Promise<ContractListResponse> {
  const params = new URLSearchParams({ page: String(page), size: String(size) })
  if (bucket !== null) {
    params.set('bucket', bucket)
  }
  const payload = await requestJson(`/contracts?${params}`, {
    headers: { Authorization: `Bearer ${accessToken}` },
    signal,
  })

  if (!isContractListResponse(payload)) {
    throw new Error('The API returned an invalid contracts response.')
  }

  return payload
}

export async function getContractDetail(
  accessToken: string,
  contractId: string,
  signal?: AbortSignal,
): Promise<ContractDetail> {
  const payload = await requestJson(
    `/contracts/${encodeURIComponent(contractId)}`,
    {
      headers: { Authorization: `Bearer ${accessToken}` },
      signal,
    },
  )

  if (!isContractDetail(payload)) {
    throw new Error('The API returned an invalid contract detail.')
  }

  return payload
}

export async function getContractActivity(
  accessToken: string,
  contractId: string,
  signal?: AbortSignal,
): Promise<ContractActivity[]> {
  const payload = await requestJson(
    `/contracts/${encodeURIComponent(contractId)}/activity?limit=10`,
    {
      headers: { Authorization: `Bearer ${accessToken}` },
      signal,
    },
  )

  if (!Array.isArray(payload) || !payload.every(isContractActivity)) {
    throw new Error('The API returned an invalid contract activity response.')
  }

  return payload
}
