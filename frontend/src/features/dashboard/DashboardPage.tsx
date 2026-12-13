import { useEffect, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { useSearchParams } from 'react-router';
import { ArrowUpRight, BriefcaseBusiness, CalendarDays, Users, UserRoundCheck } from 'lucide-react';
import { Link } from 'react-router';
import { useTranslation } from 'react-i18next';
import { collection } from '../../lib/api/client';
import type { Application, Employee, LeaveRequest, OffboardingProcess } from '../../lib/api/types';
import { useAuth } from '../auth/store';
import { Empty, Loading, PageHeader, Panel, Problem, StatusBadge } from '../../components/ui';

export function DashboardPage() {
  const { t } = useTranslation();
  const [searchParams, setSearchParams] = useSearchParams();
  const [providerNotice, setProviderNotice] = useState('');
  const isHr = useAuth((state) => state.user?.role === 'HR_MANAGER');
  const user = useAuth((state) => state.user);
  const employees = useQuery({
    queryKey: ['employees'],
    queryFn: () => collection<Employee>('/api/employees/'),
    enabled: isHr,
  });
  const apps = useQuery({
    queryKey: ['applications'],
    queryFn: () => collection<Application>('/api/recruitment/applications/'),
    enabled: isHr,
  });
  const leave = useQuery({
    queryKey: ['leave'],
    queryFn: () => collection<LeaveRequest>('/api/leave/requests/'),
  });
  const off = useQuery({
    queryKey: ['offboarding'],
    queryFn: () => collection<OffboardingProcess>('/api/offboarding/processes/'),
    enabled: isHr,
  });
  const queries = isHr ? [employees, apps, leave, off] : [leave];
  const error = queries.find((query) => query.isError);
  const metric = [
    { label: t('teamMembers'), value: employees.data?.length, Icon: Users, tone: 'blue', to: '/app/employees' },
    { label: t('openApplications'), value: apps.data?.filter((item) => !['HIRED', 'REJECTED'].includes(item.status)).length, Icon: BriefcaseBusiness, tone: 'violet', to: '/app/recruitment' },
    { label: t('requestsToReview'), value: leave.data?.filter((item) => item.status === 'PENDING').length, Icon: CalendarDays, tone: 'amber', to: '/app/leave' },
    { label: t('activeOffboarding'), value: off.data?.filter((item) => item.status === 'IN_PROGRESS').length, Icon: UserRoundCheck, tone: 'green', to: '/app/offboarding' },
  ].filter((item) => isHr || item.to === '/app/leave');

  useEffect(() => {
    const provider = searchParams.get('provider');
    const status = searchParams.get('status');
    if (!provider || !status) return;
    const providerName =
      provider === 'outlook' ? 'Outlook' : 'Gmail';
    setProviderNotice(
      status === 'connected'
        ? `${providerName} connected successfully.`
        : `${providerName} connection failed. Please try again.`,
    );
    const next = new URLSearchParams(searchParams);
    next.delete('provider');
    next.delete('status');
    setSearchParams(next, { replace: true });
  }, [searchParams, setSearchParams]);

  return (
    <>
      <PageHeader
        eyebrow={t('peopleOperationsEyebrow')}
        title={`${t('welcome')}, ${user?.first_name || t('there')}`}
        description={t('dashboardDescription')}
        action={isHr && <Link className="button secondary" to="/app/employees">{t('viewDirectory')} <ArrowUpRight size={15} /></Link>}
      />
      {providerNotice && (
        <div className={providerNotice.includes('failed') ? 'provider-notice error' : 'provider-notice success'}>
          {providerNotice}
        </div>
      )}
      {error ? (
        <Problem error={error.error} onRetry={() => queries.forEach((query) => query.refetch())} />
      ) : (
        <>
          {queries.some((query) => query.isLoading) ? (
            <Loading />
          ) : (
            <div className="metric-grid" style={{ gridTemplateColumns: `repeat(${metric.length}, minmax(0,1fr))` }}>
              {metric.map(({ label, value, Icon, tone, to }) => (
                <Link className="metric-card" key={label} to={to}>
                  <div className={`metric-icon ${tone}`}><Icon size={18} /></div>
                  <span className="metric-caption">{label}<ArrowUpRight size={14} /></span>
                  <strong>{value ?? '—'}</strong>
                  <small>{t('acrossWorkspace')}</small>
                </Link>
              ))}
            </div>
          )}
          <div className="dashboard-grid">
            {isHr && (
              <Panel>
                <div className="panel-heading">
                  <div><span className="eyebrow">{t('latestActivity')}</span><h2>{t('recentApplications')}</h2></div>
                  <Link to="/app/recruitment" className="text-link">{t('viewAll')} <ArrowUpRight size={14} /></Link>
                </div>
                {(apps.data || []).length === 0 ? (
                  <Empty title={t('noApplications')} description={t('applicationsWillAppear')} />
                ) : (
                  <div className="dashboard-application-grid">
                    {(apps.data || []).slice(0, 5).map((application) => (
                      <Link className="dashboard-application-row" key={application.id} to="/app/recruitment">
                        <div>
                          <span className="eyebrow">{t('application').toUpperCase()}</span>
                          <b>{application.candidate_name}</b>
                          <small>{application.candidate_email}</small>
                        </div>
                        <div>
                          <span>{application.position_title || t('unassigned')}</span>
                          <small>{new Date(application.applied_at).toLocaleDateString()}</small>
                        </div>
                        <StatusBadge value={application.status} />
                      </Link>
                    ))}
                  </div>
                )}
              </Panel>
            )}
            <Panel className="quick-panel">
              <span className="eyebrow">{t('needsYourAttention')}</span>
              <h2>{t('leaveRequests')}</h2>
              {(leave.data || []).filter((request) => request.status === 'PENDING').slice(0, 4).map((request) => (
                <div className="attention-row" key={request.id}>
                  <div className="attention-avatar">{request.employee_name.split(' ').map((part) => part[0]).join('')}</div>
                  <div><b>{request.employee_name}</b><small>{request.leave_type_name} · {request.total_days} {t('days')}</small></div>
                  <StatusBadge value={request.status} />
                </div>
              ))}
              {!leave.data?.some((request) => request.status === 'PENDING') && (
                <Empty title={t('allCaughtUp')} description={t('noLeaveWaiting')} />
              )}
              <Link to="/app/leave" className="button secondary full-button">{t('openLeaveDesk')}</Link>
            </Panel>
          </div>
        </>
      )}
    </>
  );
}
