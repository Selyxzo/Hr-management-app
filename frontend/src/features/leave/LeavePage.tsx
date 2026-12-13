import { useState } from 'react';
import type { FormEvent } from 'react';
import { CalendarPlus, CalendarX } from 'lucide-react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { collection, request, ApiError } from '../../lib/api/client';
import type { Collection, LeaveBalance, LeaveRequest, LeaveType, Link } from '../../lib/api/types';
import { useAuth } from '../auth/store';
import { Button, DetailDrawer, Empty, Loading, PageHeader, Panel, Problem, StatusBadge } from '../../components/ui';
import { ViewPersonProfileButton } from '../../components/PersonProfile';
import { RelatedMessages } from '../../components/RelatedMessages';
import { useTranslation } from 'react-i18next';

async function loadLeaveBalances(employeeId: number, year: number) {
  let next: string | null = `/api/leave/balances/?year=${year}&employee=${employeeId}&page_size=100`;
  const balances: LeaveBalance[] = [];
  while (next) {
    const page: Collection<LeaveBalance> = await request<Collection<LeaveBalance>>(next);
    balances.push(...(page.results || page.items || []));
    next = page.next || null;
  }
  return balances;
}

export function LeavePage() {
  const { t } = useTranslation();
  const user = useAuth((state) => state.user);
  const hr = user?.role === 'HR_MANAGER';
  const manager = user?.role === 'MANAGER';
  const qc = useQueryClient();
  const currentYear = new Date().getFullYear();
  const [open, setOpen] = useState(false);
  const [error, setError] = useState('');
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [showArchived, setShowArchived] = useState(false);
  const [typeFilter, setTypeFilter] = useState('');
  const [startDateFilter, setStartDateFilter] = useState('');
  const [endDateFilter, setEndDateFilter] = useState('');
  const [page, setPage] = useState(1);
  const pageSize = 12;
  const [selected, setSelected] = useState<LeaveRequest | null>(null);
  const [comment, setComment] = useState('');
  const filterParams = new URLSearchParams({
    page: String(page),
    page_size: String(pageSize),
  });
  if (search) filterParams.set('search', search);
  if (statusFilter) filterParams.set('status', statusFilter);
  if (hr) filterParams.set('archived', showArchived ? 'true' : 'false');
  if (typeFilter) filterParams.set('leave_type', typeFilter);
  if (startDateFilter) filterParams.set('start_date', startDateFilter);
  if (endDateFilter) filterParams.set('end_date', endDateFilter);
  const requests = useQuery({
    queryKey: ['leave', page, search, statusFilter, showArchived, typeFilter, startDateFilter, endDateFilter],
    queryFn: () =>
      request<Collection<LeaveRequest>>(
        `/api/leave/requests/?${filterParams.toString()}`,
      ),
  });
  const showAnnualBalance = selected?.leave_type_name.trim().toLocaleLowerCase() === 'annual leave';
  const types = useQuery({
    queryKey: ['leave-types'],
    queryFn: () => collection<LeaveType>('/api/leave/types/'),
  });
  const balances = useQuery({
    queryKey: ['leave-balances', selected?.employee_id, currentYear],
    queryFn: () => {
      if (!selected || !showAnnualBalance) {
        throw new Error('Select an annual leave request to load its balance.');
      }
      return loadLeaveBalances(selected.employee_id, currentYear);
    },
    enabled: Boolean(selected && showAnnualBalance),
  });
  const create = useMutation({
    mutationFn: (body: object) =>
      request('/api/leave/requests/', { method: 'POST', body: JSON.stringify(body) }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['leave'] });
      qc.invalidateQueries({ queryKey: ['leave-balances'] });
      setOpen(false);
    },
  });
  const action = useMutation({
    mutationFn: ({ link, comment }: { link: Link; comment: string }) =>
      request<LeaveRequest>(link, { method: link.method || 'POST', body: JSON.stringify({ comments: comment }) }),
    onSuccess: (updated) => {
      qc.invalidateQueries({ queryKey: ['leave'] });
      qc.invalidateQueries({ queryKey: ['leave-balances'] });
      setSelected((current) => current?.id === updated.id ? updated : current);
    },
  });
  const deleteRequest = useMutation({
    mutationFn: (link: Link) =>
      request(link, { method: 'DELETE' }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['leave'] });
      setSelected(null);
    },
  });
  const updateRequest = useMutation({
    mutationFn: (data: object) =>
      request<LeaveRequest>(
        selected?._links?.edit?.href || `/api/leave/requests/${selected?.id}/`,
        { method: 'PATCH', body: JSON.stringify(data) },
      ),
    onSuccess: (updated) => {
      qc.invalidateQueries({ queryKey: ['leave'] });
      qc.invalidateQueries({ queryKey: ['leave-balances'] });
      setSelected(updated);
    },
  });

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError('');
    const form = new FormData(event.currentTarget);
    create.mutate({
      leave_type: form.get('leave_type'),
      start_date: form.get('start_date'),
      end_date: form.get('end_date'),
      reason: form.get('reason'),
    }, {
      onError: (err) =>
        setError(
          err instanceof ApiError
            ? (err.problem.errors || [])
                .map((item) => `${item.pointer || ''} ${item.detail || ''}`)
                .join(' · ') || err.problem.detail || 'Unable to submit request.'
            : t('unableSubmitRequest'),
        ),
    });
  }

  const rows = requests.data?.results || [];
  const selectedAnnualBalance = balances.data?.find(
    (balance) =>
      balance.employee === selected?.employee_id &&
      balance.leave_type_name.trim().toLocaleLowerCase() === 'annual leave',
  );
  const totalPages = Math.max(1, Math.ceil((requests.data?.count || 0) / pageSize));

  return (
    <>
      <PageHeader
        eyebrow={t('timeAway')}
        title={t('leave')}
        description={hr ? t('leaveReviewDescription') : t('leavePageDescription')}
        action={!hr && <Button onClick={() => setOpen(true)}><CalendarPlus size={16} /> {t('newRequest')}</Button>}
      />
      <Panel>
        <div className="toolbar">
          <div className="panel-title">
            <h2>{hr || manager ? t('requestsToReview') : t('myRequests')}</h2>
            <span className="count-pill">{requests.data?.count ?? rows.length}</span>
          </div>
        </div>
        <div className="section-filters leave-filters">
          <label className="filter-box">
            <span className="sr-only">{t('searchLeave')}</span>
            <input
              placeholder={t('searchLeave')}
              value={search}
              onChange={(event) => {
                setSearch(event.target.value);
                setPage(1);
              }}
            />
          </label>
          <select
            className="inbox-classification-filter"
            aria-label={t('filterByStatus')}
            value={statusFilter}
            onChange={(event) => {
              setStatusFilter(event.target.value);
              setPage(1);
            }}
          >
            <option value="">{t('allStatuses')}</option>
            {['PENDING', 'APPROVED', 'REJECTED', 'CANCELLED'].map((status) => (
              <option key={status} value={status}>{t(status.toLowerCase())}</option>
            ))}
          </select>
          {hr && (
            <select
              className="inbox-classification-filter"
              aria-label={t('archiveFilter')}
              value={showArchived ? 'true' : 'false'}
              onChange={(event) => {
                setShowArchived(event.target.value === 'true');
                setPage(1);
                setSelected(null);
              }}
            >
              <option value="false">{t('activeLeaveRequests')}</option>
              <option value="true">{t('archivedRequests')}</option>
            </select>
          )}
          <select
            className="inbox-classification-filter"
            aria-label={t('filterByLeaveType')}
            value={typeFilter}
            onChange={(event) => {
              setTypeFilter(event.target.value);
              setPage(1);
            }}
          >
            <option value="">{t('allLeaveTypes')}</option>
            {(types.data || []).map((type) => (
              <option key={type.id} value={type.id}>{type.name}</option>
            ))}
          </select>
          <label className="date-filter">
            <span>{t('fromDate')}</span>
            <input
              aria-label={t('fromDate')}
              type="date"
              value={startDateFilter}
              onChange={(event) => {
                setStartDateFilter(event.target.value);
                setPage(1);
              }}
            />
          </label>
          <label className="date-filter">
            <span>{t('throughDate')}</span>
            <input
              aria-label={t('throughDate')}
              type="date"
              value={endDateFilter}
              onChange={(event) => {
                setEndDateFilter(event.target.value);
                setPage(1);
              }}
            />
          </label>
        </div>

        {requests.isLoading ? (
          <Loading />
        ) : requests.isError ? (
          <Problem error={requests.error} onRetry={() => requests.refetch()} />
        ) : rows.length === 0 ? (
          <Empty
            icon={<CalendarX size={20} />}
            title={hr || manager ? t('noLeaveRequestsToReview') : t('noLeaveRequests')}
            description={hr || manager ? t('leaveRequestsWillAppear') : t('submitLeaveDescription')}
            action={!hr && !manager && <Button onClick={() => setOpen(true)}>{t('newRequest')}</Button>}
          />
        ) : (
          <div className="request-card-grid section-card-grid">
            {rows.map((requestRow) => (
              <article
                className="request-card service-row clickable-card"
                key={requestRow.id}
                onClick={() => {
                  setSelected(requestRow);
                  setComment('');
                }}
              >
                <div className="horizontal-card-person">
                  <span className="eyebrow">{t('leaveRequest').toUpperCase()}</span>
                  <h3>{requestRow.employee_name}</h3>
                </div>
                <div className="horizontal-card-field">
                  <span>{t('leaveType')}</span>
                  <strong>{requestRow.leave_type_name}</strong>
                </div>
                <div className="horizontal-card-field">
                  <span>{t('dates')}</span>
                  <strong>{requestRow.start_date} — {requestRow.end_date}</strong>
                </div>
                <div className="horizontal-card-field">
                  <span>{t('duration')}</span>
                  <strong>{requestRow.total_days} {t('days')}</strong>
                </div>
                <StatusBadge value={requestRow.status} />
                {(hr || manager) && requestRow.status === 'PENDING' && (
                  <div className="request-card-actions">
                    {requestRow._links?.approve && (
                      <Button
                        disabled={action.isPending}
                        onClick={(event) => {
                          event.stopPropagation();
                          action.mutate({ link: requestRow._links!.approve, comment: '' });
                        }}
                      >
                        {t('approve')}
                      </Button>
                    )}
                    {requestRow._links?.reject && (
                      <Button
                        variant="secondary"
                        disabled={action.isPending}
                        onClick={(event) => {
                          event.stopPropagation();
                          action.mutate({ link: requestRow._links!.reject, comment: '' });
                        }}
                      >
                        {t('reject')}
                      </Button>
                    )}
                  </div>
                )}
              </article>
            ))}
          </div>
        )}
        {action.isError && <Problem error={action.error} />}
        {!requests.isLoading && !requests.isError && (requests.data?.count || 0) > pageSize && (
          <nav className="pagination" aria-label={t('leaveRequest')}>
            <Button variant="secondary" disabled={!requests.data?.previous || requests.isFetching} onClick={() => setPage((current) => Math.max(1, current - 1))}>{t('previous')}</Button>
            <span>{t('page')} {page} {t('of')} {totalPages}</span>
            <Button variant="secondary" disabled={!requests.data?.next || requests.isFetching} onClick={() => setPage((current) => current + 1)}>{t('next')}</Button>
          </nav>
        )}
      </Panel>

      <DetailDrawer
        open={!!selected}
        title={selected?.employee_name || 'Leave request'}
        eyebrow={t('leaveRequestDetails')}
        onClose={() => setSelected(null)}
      >
        {selected && (
          <>
            <div className="drawer-summary">
              <div className="drawer-summary-item drawer-status-item"><span>{t('status')}</span><strong><StatusBadge value={selected.status} /></strong></div>
              <div className="drawer-summary-item"><span>{t('leaveType')}</span><strong>{selected.leave_type_name}</strong></div>
              <div className="drawer-summary-item">
                <span>{t('dates')}</span>
                <strong>{selected.start_date} — {selected.end_date}</strong>
              </div>
              <div className="drawer-summary-item">
                <span>{t('duration')}</span>
                <strong>{t('weekdayCount', { count: selected.total_days })}</strong>
              </div>
            </div>
            {selected.is_archived && (
              <p className="muted">{t('archivedLeaveRecord')}</p>
            )}
            {showAnnualBalance && (
              <div className="drawer-section drawer-section-balance">
                <span>{t('annualLeaveBalances')} · {currentYear}</span>
                {balances.isLoading ? (
                  <Loading />
                ) : balances.isError ? (
                  <Problem error={balances.error} onRetry={() => balances.refetch()} />
                ) : selectedAnnualBalance ? (
                  <div className="drawer-summary">
                    <div className="drawer-summary-item leave-balance-allocated">
                      <span>{t('allocatedDays')}</span>
                      <strong>{selectedAnnualBalance.allocated_days} {t('days')}</strong>
                    </div>
                    <div className="drawer-summary-item leave-balance-used">
                      <span>{t('usedDays')}</span>
                      <strong>{selectedAnnualBalance.used_days} {t('days')}</strong>
                    </div>
                    <div className="drawer-summary-item leave-balance-available">
                      <span>{t('availableDays')}</span>
                      <strong>{selectedAnnualBalance.available_days} {t('days')}</strong>
                    </div>
                  </div>
                ) : (
                  <p>{t('leaveBalanceWillAppear')}</p>
                )}
                {selected._links?.edit && (
                  <form
                    className="drawer-section drawer-form"
                    onSubmit={(event) => {
                      event.preventDefault();
                      const form = new FormData(event.currentTarget);
                      updateRequest.mutate({
                        leave_type: form.get('leave_type'),
                        start_date: form.get('start_date'),
                        end_date: form.get('end_date'),
                        reason: form.get('reason') || '',
                      });
                    }}
                  >
                    <span>{t('editPendingRequest')}</span>
                    <label>{t('leaveType')}
                      <select name="leave_type" defaultValue={selected.leave_type} required>
                        {(types.data || []).map((type) => (
                          <option key={type.id} value={type.id}>{type.name}</option>
                        ))}
                      </select>
                    </label>
                    <div className="form-row">
                      <label>{t('startDate')}<input name="start_date" type="date" required defaultValue={selected.start_date} /></label>
                      <label>{t('endDate')}<input name="end_date" type="date" required defaultValue={selected.end_date} /></label>
                    </div>
                    <label>{t('reason')}<textarea name="reason" rows={2} defaultValue={selected.reason || ''} /></label>
                    <Button type="submit" disabled={updateRequest.isPending}>
                      {updateRequest.isPending ? t('saving') : t('save')}
                    </Button>
                  </form>
                )}
              </div>
            )}
            {(hr || manager) && selected.status === 'PENDING' && (
              <div className="drawer-section">
                <span>{t('decisionComment')}</span>
                <textarea
                  className="drawer-comment"
                  rows={3}
                  value={comment}
                  onChange={(event) => setComment(event.target.value)}
                  placeholder={t('optionalComment')}
                />
                <div className="drawer-actions">
                  {selected._links?.approve && (
                    <Button
                      disabled={action.isPending}
                      onClick={() => action.mutate({ link: selected._links!.approve, comment })}
                    >
                      {t('approve')}
                    </Button>
                  )}
                  {selected._links?.reject && (
                    <Button
                      variant="danger"
                      disabled={action.isPending}
                      onClick={() => action.mutate({ link: selected._links!.reject, comment })}
                    >
                      {t('reject')}
                    </Button>
                  )}
                </div>
              </div>
            )}
            {selected.status === 'APPROVED' && selected._links?.cancel && hr && (
              <div className="drawer-actions">
                <Button
                  variant="danger"
                  disabled={action.isPending}
                  onClick={() => {
                    if (confirm(`Cancel approved leave for ${selected.employee_name}?`)) {
                      action.mutate({ link: selected._links!.cancel, comment });
                    }
                  }}
                >
                  {t('cancel')}
                </Button>
              </div>
            )}
            {hr && selected._links?.archive && (
              <div className="drawer-actions">
                <Button
                  variant="secondary"
                  disabled={action.isPending}
                  onClick={() => {
                    if (confirm(t('confirmArchiveLeaveRequest'))) {
                      action.mutate({ link: selected._links!.archive, comment });
                    }
                  }}
                >
                  {t('archive')}
                </Button>
              </div>
            )}
            {hr && selected._links?.restore && (
              <div className="drawer-actions">
                <Button
                  variant="secondary"
                  disabled={action.isPending}
                  onClick={() => action.mutate({ link: selected._links!.restore, comment })}
                >
                  {t('restore')}
                </Button>
              </div>
            )}
            {hr && selected.status === 'PENDING' && (
              <div className="drawer-actions">
                <Button
                  variant="danger"
                  disabled={deleteRequest.isPending}
                  onClick={() => {
                    if (confirm(`Permanently delete this pending leave request?`)) {
                      deleteRequest.mutate({ href: `/api/leave/requests/${selected.id}/`, method: 'DELETE' });
                    }
                  }}
                >
                  {t('delete')}
                </Button>
              </div>
            )}
            {hr && (
              <div className="drawer-actions">
                <ViewPersonProfileButton person={{ type: 'employee', id: selected.employee_id }} />
              </div>
            )}
            {hr && (
              <RelatedMessages
                filter={{
                  type: 'workflow',
                  workflowType: 'LEAVE_REQUEST',
                  id: selected.id,
                }}
              />
            )}
            {deleteRequest.isError && <Problem error={deleteRequest.error} />}
            {updateRequest.isError && <Problem error={updateRequest.error} />}
          </>
        )}
      </DetailDrawer>

      {open && (
        <div className="modal-backdrop" role="presentation" onMouseDown={(event) => {
          if (event.target === event.currentTarget) setOpen(false);
        }}>
          <form className="modal" onSubmit={submit}>
            <div className="panel-heading">
                <div><span className="eyebrow">{t('timeAway')}</span><h2>{t('newRequest')}</h2></div>
              <button type="button" className="icon-button" onClick={() => setOpen(false)} aria-label={t('close')}>×</button>
            </div>
            <label>{t('leaveType')}
              <select name="leave_type" required defaultValue="">
                <option value="" disabled>{t('new') === 'Nou' ? 'Selectează un tip de concediu' : 'Select a leave type'}</option>
                {(types.data || []).map((item) => <option value={item.id} key={item.id}>{item.name}</option>)}
              </select>
            </label>
            <div className="form-row">
              <label>{t('startDate')}<input type="date" name="start_date" required /></label>
              <label>{t('endDate')}<input type="date" name="end_date" required /></label>
            </div>
            <label>{t('reason')}<textarea name="reason" rows={3} placeholder={t('optionalComment')} /></label>
            {error && <div className="inline-error" role="alert">{error}</div>}
            <div className="modal-actions">
              <Button type="button" variant="secondary" onClick={() => setOpen(false)}>{t('cancel')}</Button>
              <Button type="submit" disabled={create.isPending}>{create.isPending ? t('sending') : t('submitRequest')}</Button>
            </div>
          </form>
        </div>
      )}
    </>
  );
}
