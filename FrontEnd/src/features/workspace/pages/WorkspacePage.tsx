import { useEffect, useState } from 'react'
import { ApiError } from '../../../lib/api/client'
import type { UserRole, UserSummary } from '../../auth/services/auth'
import {
  getContractActivity,
  getContractDetail,
  getContracts,
  getWorkspaceSummary,
} from '../services/workspace'
import type {
  ContractActivity,
  ContractBucketFilter,
  ContractDetail,
  ContractListResponse,
  ContractStatus,
  ContractType,
  WorkspaceSummary,
} from '../services/workspace'
import './WorkspacePage.css'

interface WorkspacePageProps {
  accessToken: string
  user: UserSummary
  onUnauthorized: () => void
}

const CONTRACT_PAGE_SIZE = 25

const roleLabels: Record<UserRole, string> = {
  PROCUREMENT: 'Procurement',
  LEGAL: 'Legal',
  FINANCE: 'Finance',
  SECURITY: 'Security',
  BUSINESS_OWNER: 'Business owner',
  ADMIN: 'Admin',
}

const statusLabels: Record<ContractStatus, string> = {
  DRAFT: 'Draft',
  IN_REVIEW: 'In review',
  APPROVED: 'Approved',
  SIGNED: 'Signed',
  ACTIVE: 'Active',
  TERMINATED: 'Terminated',
}

const typeLabels: Record<ContractType, string> = {
  SERVICES: 'Services',
  LICENCE: 'Licence',
  SLA: 'SLA',
  SUPPLY: 'Supply',
  OTHER: 'Other',
}

const bucketLabels: Record<ContractBucketFilter, string> = {
  DUE_SOON: 'Due soon',
  AWAITING_ME: 'Awaiting me',
  AT_RISK: 'At risk',
}

const approvalLabels: Record<string, string> = {
  PENDING: 'Pending',
  IN_REVIEW: 'In review',
  DONE: 'Done',
  RETURNED: 'Returned',
}

function TestleafMark() {
  return (
    <div className="testleaf-mark" aria-label="Testleaf">
      <svg viewBox="0 0 42 58" aria-hidden="true">
        <path d="M21 3C10 16 7 28 11 42c2 6 6 10 10 13 4-3 8-7 10-13C35 28 32 16 21 3Z" />
        <path d="M21 13v37M13 25l8 7 8-7M12 35l9 7 9-7M14 44l7 6 7-6" />
      </svg>
      <span className="testleaf-wordmark">
        <strong>Testleaf</strong>
        <small>Always Ahead</small>
      </span>
    </div>
  )
}

function StatusTile({
  count,
  title,
  color,
  active,
  onClick,
}: {
  count: number | null
  title: string
  color: 'due' | 'awaiting' | 'risk'
  active: boolean
  onClick: () => void
}) {
  return (
    <button
      aria-pressed={active}
      className={`status-tile status-tile--${color}${active ? ' status-tile--active' : ''}`}
      onClick={onClick}
      type="button"
    >
      <span aria-live="polite" className="status-tile__count">
        {count === null ? '—' : count.toLocaleString()}
      </span>
      <span className="status-tile__title">{title}</span>
    </button>
  )
}

function formatDate(value: string) {
  const date = new Date(`${value.slice(0, 10)}T00:00:00`)
  if (Number.isNaN(date.getTime())) {
    return value
  }
  return new Intl.DateTimeFormat('en-GB', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
  }).format(date)
}

function formatDateTime(value: string) {
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) {
    return value
  }
  return new Intl.DateTimeFormat('en-GB', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
  }).format(date)
}

function formatDaysToNotice(days: number) {
  if (days < 0) {
    return `${Math.abs(days)} days overdue`
  }
  if (days === 0) {
    return 'Due today'
  }
  return `${days} days`
}

function getContractDotColor(contract: ContractListResponse['items'][number]) {
  if (contract.bucket === 'AT_RISK') {
    return 'risk'
  }
  if (contract.bucket === 'DUE_SOON') {
    return 'amber'
  }
  if (contract.bucket === 'EXPIRED') {
    return 'muted'
  }
  return contract.awaiting_me ? 'blue' : 'green'
}

function getApprovalDotColor(status: ContractDetail['approvals'][number]['status']) {
  if (status === 'DONE') {
    return 'green'
  }
  if (status === 'IN_REVIEW') {
    return 'amber'
  }
  if (status === 'RETURNED') {
    return 'returned'
  }
  return 'muted'
}

function errorText(error: unknown, fallback: string) {
  return error instanceof Error ? error.message : fallback
}

function WorkspacePage({
  accessToken,
  user,
  onUnauthorized,
}: WorkspacePageProps) {
  const [summary, setSummary] = useState<WorkspaceSummary | null>(null)
  const [summaryError, setSummaryError] = useState<string | null>(null)
  const [summaryRetry, setSummaryRetry] = useState(0)
  const [summaryLoading, setSummaryLoading] = useState(true)

  const [bucketFilter, setBucketFilter] = useState<ContractBucketFilter | null>(null)
  const [contractPage, setContractPage] = useState(1)
  const [contractList, setContractList] = useState<ContractListResponse | null>(null)
  const [contractsError, setContractsError] = useState<string | null>(null)
  const [contractsRetry, setContractsRetry] = useState(0)
  const [contractsLoading, setContractsLoading] = useState(true)

  const [selectedContractId, setSelectedContractId] = useState<string | null>(null)
  const [contractDetail, setContractDetail] = useState<ContractDetail | null>(null)
  const [detailError, setDetailError] = useState<string | null>(null)
  const [detailRetry, setDetailRetry] = useState(0)
  const [detailLoading, setDetailLoading] = useState(false)
  const [contractActivity, setContractActivity] = useState<ContractActivity[]>([])
  const [activityError, setActivityError] = useState<string | null>(null)
  const [activityRetry, setActivityRetry] = useState(0)
  const [activityLoading, setActivityLoading] = useState(false)

  function retrySummary() {
    setSummaryLoading(true)
    setSummary(null)
    setSummaryError(null)
    setSummaryRetry((current) => current + 1)
  }

  function resetContractSelection() {
    setSelectedContractId(null)
    setContractDetail(null)
    setDetailError(null)
    setDetailLoading(false)
    setContractActivity([])
    setActivityError(null)
    setActivityLoading(false)
  }

  function toggleBucket(bucket: ContractBucketFilter) {
    setBucketFilter((current) => (current === bucket ? null : bucket))
    setContractPage(1)
    setContractList(null)
    setContractsError(null)
    setContractsLoading(true)
    resetContractSelection()
  }

  function changePage(page: number) {
    setContractPage(page)
    setContractList(null)
    setContractsError(null)
    setContractsLoading(true)
    resetContractSelection()
  }

  function retryContracts() {
    setContractList(null)
    setContractsError(null)
    setContractsLoading(true)
    resetContractSelection()
    setContractsRetry((current) => current + 1)
  }

  function selectContract(contractId: string) {
    setSelectedContractId(contractId)
    setContractDetail(null)
    setDetailError(null)
    setDetailLoading(true)
    setContractActivity([])
    setActivityError(null)
    setActivityLoading(true)
  }

  function retrySelectedContract() {
    setContractDetail(null)
    setDetailError(null)
    setDetailLoading(true)
    setContractActivity([])
    setActivityError(null)
    setActivityLoading(true)
    setDetailRetry((current) => current + 1)
    setActivityRetry((current) => current + 1)
  }

  function retryActivity() {
    setContractActivity([])
    setActivityError(null)
    setActivityLoading(true)
    setActivityRetry((current) => current + 1)
  }

  useEffect(() => {
    const controller = new AbortController()
    let active = true

    getWorkspaceSummary(accessToken, controller.signal)
      .then((result) => {
        if (active) {
          setSummary(result)
          setSummaryError(null)
        }
      })
      .catch((error: unknown) => {
        if (!active) {
          return
        }
        if (error instanceof ApiError && error.status === 401) {
          onUnauthorized()
          return
        }
        setSummaryError(errorText(error, 'The current counts could not be loaded.'))
      })
      .finally(() => {
        if (active) {
          setSummaryLoading(false)
        }
      })

    return () => {
      active = false
      controller.abort()
    }
  }, [accessToken, onUnauthorized, summaryRetry])

  useEffect(() => {
    const controller = new AbortController()
    let active = true

    getContracts(
      accessToken,
      bucketFilter,
      contractPage,
      CONTRACT_PAGE_SIZE,
      controller.signal,
    )
      .then((result) => {
        if (!active) {
          return
        }
        setContractList(result)
        setContractsError(null)
        const firstContract = result.items[0] ?? null
        setSelectedContractId(firstContract?.id ?? null)
        setContractDetail(null)
        setDetailError(null)
        setDetailLoading(firstContract !== null)
        setContractActivity([])
        setActivityError(null)
        setActivityLoading(firstContract !== null)
      })
      .catch((error: unknown) => {
        if (!active) {
          return
        }
        if (error instanceof ApiError && error.status === 401) {
          onUnauthorized()
          return
        }
        setContractsError(errorText(error, 'Contracts could not be loaded.'))
        setSelectedContractId(null)
        setDetailLoading(false)
        setActivityLoading(false)
      })
      .finally(() => {
        if (active) {
          setContractsLoading(false)
        }
      })

    return () => {
      active = false
      controller.abort()
    }
  }, [accessToken, bucketFilter, contractPage, contractsRetry, onUnauthorized])

  useEffect(() => {
    if (selectedContractId === null) {
      return
    }

    const controller = new AbortController()
    let active = true

    getContractDetail(accessToken, selectedContractId, controller.signal)
      .then((result) => {
        if (active) {
          setContractDetail(result)
          setDetailError(null)
        }
      })
      .catch((error: unknown) => {
        if (!active) {
          return
        }
        if (error instanceof ApiError && error.status === 401) {
          onUnauthorized()
          return
        }
        setDetailError(errorText(error, 'Contract details could not be loaded.'))
      })
      .finally(() => {
        if (active) {
          setDetailLoading(false)
        }
      })

    return () => {
      active = false
      controller.abort()
    }
  }, [accessToken, detailRetry, onUnauthorized, selectedContractId])

  useEffect(() => {
    if (selectedContractId === null) {
      return
    }

    const controller = new AbortController()
    let active = true

    getContractActivity(accessToken, selectedContractId, controller.signal)
      .then((result) => {
        if (active) {
          setContractActivity(result)
          setActivityError(null)
        }
      })
      .catch((error: unknown) => {
        if (!active) {
          return
        }
        if (error instanceof ApiError && error.status === 401) {
          onUnauthorized()
          return
        }
        setActivityError(errorText(error, 'Contract activity could not be loaded.'))
      })
      .finally(() => {
        if (active) {
          setActivityLoading(false)
        }
      })

    return () => {
      active = false
      controller.abort()
    }
  }, [accessToken, activityRetry, onUnauthorized, selectedContractId])

  const totalPages = contractList
    ? Math.max(1, Math.ceil(contractList.total / contractList.size))
    : 1

  return (
    <div className="design-page">
      <div className="slide-heading">
        <h1>One trusted contract workspace.</h1>
        <TestleafMark />
      </div>

      <main className="workspace-frame">
        <header className="workspace-header">
          <div className="product-brand">
            <span className="product-brand__star" aria-hidden="true">
              ✦
            </span>
            <span>Northstar Contracts</span>
          </div>
          <label className="workspace-search">
            <span aria-hidden="true">⌕</span>
            <input
              aria-label="Search contracts, suppliers, clauses"
              placeholder="Search contracts, suppliers, clauses"
              readOnly
            />
          </label>
          <div className="signed-in">Signed in: {roleLabels[user.role]}</div>
        </header>

        <div className="workspace-content">
          <section
            aria-busy={summaryLoading}
            className="status-tiles"
            aria-label="Contract status summary"
          >
            <StatusTile
              active={bucketFilter === 'DUE_SOON'}
              color="due"
              count={summary?.due_soon ?? null}
              onClick={() => toggleBucket('DUE_SOON')}
              title="Due soon"
            />
            <StatusTile
              active={bucketFilter === 'AWAITING_ME'}
              color="awaiting"
              count={summary?.awaiting_me ?? null}
              onClick={() => toggleBucket('AWAITING_ME')}
              title="Awaiting me"
            />
            <StatusTile
              active={bucketFilter === 'AT_RISK'}
              color="risk"
              count={summary?.at_risk ?? null}
              onClick={() => toggleBucket('AT_RISK')}
              title="At risk"
            />
          </section>
          {summaryError && (
            <div className="summary-error" role="alert">
              <span>Counts could not be loaded: {summaryError}</span>
              <button onClick={retrySummary} type="button">
                Retry
              </button>
            </div>
          )}

          <div className="workspace-columns">
            <section className="workspace-panel contracts-panel" aria-labelledby="contracts-title">
              <div className="contracts-panel-heading">
                <h2 className="panel-title" id="contracts-title">
                  CONTRACTS
                </h2>
                <span>
                  {contractList
                    ? `${contractList.total} · ${bucketFilter ? bucketLabels[bucketFilter] : 'All'}`
                    : bucketFilter
                      ? bucketLabels[bucketFilter]
                      : 'All'}
                </span>
              </div>

              <div aria-busy={contractsLoading} className="contract-rows">
                {contractsLoading && (
                  <p className="panel-message" role="status">
                    Loading contracts…
                  </p>
                )}
                {contractsError && (
                  <div className="panel-error" role="alert">
                    <span>{contractsError}</span>
                    <button onClick={retryContracts} type="button">
                      Retry
                    </button>
                  </div>
                )}
                {!contractsLoading &&
                  !contractsError &&
                  contractList?.items.map((contract) => (
                    <button
                      aria-pressed={selectedContractId === contract.id}
                      className={`contract-row${selectedContractId === contract.id ? ' contract-row--selected' : ''}`}
                      key={contract.id}
                      onClick={() => selectContract(contract.id)}
                      type="button"
                    >
                      <span
                        className={`contract-dot contract-dot--${getContractDotColor(contract)}`}
                        aria-hidden="true"
                      />
                      <span className="contract-copy">
                        <strong>{contract.supplier_name}</strong>
                        <span>{contract.title}</span>
                        <small>
                          {contract.contract_ref} · {formatDate(contract.notice_deadline)} ·{' '}
                          {formatDaysToNotice(contract.days_to_notice)}
                        </small>
                      </span>
                      {contract.awaiting_me && (
                        <span className="awaiting-indicator">Awaiting me</span>
                      )}
                    </button>
                  ))}
                {!contractsLoading &&
                  !contractsError &&
                  contractList?.items.length === 0 && (
                    <p className="panel-message">
                      No {bucketFilter ? bucketLabels[bucketFilter].toLowerCase() : ''} contracts
                      found.
                    </p>
                  )}
              </div>

              {contractList && contractList.total > contractList.size && (
                <nav aria-label="Contract list pages" className="contract-pagination">
                  <button
                    disabled={contractPage <= 1}
                    onClick={() => changePage(contractPage - 1)}
                    type="button"
                  >
                    Previous
                  </button>
                  <span>
                    {contractPage} / {totalPages}
                  </span>
                  <button
                    disabled={contractPage >= totalPages}
                    onClick={() => changePage(contractPage + 1)}
                    type="button"
                  >
                    Next
                  </button>
                </nav>
              )}
              <div className="visibility-note">Only authorized contracts are visible</div>
            </section>

            <section className="workspace-panel detail-panel" aria-labelledby="contract-title">
              {detailLoading && (
                <p className="panel-message" role="status">
                  Loading contract…
                </p>
              )}
              {detailError && (
                <div className="panel-error" role="alert">
                  <span>{detailError}</span>
                  <button onClick={retrySelectedContract} type="button">
                    Retry
                  </button>
                </div>
              )}
              {!detailLoading && !detailError && !contractDetail && (
                <p className="panel-message">
                  {contractList?.total === 0
                    ? 'There are no contracts in this view.'
                    : 'Select a contract to see its details.'}
                </p>
              )}
              {contractDetail && (
                <>
                  <div className="detail-heading">
                    <div>
                      <h2 id="contract-title">
                        {contractDetail.supplier_name}&nbsp; | &nbsp;{contractDetail.title}
                      </h2>
                      <div className="contract-reference">
                        {contractDetail.contract_ref} · {typeLabels[contractDetail.contract_type]}
                      </div>
                    </div>
                  </div>

                  <div className="contract-fields">
                    <div className="contract-field">
                      <span className="field-label">Owner</span>
                      <strong>{contractDetail.owner.full_name}</strong>
                      <span className="field-secondary">
                        {contractDetail.owner.department ?? ''}
                      </span>
                    </div>
                    <div className="contract-field">
                      <span className="field-label">Expiry</span>
                      <strong>{formatDate(contractDetail.expiry_date)}</strong>
                    </div>
                    <div className="contract-field">
                      <span className="field-label">Notice deadline</span>
                      <strong>{formatDate(contractDetail.notice_deadline)}</strong>
                      <span className="field-secondary">
                        {formatDaysToNotice(contractDetail.days_to_notice)} ·{' '}
                        {contractDetail.notice_period_days}-day notice period
                      </span>
                    </div>
                    <div className="contract-field">
                      <span className="field-label">Status</span>
                      <strong className="status-review">
                        {statusLabels[contractDetail.status]}
                      </strong>
                    </div>
                  </div>

                  <div className="next-action">
                    <div>
                      <span className="next-action-label">NEXT ACTION</span>
                      <strong>{contractDetail.next_action?.text ?? 'Not set'}</strong>
                      {contractDetail.next_action && (
                        <span className="field-secondary">
                          {contractDetail.next_action.owner?.full_name ?? ''}
                          {contractDetail.next_action.due_date
                            ? ` · due ${formatDate(contractDetail.next_action.due_date)}`
                            : ''}
                        </span>
                      )}
                    </div>
                  </div>

                  <div className="detail-actions">
                    <button className="action-button action-button--primary" type="button">
                      Review contract
                    </button>
                    <button className="action-button action-button--outline" type="button">
                      View source
                    </button>
                  </div>
                </>
              )}
            </section>

            <aside className="workspace-panel activity-panel" aria-label="Approvals and activity">
              <div
                className={`approved-version${contractDetail?.current_version_is_approved ? '' : ' approved-version--none'}`}
              >
                {contractDetail?.current_version
                  ? `v${contractDetail.current_version.version_no} · ${
                      contractDetail.current_version_is_approved
                        ? 'Approved version'
                        : contractDetail.current_version.version_status.toLowerCase()
                    }`
                  : 'No document version'}
              </div>

              <section className="side-section" aria-labelledby="approvals-title">
                <h2 className="panel-title" id="approvals-title">
                  APPROVALS
                </h2>
                {detailLoading && <p className="panel-message">Loading approvals…</p>}
                {!detailLoading && contractDetail && contractDetail.approvals.length === 0 && (
                  <p className="panel-message">No approvers assigned.</p>
                )}
                {!detailLoading && contractDetail && contractDetail.approvals.length > 0 && (
                  <ul className="approval-list">
                    {contractDetail.approvals.map((approval) => (
                      <li className="approval-row" key={approval.id}>
                        <span
                          className={`approval-dot approval-dot--${getApprovalDotColor(approval.status)}`}
                          aria-hidden="true"
                        />
                        <span>{roleLabels[approval.approver_role]}</span>
                        <span className="approval-status">
                          {approvalLabels[approval.status]}
                        </span>
                      </li>
                    ))}
                  </ul>
                )}
              </section>

              <section className="side-section activity-section" aria-labelledby="activity-title">
                <h2 className="panel-title" id="activity-title">
                  ACTIVITY
                </h2>
                {activityLoading && <p className="panel-message">Loading activity…</p>}
                {activityError && (
                  <div className="panel-error" role="alert">
                    <span>{activityError}</span>
                    <button onClick={retryActivity} type="button">
                      Retry
                    </button>
                  </div>
                )}
                {!activityLoading && !activityError && contractActivity.length === 0 && (
                  <p className="panel-message">No activity recorded.</p>
                )}
                {!activityLoading && !activityError && contractActivity.length > 0 && (
                  <ul className="activity-list">
                    {contractActivity.map((event) => (
                      <li className="activity-item" key={event.id}>
                        <span>{event.label}</span>
                        <small>
                          {event.actor.full_name} · {formatDateTime(event.occurred_at)}
                        </small>
                      </li>
                    ))}
                  </ul>
                )}
              </section>
            </aside>
          </div>
        </div>
      </main>


    </div>
  )
}

export default WorkspacePage
