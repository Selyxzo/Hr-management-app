import { useState } from 'react';
import type { FormEvent } from 'react';
import { Search, SearchX, UserPlus } from 'lucide-react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { request, ApiError } from '../../lib/api/client';
import { useTranslation } from 'react-i18next';
import type { Collection, Employee } from '../../lib/api/types';
import { Button, DetailDrawer, Empty, Loading, PageHeader, Panel, Problem, StatusBadge } from '../../components/ui';
import { ViewPersonProfileButton } from '../../components/PersonProfile';
import { RelatedMessages } from '../../components/RelatedMessages';

export function EmployeesPage() {
  const { t } = useTranslation();
  const [filter, setFilter] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [departmentFilter, setDepartmentFilter] = useState('');
  const [open, setOpen] = useState(false);
  const [error, setError] = useState('');
  const [page, setPage] = useState(1);
  const pageSize = 12;
  const [selected, setSelected] = useState<Employee | null>(null);
  const qc = useQueryClient();
  const filterParams = new URLSearchParams({
    page: String(page),
    page_size: String(pageSize),
  });
  if (filter) filterParams.set('search', filter);
  if (statusFilter) filterParams.set('status', statusFilter);
  if (departmentFilter) filterParams.set('department', departmentFilter);
  const q = useQuery({
    queryKey: ['employees', page, filter, statusFilter, departmentFilter],
    queryFn: () =>
      request<Collection<Employee>>(
        `/api/employees/?${filterParams.toString()}`,
      ),
  });
  const create = useMutation({
    mutationFn: (data: object) =>
      request('/api/employees/', { method: 'POST', body: JSON.stringify(data) }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['employees'] });
      setOpen(false);
    },
  });
  const updateEmployee = useMutation({
    mutationFn: (data: object) =>
      request<Employee>(selected?._links?.edit?.href || `/api/employees/${selected?.id}/`, {
        method: selected?._links?.edit?.method || 'PATCH',
        body: JSON.stringify(data),
      }),
    onSuccess: (employee) => {
      qc.invalidateQueries({ queryKey: ['employees'] });
      setSelected(employee);
    },
  });
  const changeStatus = useMutation({
    mutationFn: (data: object) =>
      request<Employee>(`/api/employees/${selected?.id}/status/`, {
        method: 'POST',
        body: JSON.stringify(data),
      }),
    onSuccess: (employee) => {
      qc.invalidateQueries({ queryKey: ['employees'] });
      setSelected(employee);
    },
  });
  const deleteEmployee = useMutation({
    mutationFn: () =>
      request(`/api/employees/${selected?.id}/`, {
        method: 'DELETE',
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['employees'] });
      setSelected(null);
    },
  });
  const rows = q.data?.results || [];
  const totalPages = Math.max(1, Math.ceil((q.data?.count || 0) / pageSize));

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError('');
    const form = new FormData(event.currentTarget);
    create.mutate(Object.fromEntries(form), {
      onError: (err) =>
        setError(
          err instanceof ApiError
            ? (err.problem.errors || [])
                .map((item) => `${item.pointer || ''} ${item.detail || ''}`)
                .join(' · ') || err.problem.detail || 'Unable to save employee.'
            : t('unableSaveEmployee'),
        ),
    });
  }

  return (
    <>
      <PageHeader
        eyebrow={t('employees')}
        title={t('employees')}
        description={t('employeeDirectoryDescription')}
        action={<button className="button primary" onClick={() => setOpen(true)}><UserPlus size={16} /> {t('addEmployee')}</button>}
      />
      <Panel>
        <div className="toolbar">
          <div className="panel-title">
            <h2>{t('allEmployees')}</h2>
            <span className="count-pill">{q.data?.count ?? rows.length}</span>
          </div>
          <div className="section-filters">
            <label className="filter-box">
              <Search size={16} />
              <input
                placeholder={t('searchPeople')}
                value={filter}
                onChange={(event) => {
                  setFilter(event.target.value);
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
              {['ACTIVE', 'INACTIVE', 'TERMINATED'].map((status) => (
                <option key={status} value={status}>{t(status.toLowerCase())}</option>
              ))}
            </select>
            <label className="filter-box">
              <input
                aria-label={t('filterByDepartment')}
                placeholder={t('filterByDepartment')}
                value={departmentFilter}
                onChange={(event) => {
                  setDepartmentFilter(event.target.value);
                  setPage(1);
                }}
              />
            </label>
          </div>
        </div>
        {q.isLoading ? (
          <Loading />
        ) : q.isError ? (
          <Problem error={q.error} onRetry={() => q.refetch()} />
        ) : rows.length === 0 ? (
          <Empty
            icon={<SearchX size={20} />}
            title={filter || statusFilter || departmentFilter ? t('noMatchingEmployees') : t('noEmployeesYet')}
            description={filter || statusFilter || departmentFilter ? t('employeeDrawerDescription') : t('addFirstEmployee')}
            action={!filter && !statusFilter && !departmentFilter && <button className="button secondary" onClick={() => setOpen(true)}>{t('addEmployee')}</button>}
          />
        ) : (
          <div className="employee-card-grid section-card-grid">
            {rows.map((employee) => (
              <article
                key={employee.id}
                className="resource-card employee-card service-row clickable-card"
                onClick={() => setSelected(employee)}
              >
                <div className="employee-card-person">
                  <span className="avatar">{employee.first_name[0]}{employee.last_name[0]}</span>
                  <div>
                    <h3>{employee.first_name} {employee.last_name}</h3>
                    <span className="employee-card-email">{employee.email}</span>
                  </div>
                </div>
                <div className="employee-card-field">
                  <span>{t('department')}</span>
                  <strong>{employee.department}</strong>
                </div>
                <div className="employee-card-field">
                  <span>{t('position')}</span>
                  <strong>{employee.position}</strong>
                </div>
                <div className="employee-card-field">
                  <span>{t('employment')}</span>
                  <strong>{employee.employment_type.replaceAll('_', ' ')}</strong>
                </div>
                <div className="employee-card-field">
                  <span>{t('startDate')}</span>
                  <strong>{employee.hire_date}</strong>
                </div>
                <StatusBadge value={employee.status} />
              </article>
            ))}
          </div>
        )}
        {!q.isLoading && !q.isError && (q.data?.count || 0) > pageSize && (
          <nav className="pagination" aria-label={t('employeePages')}>
            <Button variant="secondary" disabled={!q.data?.previous || q.isFetching} onClick={() => setPage((current) => Math.max(1, current - 1))}>{t('previous')}</Button>
            <span>{t('page')} {page} {t('of')} {totalPages}</span>
            <Button variant="secondary" disabled={!q.data?.next || q.isFetching} onClick={() => setPage((current) => current + 1)}>{t('next')}</Button>
          </nav>
        )}
      </Panel>

      <DetailDrawer
        open={!!selected}
        title={selected ? `${selected.first_name} ${selected.last_name}` : ''}
        eyebrow={t('employeeDetails')}
        onClose={() => setSelected(null)}
      >
        {selected && (
          <>
            <div className="drawer-summary">
              <div className="drawer-summary-item drawer-status-item"><span>{t('status')}</span><strong><StatusBadge value={selected.status} /></strong></div>
              <div className="drawer-summary-item"><span>{t('employeeId')}</span><strong>{selected.employee_number}</strong></div>
              <div className="drawer-summary-item"><span>{t('department')}</span><strong>{selected.department}</strong></div>
              <div className="drawer-summary-item"><span>{t('position')}</span><strong>{selected.position}</strong></div>
            </div>
            <div className="drawer-actions">
              <ViewPersonProfileButton person={{ type: 'employee', id: selected.id }} />
            </div>
            <form
              className="drawer-form"
              onSubmit={(event) => {
                event.preventDefault();
                const form = new FormData(event.currentTarget);
                updateEmployee.mutate({
                  department: form.get('department'),
                  position: form.get('position'),
                  phone: form.get('phone') || '',
                  employment_type: form.get('employment_type'),
                  salary: form.get('salary') || null,
                });
              }}
            >
              <div className="drawer-section">
                <span>{t('contactAndRole')}</span>
                <div className="form-row">
                  <label>{t('emailAddress')}<input value={selected.email} readOnly /></label>
                  <label>{t('phone')}<input name="phone" defaultValue={selected.phone || ''} /></label>
                </div>
                <div className="form-row">
                  <label>{t('department')}<input name="department" required defaultValue={selected.department} /></label>
                  <label>{t('position')}<input name="position" required defaultValue={selected.position} /></label>
                </div>
                <div className="form-row">
                  <label>{t('employmentType')}
                    <select name="employment_type" defaultValue={selected.employment_type}>
                      <option value="FULL_TIME">{t('fullTime')}</option>
                      <option value="PART_TIME">{t('partTime')}</option>
                      <option value="CONTRACT">{t('contract')}</option>
                      <option value="INTERN">{t('intern')}</option>
                    </select>
                  </label>
                  <label>{t('salary')}<input name="salary" type="number" min="0" step="0.01" defaultValue={selected.salary ?? ''} /></label>
                </div>
              </div>
              <div className="drawer-actions">
                <Button type="submit" disabled={updateEmployee.isPending}>
                  {updateEmployee.isPending ? t('saving') : t('saveEmployee')}
                </Button>
              </div>
            </form>
            <div className="drawer-section">
              <span>{t('employmentStatus')}</span>
              <div className="drawer-actions">
                {selected.status === 'INACTIVE' && (
                  <Button
                    variant="secondary"
                    disabled={changeStatus.isPending}
                    onClick={() => changeStatus.mutate({ status: 'ACTIVE' })}
                  >
                    {t('reactivate')}
                  </Button>
                )}
                {selected.status === 'ACTIVE' && (
                  <Button
                    variant="secondary"
                    disabled={changeStatus.isPending}
                    onClick={() => {
                      if (confirm(`Mark ${selected.first_name} ${selected.last_name} inactive?`)) {
                        changeStatus.mutate({ status: 'INACTIVE' });
                      }
                    }}
                  >
                    {t('markInactive')}
                  </Button>
                )}
                {selected.status === 'TERMINATED' && (
                  <p className="muted">{t('terminatedCannotReactivate')}</p>
                )}
                {selected.status !== 'ACTIVE' && (
                  <Button
                    variant="danger"
                    disabled={deleteEmployee.isPending}
                    onClick={() => {
                      if (confirm(`Permanently delete ${selected.first_name} ${selected.last_name}?`)) {
                        deleteEmployee.mutate();
                      }
                    }}
                  >
                    {t('deleteEmployee')}
                  </Button>
                )}
              </div>
            </div>
            <RelatedMessages filter={{ type: 'employee', id: selected.id }} />
            {updateEmployee.isError && <Problem error={updateEmployee.error} />}
            {changeStatus.isError && <Problem error={changeStatus.error} />}
            {deleteEmployee.isError && <Problem error={deleteEmployee.error} />}
          </>
        )}
      </DetailDrawer>

      {open && (
        <div className="modal-backdrop" role="presentation" onMouseDown={(event) => {
          if (event.target === event.currentTarget) setOpen(false);
        }}>
          <form className="modal" onSubmit={submit}>
            <div className="panel-heading">
              <div><span className="eyebrow">{t('peopleOperationsEyebrow')}</span><h2>{t('addEmployee')}</h2></div>
              <button className="icon-button" type="button" aria-label={t('close')} onClick={() => setOpen(false)}>×</button>
            </div>
            <div className="form-row">
              <label>{t('new') === 'Nou' ? 'Prenume' : 'First name'}<input name="first_name" required maxLength={100} /></label>
              <label>{t('new') === 'Nou' ? 'Nume' : 'Last name'}<input name="last_name" required maxLength={100} /></label>
            </div>
            <label>{t('new') === 'Nou' ? 'Email de serviciu' : 'Work email'}<input type="email" name="email" required /></label>
            <div className="form-row">
              <label>{t('department')}<input name="department" required maxLength={100} /></label>
              <label>{t('position')}<input name="position" required maxLength={100} /></label>
            </div>
            <div className="form-row">
              <label>{t('employmentType')}
                <select name="employment_type" defaultValue="FULL_TIME">
                  <option value="FULL_TIME">{t('fullTime')}</option>
                  <option value="PART_TIME">{t('partTime')}</option>
                  <option value="CONTRACT">{t('contract')}</option>
                  <option value="INTERN">{t('intern')}</option>
                </select>
              </label>
              <label>{t('new') === 'Nou' ? 'Data angajării' : 'Hire date'}<input type="date" name="hire_date" required defaultValue={new Date().toISOString().slice(0, 10)} /></label>
            </div>
            <label>{t('phone')}<input name="phone" maxLength={30} /></label>
            {error && <div className="inline-error" role="alert">{error}</div>}
            <div className="modal-actions">
              <button type="button" className="button secondary" onClick={() => setOpen(false)}>{t('cancel')}</button>
              <button className="button primary" disabled={create.isPending}>{create.isPending ? t('saving') : t('new') === 'Nou' ? 'Creează angajat' : 'Create employee'}</button>
            </div>
          </form>
        </div>
      )}
    </>
  );
}
