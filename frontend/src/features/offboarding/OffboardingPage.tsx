import { useState } from 'react';
import type { FormEvent } from 'react';
import { Search, UserRoundMinus, UserRoundX } from 'lucide-react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { collection, request } from '../../lib/api/client';
import type { Collection, Employee, OffboardingProcess, OffboardingTask, Link } from '../../lib/api/types';
import { Button, DetailDrawer, Empty, Loading, PageHeader, Panel, Problem, StatusBadge } from '../../components/ui';
import { ViewPersonProfileButton } from '../../components/PersonProfile';
import { RelatedMessages } from '../../components/RelatedMessages';
import { useTranslation } from 'react-i18next';

export function OffboardingPage() {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const [expanded, setExpanded] = useState<string | null>(null);
  const [selected, setSelected] = useState<OffboardingProcess | null>(null);
  const [open, setOpen] = useState(false);
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [page, setPage] = useState(1);
  const pageSize = 12;
  const filterParams = new URLSearchParams({
    page: String(page),
    page_size: String(pageSize),
  });
  if (search) filterParams.set('search', search);
  if (statusFilter) filterParams.set('status', statusFilter);
  const q = useQuery({
    queryKey: ['offboarding', page, search, statusFilter],
    queryFn: () =>
      request<Collection<OffboardingProcess>>(
        `/api/offboarding/processes/?${filterParams.toString()}`,
      ),
  });
  const employees = useQuery({
    queryKey: ['employees'],
    queryFn: () => collection<Employee>('/api/employees/'),
  });
  const create = useMutation({
    mutationFn: (body: object) =>
      request('/api/offboarding/processes/', {
        method: 'POST',
        body: JSON.stringify(body),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['offboarding'] });
      setOpen(false);
    },
  });
  const action = useMutation({
    mutationFn: ({ link }: { link: Link }) =>
      request<OffboardingProcess | OffboardingTask>(link, {
        method: link.method || 'POST',
        body: JSON.stringify({}),
      }),
    onSuccess: (updated) => {
      qc.invalidateQueries({ queryKey: ['offboarding'] });
      if ('process' in updated) {
        setSelected((current) => {
          if (!current || current.id !== updated.process) return current;
          return {
            ...current,
            tasks: current.tasks?.map((task) =>
              task.id === updated.id ? { ...task, ...updated } : task,
            ),
          };
        });
        return;
      }
      setSelected((current) =>
        current?.id === updated.id ? updated : current,
      );
    },
  });
  const deleteProcess = useMutation({
    mutationFn: (processId: string) =>
      request(`/api/offboarding/processes/${processId}/`, { method: 'DELETE' }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['offboarding'] });
      setSelected(null);
    },
  });
  const updateProcess = useMutation({
    mutationFn: (data: object) =>
      request<OffboardingProcess>(
        selected?._links?.edit?.href || `/api/offboarding/processes/${selected?.id}/`,
        { method: 'PATCH', body: JSON.stringify(data) },
      ),
    onSuccess: (updated) => {
      qc.invalidateQueries({ queryKey: ['offboarding'] });
      setSelected(updated);
    },
  });

  const processes = q.data?.results || [];
  const totalPages = Math.max(1, Math.ceil((q.data?.count || 0) / pageSize));

  return (
    <>
      <PageHeader
        eyebrow={t('peopleTransitions')}
        title={t('offboarding')}
        description={t('offboardingDescription')}
        action={<Button onClick={() => setOpen(true)}><UserRoundX size={16} /> {t('startOffboarding')}</Button>}
      />
      <Panel>
        <div className="section-filters">
          <label className="filter-box">
            <Search size={16} />
            <input
              placeholder={t('searchOffboarding')}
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
            {['IN_PROGRESS', 'COMPLETED', 'CANCELLED'].map((status) => (
              <option key={status} value={status}>
                {t(status === 'IN_PROGRESS' ? 'inProgress' : status.toLowerCase())}
              </option>
            ))}
          </select>
        </div>
        {q.isLoading ? (
          <Loading />
        ) : q.isError ? (
          <Problem error={q.error} onRetry={() => q.refetch()} />
        ) : processes.length === 0 ? (
          <Empty
            icon={<UserRoundMinus size={20} />}
            title={t('noOffboarding')}
            description={t('offboardingWillAppear')}
          />
        ) : (
          <div className="process-card-grid section-card-grid">
            {processes.map((process) => {
              const completed = process.tasks?.filter((task) => task.status === 'COMPLETED').length || 0;
              const total = process.tasks?.length || 0;
              const percent = total ? (completed / total) * 100 : 0;
              return (
                <article
                  className="process-card service-row clickable-card"
                  key={process.id}
                  onClick={() => setSelected(process)}
                >
                  <div className="horizontal-card-person">
                    <span className="eyebrow">{t('offboarding').toUpperCase()}</span>
                    <h3>{process.employee_name}</h3>
                  </div>
                  <div className="horizontal-card-field">
                    <span>{t('noticeDate')}</span>
                    <strong>{process.notification_date}</strong>
                  </div>
                  <div className="horizontal-card-field">
                    <span>{t('lastWorkingDay')}</span>
                    <strong>{process.last_working_day}</strong>
                  </div>
                  <div className="offboarding-progress-column">
                    <div className="offboarding-progress-label">
                      <span>{completed}/{total} {t('tasks')}</span>
                      <strong>{total ? Math.round(percent) : 0}%</strong>
                    </div>
                    <div className="process-progress" aria-label={t('tasksComplete', { completed, total })}>
                      <span style={{ width: `${percent}%` }} />
                    </div>
                  </div>
                  <StatusBadge value={process.status} />
                  <div className="offboarding-row-actions">
                    <button
                      className="small-action muted-action"
                      onClick={(event) => {
                        event.stopPropagation();
                        setExpanded(expanded === process.id ? null : process.id);
                      }}
                    >
                      {expanded === process.id ? t('hideChecklist') : t('viewChecklist')}
                    </button>
                    {process._links?.complete && (
                      <Button
                        variant="secondary"
                        disabled={action.isPending}
                        onClick={(event) => {
                          event.stopPropagation();
                          action.mutate({ link: process._links!.complete });
                        }}
                      >
                        {t('completed')}
                      </Button>
                    )}
                  </div>
                  {expanded === process.id && (
                    <div className="task-list">
                      {(process.tasks || []).map((task) => (
                        <div className="task-item" key={task.id}>
                          <span>{task.title}</span>
                          <StatusBadge value={task.status} />
                          {task.status === 'PENDING' && task._links?.complete && (
                            <button
                              className="small-action"
                              disabled={action.isPending}
                              onClick={(event) => {
                                event.stopPropagation();
                                action.mutate({ link: task._links!.complete });
                              }}
                            >
                              {t('markComplete')}
                            </button>
                          )}
                          {task.status === 'COMPLETED' && task._links?.reopen && (
                            <button
                              className="small-action"
                              disabled={action.isPending}
                              onClick={(event) => {
                                event.stopPropagation();
                                action.mutate({ link: task._links!.reopen });
                              }}
                            >
                              {t('markPending')}
                            </button>
                          )}
                        </div>
                      ))}
                    </div>
                  )}
                </article>
              );
            })}
          </div>
        )}
        {action.isError && <Problem error={action.error} />}
        {!q.isLoading && !q.isError && (q.data?.count || 0) > pageSize && (
          <nav className="pagination" aria-label={t('offboarding')}>
            <Button variant="secondary" disabled={!q.data?.previous || q.isFetching} onClick={() => setPage((current) => Math.max(1, current - 1))}>{t('previous')}</Button>
            <span>{t('page')} {page} {t('of')} {totalPages}</span>
            <Button variant="secondary" disabled={!q.data?.next || q.isFetching} onClick={() => setPage((current) => current + 1)}>{t('next')}</Button>
          </nav>
        )}
      </Panel>
      <DetailDrawer
        open={!!selected}
        title={selected?.employee_name || 'Offboarding'}
        eyebrow={t('offboardingDetails')}
        onClose={() => setSelected(null)}
      >
        {selected && (
          <>
            <div className="drawer-summary">
              <div className="drawer-summary-item drawer-status-item"><span>{t('status')}</span><strong><StatusBadge value={selected.status} /></strong></div>
              <div className="drawer-summary-item"><span>{t('noticeDate')}</span><strong>{selected.notification_date}</strong></div>
              <div className="drawer-summary-item"><span>{t('lastWorkingDay')}</span><strong>{selected.last_working_day}</strong></div>
              <div className="drawer-summary-item"><span>{t('progress')}</span><strong>{selected.tasks?.filter((task) => task.status === 'COMPLETED').length || 0} / {selected.tasks?.length || 0}</strong></div>
            </div>
            {selected._links?.edit && (
              <form
                className="drawer-section drawer-form"
                onSubmit={(event) => {
                  event.preventDefault();
                  const form = new FormData(event.currentTarget);
                  updateProcess.mutate({
                    notification_date: form.get('notification_date'),
                    last_working_day: form.get('last_working_day'),
                    reason: form.get('reason') || '',
                  });
                }}
              >
                <span>{t('editOffboardingDetails')}</span>
                <div className="form-row">
                  <label>{t('noticeDate')}<input name="notification_date" type="date" required defaultValue={selected.notification_date} /></label>
                  <label>{t('lastWorkingDay')}<input name="last_working_day" type="date" required defaultValue={selected.last_working_day} /></label>
                </div>
                <label>{t('reason')}<textarea name="reason" rows={2} defaultValue={selected.reason || ''} /></label>
                <Button type="submit" disabled={updateProcess.isPending}>
                  {updateProcess.isPending ? t('saving') : t('save')}
                </Button>
              </form>
            )}
            <div className="drawer-section drawer-section-checklist">
              <span>{t('checklist')}</span>
              <div className="task-list">
                {(selected.tasks || []).map((task) => (
                  <div className="task-item" key={task.id}>
                    <span>{task.title}</span>
                    <StatusBadge value={task.status} />
                    {task.status === 'PENDING' && task._links?.complete && (
                      <button
                        className="small-action"
                        disabled={action.isPending}
                        onClick={() => action.mutate({ link: task._links!.complete })}
                      >
                        {t('completed')}
                      </button>
                    )}
                    {task.status === 'COMPLETED' && task._links?.reopen && (
                      <button
                        className="small-action"
                        disabled={action.isPending}
                        onClick={() => action.mutate({ link: task._links!.reopen })}
                      >
                        {t('markPending')}
                      </button>
                    )}
                  </div>
                ))}
              </div>
            </div>
            <div className="drawer-actions">
              {selected._links?.cancel && (
                <Button
                  variant="danger"
                  disabled={action.isPending}
                  onClick={() => {
                    if (confirm(`Cancel offboarding for ${selected.employee_name}?`)) {
                      action.mutate({ link: selected._links!.cancel });
                    }
                  }}
                >
                  Cancel process
                </Button>
              )}
              {selected._links?.complete && (
                <Button
                  variant="secondary"
                  disabled={action.isPending}
                  onClick={() => action.mutate({ link: selected._links!.complete })}
                >
                  {t('completed')}
                </Button>
              )}
              {selected.status !== 'IN_PROGRESS' && (
                <Button
                  variant="danger"
                  disabled={deleteProcess.isPending}
                  onClick={() => {
                    if (confirm(`Permanently delete this offboarding process?`)) {
                      deleteProcess.mutate(selected.id);
                    }
                  }}
                >
                  {t('delete')}
                </Button>
              )}
            </div>
            <div className="drawer-actions">
              <ViewPersonProfileButton person={{ type: 'employee', id: selected.employee }} />
            </div>
            <RelatedMessages
              filter={{
                type: 'workflow',
                workflowType: 'OFFBOARDING',
                id: selected.id,
              }}
            />
            {deleteProcess.isError && <Problem error={deleteProcess.error} />}
            {updateProcess.isError && <Problem error={updateProcess.error} />}
          </>
        )}
      </DetailDrawer>
      {open && (
        <div
          className="modal-backdrop"
          role="presentation"
          onMouseDown={(event) => {
            if (event.target === event.currentTarget) setOpen(false);
          }}
        >
          <form
            className="modal"
            onSubmit={(event: FormEvent<HTMLFormElement>) => {
              event.preventDefault();
              const form = new FormData(event.currentTarget);
              create.mutate({
                employee_id: form.get('employee_id'),
                notification_date: form.get('notification_date'),
                last_working_day: form.get('last_working_day'),
                reason: form.get('reason') || '',
              });
            }}
          >
            <div className="panel-heading">
                <div><span className="eyebrow">{t('peopleTransitions')}</span><h2>{t('startOffboarding')}</h2></div>
              <button type="button" className="icon-button" aria-label={t('close')} onClick={() => setOpen(false)}>×</button>
            </div>
            <label>
              {t('new') === 'Nou' ? 'Angajat' : 'Employee'}
              <select name="employee_id" required defaultValue="">
                <option value="" disabled>{t('selectEmployee')}</option>
                {(employees.data || []).filter((employee) => employee.status === 'ACTIVE').map((employee) => (
                  <option key={employee.id} value={employee.id}>{employee.first_name} {employee.last_name} · {employee.department}</option>
                ))}
              </select>
            </label>
            <div className="form-row">
              <label>{t('noticeDate')}<input name="notification_date" type="date" required /></label>
              <label>{t('lastWorkingDay')}<input name="last_working_day" type="date" required /></label>
            </div>
            <label>{t('reason')}<textarea name="reason" rows={3} placeholder={t('optionalComment')} /></label>
            {create.isError && <Problem error={create.error} />}
            <div className="modal-actions">
              <Button type="button" variant="secondary" onClick={() => setOpen(false)}>{t('cancel')}</Button>
              <Button type="submit" disabled={create.isPending}>{create.isPending ? t('creating') : t('startOffboarding')}</Button>
            </div>
          </form>
        </div>
      )}
    </>
  );
}
