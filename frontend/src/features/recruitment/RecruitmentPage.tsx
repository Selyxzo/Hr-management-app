import { useState } from 'react';
import type { FormEvent } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Plus, Search, Trash2 } from 'lucide-react';
import { request } from '../../lib/api/client';
import type { Application, Candidate, Collection, Position, Link } from '../../lib/api/types';
import { Button, DetailDrawer, Empty, Loading, PageHeader, Panel, Problem, StatusBadge } from '../../components/ui';
import { ViewPersonProfileButton } from '../../components/PersonProfile';
import { RelatedMessages } from '../../components/RelatedMessages';
import { useTranslation } from 'react-i18next';

type Tab = 'applications' | 'candidates' | 'positions';

function PositionForm({ onClose }: { onClose: () => void }) {
  const qc = useQueryClient();
  const [error, setError] = useState<unknown>(null);
  const create = useMutation({
    mutationFn: (data: object) => request<Position>('/api/recruitment/positions/', { method: 'POST', body: JSON.stringify(data) }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['positions'] }); onClose(); },
  });
  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault(); setError(null);
    const f = new FormData(e.currentTarget);
    const lines = (key: string) => String(f.get(key) || '').split('\n').map(x => x.trim()).filter(Boolean);
    create.mutate({
      title: f.get('title'), department: f.get('department'), description: f.get('description'),
      requirements: lines('requirements'), responsibilities: lines('responsibilities'),
      employment_type: f.get('employment_type'), location: f.get('location'),
      salary_min: f.get('salary_min') || null, salary_max: f.get('salary_max') || null, status: f.get('status'),
    }, { onError: setError });
  }
  return <div className="modal-backdrop" role="presentation" onMouseDown={e => { if (e.target === e.currentTarget) onClose(); }}><form className="modal" onSubmit={submit}>
    <div className="panel-heading"><div><span className="eyebrow">HIRING PIPELINE</span><h2>Create position</h2></div><button type="button" className="icon-button" aria-label="Close" onClick={onClose}>×</button></div>
    <div className="form-row"><label>Position title<input name="title" required maxLength={150} placeholder="e.g. Product Designer"/></label><label>Department<input name="department" required maxLength={100} placeholder="e.g. Product"/></label></div>
    <label>Description<textarea name="description" rows={3} required placeholder="Describe the role and its impact"/></label>
    <div className="form-row"><label>Employment type<select name="employment_type" defaultValue="FULL_TIME"><option value="FULL_TIME">Full time</option><option value="PART_TIME">Part time</option><option value="CONTRACT">Contract</option><option value="INTERN">Intern</option></select></label><label>Location<input name="location" maxLength={150} placeholder="City or remote"/></label></div>
    <div className="form-row"><label>Minimum salary<input name="salary_min" type="number" min="0" step="0.01"/></label><label>Maximum salary<input name="salary_max" type="number" min="0" step="0.01"/></label></div>
    <div className="form-row"><label>Requirements <small className="muted">One per line</small><textarea name="requirements" rows={3}/></label><label>Responsibilities <small className="muted">One per line</small><textarea name="responsibilities" rows={3}/></label></div>
    <label>Initial status<select name="status" defaultValue="DRAFT"><option value="DRAFT">Draft</option><option value="OPEN">Open for applications</option></select></label>
    {error !== null && <Problem error={error}/>}
    <div className="modal-actions"><Button type="button" variant="secondary" onClick={onClose}>Cancel</Button><Button type="submit" disabled={create.isPending}>{create.isPending ? 'Creating…' : 'Create position'}</Button></div>
    {create.isError && error == null && <Problem error={create.error}/>}
  </form></div>;
}

export function HireCandidateForm({
  application,
  onClose,
}: {
  application: Application;
  onClose: () => void;
}) {
  const qc = useQueryClient();
  const [error, setError] = useState<unknown>(null);
  const hire = useMutation({
    mutationFn: (data: object) =>
      request(application._links!['change-status'], {
        method: application._links!['change-status'].method || 'POST',
        body: JSON.stringify(data),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['applications'] });
      qc.invalidateQueries({ queryKey: ['candidates'] });
      qc.invalidateQueries({ queryKey: ['employees'] });
      qc.invalidateQueries({ queryKey: ['positions'] });
      onClose();
    },
  });

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    const form = new FormData(event.currentTarget);
    hire.mutate({
      status: 'HIRED',
      description: 'Candidate approved and converted to an employee.',
      position_id: application.position,
      position_title: form.get('position_title') || '',
      department: form.get('department') || '',
      employment_type: form.get('employment_type') || 'FULL_TIME',
      hire_date: form.get('hire_date') || null,
      salary: form.get('salary') || null,
    }, { onError: setError });
  }

  return (
    <div className="modal-backdrop" role="presentation" onMouseDown={(event) => {
      if (event.target === event.currentTarget) onClose();
    }}>
      <form className="modal" onSubmit={submit}>
        <div className="panel-heading">
          <div>
            <span className="eyebrow">APPROVE HIRE</span>
            <h2>Create employee for {application.candidate_name}</h2>
          </div>
          <button type="button" className="icon-button" aria-label="Close" onClick={onClose}>×</button>
        </div>
        <div className="form-row">
          <label>
            Position title
            <input name="position_title" required defaultValue={application.position_title || application.position_title_suggestion || ''} maxLength={150} />
          </label>
          <label>
            Department
            <input name="department" required maxLength={100} />
          </label>
        </div>
        <div className="form-row">
          <label>
            Employment type
            <select name="employment_type" defaultValue="FULL_TIME">
              <option value="FULL_TIME">Full time</option>
              <option value="PART_TIME">Part time</option>
              <option value="CONTRACT">Contract</option>
              <option value="INTERN">Intern</option>
            </select>
          </label>
          <label>
            Hire date
            <input name="hire_date" type="date" required defaultValue={new Date().toISOString().slice(0, 10)} />
          </label>
        </div>
        <label>
          Salary
          <input name="salary" type="number" min="0" step="0.01" />
        </label>
        {error !== null && <Problem error={error} />}
        <div className="modal-actions">
          <ViewPersonProfileButton person={{ type: 'candidate', id: application.candidate }} />
          <Button type="button" variant="secondary" onClick={onClose}>Cancel</Button>
          <Button type="submit" disabled={hire.isPending}>
            {hire.isPending ? 'Creating employee…' : 'Approve hire and create employee'}
          </Button>
        </div>
      </form>
    </div>
  );
}

export function RecruitmentPage() {
  const { t } = useTranslation();
  const [tab, setTab] = useState<Tab>('applications');
  const [createPosition, setCreatePosition] = useState(false);
  const [createCandidate, setCreateCandidate] = useState(false);
  const [newApplicationOpen, setNewApplicationOpen] = useState(false);
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [sourceFilter, setSourceFilter] = useState('');
  const [candidateOptionSearch, setCandidateOptionSearch] = useState('');
  const [hireApplication, setHireApplication] = useState<Application | null>(null);
  const [page, setPage] = useState(1);
  const pageSize = 12;
  const [selectedApplication, setSelectedApplication] = useState<Application | null>(null);
  const [selectedCandidate, setSelectedCandidate] = useState<Candidate | null>(null);
  const [selectedPosition, setSelectedPosition] = useState<Position | null>(null);
  const qc = useQueryClient();
  const applicationParams = new URLSearchParams({ page: String(page), page_size: String(pageSize) });
  if (search) applicationParams.set('search', search);
  if (statusFilter) applicationParams.set('status', statusFilter);
  const candidateParams = new URLSearchParams({ page: String(page), page_size: String(pageSize) });
  if (search) candidateParams.set('search', search);
  if (sourceFilter) candidateParams.set('source', sourceFilter);
  const positionParams = new URLSearchParams({ page: String(page), page_size: String(pageSize) });
  if (search) positionParams.set('search', search);
  if (statusFilter) positionParams.set('status', statusFilter);
  const applications = useQuery({
    queryKey: ['applications', page, search, statusFilter],
    queryFn: () => request<Collection<Application>>(`/api/recruitment/applications/?${applicationParams.toString()}`),
  });
  const candidates = useQuery({
    queryKey: ['candidates', page, search, sourceFilter],
    queryFn: () => request<Collection<Candidate>>(`/api/recruitment/candidates/?${candidateParams.toString()}`),
  });
  const positions = useQuery({
    queryKey: ['positions', page, search, statusFilter],
    queryFn: () => request<Collection<Position>>(`/api/recruitment/positions/?${positionParams.toString()}`),
  });
  const candidateOptions = useQuery({
    queryKey: ['candidates', 'application-options', candidateOptionSearch],
    queryFn: () => request<Collection<Candidate>>(
      `/api/recruitment/candidates/?page=1&page_size=100&search=${encodeURIComponent(candidateOptionSearch)}`,
    ),
    enabled: newApplicationOpen,
  });
  const openPositionOptions = useQuery({
    queryKey: ['positions', 'open'],
    queryFn: () => request<Collection<Position>>('/api/recruitment/positions/?status=OPEN&page=1&page_size=100'),
  });
  const createCandidateMutation = useMutation({
    mutationFn: (data: object) =>
      request<Candidate>('/api/recruitment/candidates/', {
        method: 'POST',
        body: JSON.stringify(data),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['candidates'] });
      setCreateCandidate(false);
    },
  });
  const createApplicationMutation = useMutation({
    mutationFn: (data: object) =>
      request<Application>('/api/recruitment/applications/', {
        method: 'POST',
        body: JSON.stringify(data),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['applications'] });
      setNewApplicationOpen(false);
      setCandidateOptionSearch('');
    },
  });
  const update = useMutation({
    mutationFn: ({ link, status }: { link: Link; status: string }) =>
      request<Application>(link, { method: link.method || 'POST', body: JSON.stringify({ status }) }),
    onSuccess: (application) => {
      qc.invalidateQueries({ queryKey: ['applications'] });
      setSelectedApplication(application);
    },
  });
  const assignPosition = useMutation({
    mutationFn: ({ link, position_id }: { link: Link; position_id: number | null }) =>
      request<Application>(link, { method: link.method || 'POST', body: JSON.stringify({ position_id }) }),
    onSuccess: (application) => {
      qc.invalidateQueries({ queryKey: ['applications'] });
      setSelectedApplication(application);
    },
  });
  const updatePosition = useMutation({
    mutationFn: ({ position, data }: { position: Position; data: object }) =>
      request<Position>(position._links?.edit?.href || `/api/recruitment/positions/${position.id}/`, {
        method: position._links?.edit?.method || 'PATCH',
        body: JSON.stringify(data),
      }),
    onSuccess: (position) => {
      qc.invalidateQueries({ queryKey: ['positions'] });
      setSelectedPosition(position);
    },
  });
  const deleteApplication = useMutation({
    mutationFn: (applicationId: string) =>
      request(`/api/recruitment/applications/${applicationId}/`, { method: 'DELETE' }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['applications'] });
      setSelectedApplication(null);
    },
  });
  const updateCandidate = useMutation({
    mutationFn: ({ candidate, data }: { candidate: Candidate; data: object }) =>
      request<Candidate>(candidate._links?.edit?.href || `/api/recruitment/candidates/${candidate.id}/`, {
        method: candidate._links?.edit?.method || 'PATCH',
        body: JSON.stringify(data),
      }),
    onSuccess: (candidate) => {
      qc.invalidateQueries({ queryKey: ['candidates'] });
      setSelectedCandidate(candidate);
    },
  });
  const deleteCandidate = useMutation({
    mutationFn: (candidateId: string) =>
      request(`/api/recruitment/candidates/${candidateId}/`, { method: 'DELETE' }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['candidates'] });
      qc.invalidateQueries({ queryKey: ['applications'] });
      setSelectedCandidate(null);
    },
  });
  const deletePosition = useMutation({
    mutationFn: (positionId: number) =>
      request(`/api/recruitment/positions/${positionId}/`, { method: 'DELETE' }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['positions'] });
      qc.invalidateQueries({ queryKey: ['applications'] });
      setSelectedPosition(null);
    },
  });
  const applicationRows = applications.data?.results || [];
  const candidateRows = candidates.data?.results || [];
  const positionRows = positions.data?.results || [];
  const openPositions = openPositionOptions.data?.results || [];
  const query = tab === 'applications' ? applications : tab === 'candidates' ? candidates : positions;
  const tabs: Tab[] = ['applications', 'candidates', 'positions'];
  return (
    <>
      <PageHeader
        eyebrow="TALENT PIPELINE"
        title="Recruitment"
        description="Keep hiring work organized from open role to final decision."
        action={
          tab === 'positions'
            ? <Button onClick={() => setCreatePosition(true)}><Plus size={15} /> New position</Button>
            : tab === 'candidates'
              ? <Button onClick={() => setCreateCandidate(true)}><Plus size={15} /> New candidate</Button>
              : <Button onClick={() => setNewApplicationOpen(true)}><Plus size={15} /> {t('newApplication')}</Button>
        }
      />
      <Panel>
        <div className="tabs">
          {tabs.map((item) => (
            <button
              key={item}
              className={tab === item ? 'tab active' : 'tab'}
              onClick={() => {
                setTab(item);
                setPage(1);
                setStatusFilter('');
                setSourceFilter('');
              }}
            >
              {item[0].toUpperCase() + item.slice(1)}
              <span>
                {item === 'applications'
                  ? applications.data?.count
                  : item === 'candidates'
                    ? candidates.data?.count
                    : positions.data?.count}
              </span>
            </button>
          ))}
        </div>

        <div className="section-filters recruitment-filters">
          <label className="filter-box">
            <Search size={16} />
            <input
              placeholder={t('searchRecruitment')}
              value={search}
              onChange={(event) => {
                setSearch(event.target.value);
                setPage(1);
              }}
            />
          </label>
          {tab === 'applications' && (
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
              {['NEW', 'SCREENING', 'SHORTLISTED', 'INTERVIEW', 'OFFER', 'REJECTED'].map((status) => (
                <option key={status} value={status}>{t(status === 'NEW' ? 'new' : status.toLowerCase())}</option>
              ))}
            </select>
          )}
          {tab === 'candidates' && (
            <select
              className="inbox-classification-filter"
              aria-label={t('filterBySource')}
              value={sourceFilter}
              onChange={(event) => {
                setSourceFilter(event.target.value);
                setPage(1);
              }}
            >
              <option value="">{t('allSources')}</option>
              {['EMAIL', 'MANUAL', 'REFERRAL', 'OTHER'].map((source) => (
                <option key={source} value={source}>{t(`source${source[0]}${source.slice(1).toLowerCase()}`)}</option>
              ))}
            </select>
          )}
          {tab === 'positions' && (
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
              {['DRAFT', 'OPEN', 'CLOSED', 'ARCHIVED'].map((status) => (
                <option key={status} value={status}>{t(status.toLowerCase())}</option>
              ))}
            </select>
          )}
        </div>

        {query.isLoading ? (
          <Loading />
        ) : query.isError ? (
          <Problem error={query.error} onRetry={() => query.refetch()} />
        ) : tab === 'applications' ? (
          applicationRows.length === 0 ? (
            <Empty title="No applications yet" description="Incoming applications will appear here." />
          ) : (
            <div className="resource-card-grid application-card-grid section-card-grid">
              {applicationRows.map((application) => (
                <article
                  className="resource-card application-row service-row clickable-card"
                  key={application.id}
                  onClick={() => setSelectedApplication(application)}
                >
                  <div className="application-row-candidate">
                    <div>
                      <span className="eyebrow">APPLICATION</span>
                      <h3>{application.candidate_name}</h3>
                    </div>
                    <span>{application.candidate_email}</span>
                  </div>
                  <div className="application-row-position">
                    <span className="eyebrow">POSITION</span>
                    <b>{application.position_title || 'Unassigned'}</b>
                    <small>{application.ai_match_score == null ? 'No match score' : `${Math.round(application.ai_match_score)}% match`}</small>
                  </div>
                  {application._links?.['assign-position'] && (
                    <div className="resource-card-actions">
                      <label className="application-choice">
                        <span>Position</span>
                        <div className="application-choice-control">
                          <select
                            aria-label={`Assign position for ${application.candidate_name}`}
                            value={application.position?.toString() || ''}
                            disabled={assignPosition.isPending || positions.isLoading}
                            onClick={(event) => event.stopPropagation()}
                            onChange={(event) => {
                              event.stopPropagation();
                              assignPosition.mutate({
                                link: application._links!['assign-position'],
                                position_id: event.target.value ? Number(event.target.value) : null,
                              });
                            }}
                          >
                            <option value="">Unassigned</option>
                            {application.position && application.position_title && !openPositions.some((position) => position.id === application.position) &&
                              <option value={application.position}>{application.position_title} (closed)</option>}
                            {openPositions.map((position) => (
                              <option key={position.id} value={position.id}>{position.title}</option>
                            ))}
                          </select>
                        </div>
                      </label>
                    </div>
                  )}
                  {application._links?.['change-status'] && (
                    <div className="resource-card-actions">
                      <label className="application-choice">
                        <span>Application stage</span>
                        <div className={`application-choice-control status-control-${application.status.toLowerCase()}`}>
                          <span className="status-choice-dot" aria-hidden="true" />
                          <select
                            aria-label={`Update ${application.candidate_name} status`}
                            value={application.status}
                            disabled={update.isPending}
                            onClick={(event) => event.stopPropagation()}
                            onChange={(event) => {
                              event.stopPropagation();
                              event.target.value === 'HIRED'
                                ? setHireApplication(application)
                                : update.mutate({ link: application._links!['change-status'], status: event.target.value });
                            }}
                          >
                            <option value={application.status}>{application.status.replaceAll('_', ' ')}</option>
                            {['NEW', 'SCREENING', 'SHORTLISTED', 'INTERVIEW', 'OFFER', 'HIRED', 'REJECTED']
                              .filter((status) => status !== application.status)
                              .map((status) => <option key={status} value={status}>{status.replaceAll('_', ' ')}</option>)}
                          </select>
                        </div>
                      </label>
                    </div>
                  )}
                  {application.status !== 'HIRED' && (
                    <button
                      type="button"
                      className="application-delete-button"
                      aria-label={`Delete application from ${application.candidate_name}`}
                      title="Delete application"
                      disabled={deleteApplication.isPending}
                      onClick={(event) => {
                        event.stopPropagation();
                        if (confirm(`Permanently delete ${application.candidate_name}'s application? The candidate profile will remain.`)) {
                          deleteApplication.mutate(application.id);
                        }
                      }}
                    >
                      <Trash2 size={15} />
                    </button>
                  )}
                </article>
              ))}
            </div>
          )
        ) : tab === 'candidates' ? (
          candidateRows.length === 0 ? (
            <Empty title="No candidates yet" description="Candidate profiles created by email or HR review will appear here." />
          ) : (
            <div className="resource-card-grid section-card-grid">
              {candidateRows.map((candidate) => (
                <article
                  className="resource-card candidate-row service-row clickable-card"
                  key={candidate.id}
                  onClick={() => setSelectedCandidate(candidate)}
                >
                  <div className="horizontal-card-person">
                    <span className="eyebrow">CANDIDATE</span>
                    <h3>{candidate.first_name} {candidate.last_name}</h3>
                  </div>
                  <div className="horizontal-card-field">
                    <span>Email</span>
                    <strong>{candidate.email}</strong>
                  </div>
                  <div className="horizontal-card-field">
                    <span>Phone</span>
                    <strong>{candidate.phone || 'Not provided'}</strong>
                  </div>
                  <div className="horizontal-card-field">
                    <span>Added</span>
                    <strong>{new Date(candidate.created_at).toLocaleDateString()}</strong>
                  </div>
                  <StatusBadge value={candidate.source} />
                </article>
              ))}
            </div>
          )
        ) : (
          positionRows.length === 0 ? (
            <Empty title="No positions yet" description="Create a position to start a hiring pipeline." action={<Button onClick={() => setCreatePosition(true)}>New position</Button>} />
          ) : (
            <div className="resource-card-grid section-card-grid">
              {positionRows.map((position) => (
                <article
                  className="resource-card position-row service-row clickable-card"
                  key={position.id}
                  onClick={() => setSelectedPosition(position)}
                >
                  <div className="horizontal-card-person">
                    <span className="eyebrow">JOB POSITION</span>
                    <h3>{position.title}</h3>
                  </div>
                  <div className="horizontal-card-field">
                    <span>Department</span>
                    <strong>{position.department}</strong>
                  </div>
                  <div className="horizontal-card-field">
                    <span>Created</span>
                    <strong>{new Date(position.created_at).toLocaleDateString()}</strong>
                  </div>
                  <StatusBadge value={position.status} />
                </article>
              ))}
            </div>
          )
        )}
        {update.isError && <Problem error={update.error} />}
        {assignPosition.isError && <Problem error={assignPosition.error} />}
        {deleteApplication.isError && <Problem error={deleteApplication.error} />}
        {!query.isLoading && !query.isError && (() => {
          const active =
            tab === 'applications'
              ? applications
              : tab === 'candidates'
                ? candidates
                : positions;
          const count = active.data?.count || 0;
          const next = active.data?.next;
          const previous = active.data?.previous;
          const total = Math.max(1, Math.ceil(count / pageSize));
          return count > pageSize ? (
            <nav className="pagination" aria-label="Recruitment pages">
              <Button variant="secondary" disabled={!previous || active.isFetching} onClick={() => setPage((current) => Math.max(1, current - 1))}>Previous</Button>
              <span>Page {page} of {total}</span>
              <Button variant="secondary" disabled={!next || active.isFetching} onClick={() => setPage((current) => current + 1)}>Next</Button>
            </nav>
          ) : null;
        })()}
      </Panel>
      <DetailDrawer
        open={!!selectedApplication}
        title={selectedApplication?.candidate_name || 'Application'}
        eyebrow="APPLICATION DETAILS"
        onClose={() => setSelectedApplication(null)}
      >
        {selectedApplication && (
          <>
            <div className="drawer-summary">
              <div className="drawer-summary-item"><span>Candidate email</span><strong>{selectedApplication.candidate_email}</strong></div>
              <div className="drawer-summary-item drawer-status-item"><span>Status</span><strong><StatusBadge value={selectedApplication.status} /></strong></div>
              <div className="drawer-summary-item"><span>Position</span><strong>{selectedApplication.position_title || 'Unassigned'}</strong></div>
              <div className="drawer-summary-item"><span>Match score</span><strong>{selectedApplication.ai_match_score == null ? 'No score' : `${selectedApplication.ai_match_score}%`}</strong></div>
            </div>
            {selectedApplication.candidate && (
              <div className="drawer-actions">
                <ViewPersonProfileButton person={{ type: 'candidate', id: selectedApplication.candidate }} />
              </div>
            )}
            {selectedApplication.ai_summary && (
              <div className="drawer-section drawer-section-summary">
                <span>AI summary</span>
                <p>{selectedApplication.ai_summary}</p>
              </div>
            )}
            {selectedApplication._links?.['assign-position'] && (
              <div className="drawer-section">
                <span>Assigned position</span>
                <select
                  value={selectedApplication.position?.toString() || ''}
                  onChange={(event) => assignPosition.mutate({
                    link: selectedApplication._links!['assign-position'],
                    position_id: event.target.value ? Number(event.target.value) : null,
                  })}
                >
                  <option value="">Unassigned</option>
                  {openPositions.map((position) => (
                    <option key={position.id} value={position.id}>{position.title}</option>
                  ))}
                </select>
              </div>
            )}
            {selectedApplication._links?.['change-status'] && (
              <div className="drawer-actions">
                {selectedApplication.status !== 'HIRED' && (
                  <Button
                    disabled={update.isPending}
                    onClick={() => setHireApplication(selectedApplication)}
                  >
                    Approve hire
                  </Button>
                )}
                {selectedApplication.status !== 'REJECTED' && (
                  <Button
                    variant="danger"
                    disabled={update.isPending}
                    onClick={() => update.mutate({
                      link: selectedApplication._links!['change-status'],
                      status: 'REJECTED',
                    })}
                  >
                    Reject application
                  </Button>
                )}
              </div>
            )}
            {selectedApplication.status !== 'HIRED' && (
              <div className="drawer-actions">
                <Button
                  variant="danger"
                  disabled={deleteApplication.isPending}
                  onClick={() => {
                    if (confirm(`Permanently delete this application? The candidate profile will remain.`)) {
                      deleteApplication.mutate(selectedApplication.id);
                    }
                  }}
                >
                  Delete application
                </Button>
              </div>
            )}
            <RelatedMessages filter={{ type: 'application', id: selectedApplication.id }} />
            {update.isError && <Problem error={update.error} />}
            {assignPosition.isError && <Problem error={assignPosition.error} />}
          </>
        )}
      </DetailDrawer>

      <DetailDrawer
        open={!!selectedCandidate}
        title={selectedCandidate ? `${selectedCandidate.first_name} ${selectedCandidate.last_name}` : 'Candidate'}
        eyebrow="CANDIDATE DETAILS"
        onClose={() => setSelectedCandidate(null)}
      >
        {selectedCandidate && (
          <form
            className="drawer-form"
            onSubmit={(event) => {
              event.preventDefault();
              const form = new FormData(event.currentTarget);
              updateCandidate.mutate({
                candidate: selectedCandidate,
                data: {
                  first_name: form.get('first_name'),
                  last_name: form.get('last_name'),
                  email: form.get('email'),
                  phone: form.get('phone') || '',
                  source: selectedCandidate.source || 'MANUAL',
                },
              });
            }}
          >
            <div className="drawer-summary">
              <div className="drawer-summary-item"><span>Email</span><strong>{selectedCandidate.email}</strong></div>
              <div className="drawer-summary-item"><span>Phone</span><strong>{selectedCandidate.phone || 'Not provided'}</strong></div>
              <div className="drawer-summary-item"><span>Source</span><strong>{selectedCandidate.source || 'Unknown'}</strong></div>
              <div className="drawer-summary-item"><span>Added</span><strong>{new Date(selectedCandidate.created_at).toLocaleDateString()}</strong></div>
            </div>
            <div className="drawer-actions">
              <ViewPersonProfileButton person={{ type: 'candidate', id: selectedCandidate.id }} />
            </div>
            {selectedCandidate.ai_summary && (
              <div className="drawer-section">
                <span>Profile summary</span>
                <p>{selectedCandidate.ai_summary}</p>
              </div>
            )}
            <div className="drawer-section">
              <span>Candidate details</span>
              <div className="form-row">
                <label>First name<input name="first_name" required defaultValue={selectedCandidate.first_name} /></label>
                <label>Last name<input name="last_name" required defaultValue={selectedCandidate.last_name} /></label>
              </div>
              <label>Email<input name="email" type="email" required defaultValue={selectedCandidate.email} /></label>
              <label>Phone<input name="phone" defaultValue={selectedCandidate.phone || ''} /></label>
            </div>
            <div className="drawer-actions">
              <Button
                type="submit"
                disabled={updateCandidate.isPending}
              >
                Save candidate
              </Button>
              <Button
                variant="danger"
                type="button"
                disabled={deleteCandidate.isPending}
                onClick={() => {
                  if (confirm(`Permanently delete ${selectedCandidate.first_name} ${selectedCandidate.last_name} and any non-hired applications linked to this candidate?`)) {
                    deleteCandidate.mutate(selectedCandidate.id);
                  }
                }}
              >
                Delete candidate
              </Button>
            </div>
            <RelatedMessages filter={{ type: 'candidate', id: selectedCandidate.id }} />
            {updateCandidate.isError && <Problem error={updateCandidate.error} />}
            {deleteCandidate.isError && <Problem error={deleteCandidate.error} />}
          </form>
        )}
      </DetailDrawer>

      <DetailDrawer
        open={!!selectedPosition}
        title={selectedPosition?.title || 'Job position'}
        eyebrow="POSITION DETAILS"
        onClose={() => setSelectedPosition(null)}
      >
        {selectedPosition && (
          <form
            className="drawer-form"
            onSubmit={(event) => {
              event.preventDefault();
              const form = new FormData(event.currentTarget);
              updatePosition.mutate({
                position: selectedPosition,
                data: {
                  title: form.get('title'),
                  department: form.get('department'),
                  status: form.get('status'),
                },
              });
            }}
          >
            <div className="drawer-summary">
              <div className="drawer-summary-item"><span>Department</span><strong>{selectedPosition.department}</strong></div>
              <div className="drawer-summary-item"><span>Status</span><strong><StatusBadge value={selectedPosition.status} /></strong></div>
            </div>
            <div className="drawer-section">
              <span>Position settings</span>
              <div className="form-row">
                <label>Title<input name="title" required defaultValue={selectedPosition.title} /></label>
                <label>Department<input name="department" required defaultValue={selectedPosition.department} /></label>
              </div>
              <label>Status
                <select name="status" defaultValue={selectedPosition.status}>
                  <option value="DRAFT">Draft</option>
                  <option value="OPEN">Open</option>
                  <option value="CLOSED">Closed</option>
                  <option value="ARCHIVED">Archived</option>
                </select>
              </label>
            </div>
            <div className="drawer-actions">
              <Button type="submit" disabled={updatePosition.isPending}>
                {updatePosition.isPending ? 'Saving…' : 'Save position'}
              </Button>
              <Button
                type="button"
                variant="danger"
                disabled={deletePosition.isPending}
                onClick={() => {
                  if (confirm(`Permanently delete ${selectedPosition.title}?`)) {
                    deletePosition.mutate(selectedPosition.id);
                  }
                }}
              >
                Delete position
              </Button>
            </div>
            {updatePosition.isError && <Problem error={updatePosition.error} />}
            {deletePosition.isError && <Problem error={deletePosition.error} />}
          </form>
        )}
      </DetailDrawer>
      {createCandidate && (
        <div
          className="modal-backdrop"
          role="presentation"
          onMouseDown={(event) => {
            if (event.target === event.currentTarget) setCreateCandidate(false);
          }}
        >
          <form
            className="modal"
            onSubmit={(event) => {
              event.preventDefault();
              const form = new FormData(event.currentTarget);
              createCandidateMutation.mutate({
                first_name: form.get('first_name') || '',
                last_name: form.get('last_name') || '',
                email: form.get('email'),
                phone: form.get('phone') || '',
                location: form.get('location') || '',
                linkedin_url: form.get('linkedin_url') || '',
                source: form.get('source') || 'MANUAL',
              });
            }}
          >
            <div className="panel-heading">
              <div><span className="eyebrow">TALENT PIPELINE</span><h2>Add candidate</h2></div>
              <button type="button" className="icon-button" aria-label="Close" onClick={() => setCreateCandidate(false)}>×</button>
            </div>
            <div className="form-row">
              <label>First name<input name="first_name" maxLength={100} /></label>
              <label>Last name<input name="last_name" maxLength={100} /></label>
            </div>
            <label>Email<input name="email" type="email" required /></label>
            <div className="form-row">
              <label>Phone<input name="phone" maxLength={30} /></label>
              <label>Source
                <select name="source" defaultValue="MANUAL">
                  <option value="MANUAL">Manual</option>
                  <option value="REFERRAL">Referral</option>
                  <option value="EMAIL">Email</option>
                  <option value="OTHER">Other</option>
                </select>
              </label>
            </div>
            <div className="form-row">
              <label>Location<input name="location" maxLength={150} /></label>
              <label>LinkedIn URL<input name="linkedin_url" type="url" /></label>
            </div>
            {createCandidateMutation.isError && <Problem error={createCandidateMutation.error} />}
            <div className="modal-actions">
              <Button type="button" variant="secondary" onClick={() => setCreateCandidate(false)}>Cancel</Button>
              <Button type="submit" disabled={createCandidateMutation.isPending}>
                {createCandidateMutation.isPending ? 'Creating…' : 'Create candidate'}
              </Button>
            </div>
          </form>
        </div>
      )}
      {createPosition && <PositionForm onClose={() => setCreatePosition(false)} />}
      {newApplicationOpen && (
        <div
          className="modal-backdrop"
          role="presentation"
          onMouseDown={(event) => {
            if (event.target === event.currentTarget) setNewApplicationOpen(false);
          }}
        >
          <form
            className="modal"
            onSubmit={(event) => {
              event.preventDefault();
              const form = new FormData(event.currentTarget);
              createApplicationMutation.mutate({
                candidate_id: form.get('candidate_id'),
                position_id: form.get('position_id') || null,
              });
            }}
          >
            <div className="panel-heading">
              <div><span className="eyebrow">{t('recruitment')}</span><h2>{t('newApplication')}</h2></div>
              <button type="button" className="icon-button" aria-label={t('close')} onClick={() => setNewApplicationOpen(false)}>×</button>
            </div>
            <label>{t('searchCandidates')}
              <input
                value={candidateOptionSearch}
                onChange={(event) => setCandidateOptionSearch(event.target.value)}
                placeholder={t('searchPeople')}
              />
            </label>
            <label>{t('candidate')}
              <select name="candidate_id" required defaultValue="">
                <option value="" disabled>{t('selectCandidate')}</option>
                {(candidateOptions.data?.results || []).map((candidate) => (
                  <option key={candidate.id} value={candidate.id}>
                    {candidate.first_name} {candidate.last_name} · {candidate.email}
                  </option>
                ))}
              </select>
            </label>
            <label>{t('position')}
              <select name="position_id" defaultValue="">
                <option value="">{t('unassigned')}</option>
                {openPositions.map((position) => (
                  <option key={position.id} value={position.id}>{position.title} · {position.department}</option>
                ))}
              </select>
            </label>
            {candidateOptions.isError && <Problem error={candidateOptions.error} />}
            {createApplicationMutation.isError && <Problem error={createApplicationMutation.error} />}
            <div className="modal-actions">
              <Button type="button" variant="secondary" onClick={() => setNewApplicationOpen(false)}>{t('cancel')}</Button>
              <Button type="submit" disabled={createApplicationMutation.isPending || candidateOptions.isLoading}>
                {createApplicationMutation.isPending ? t('creating') : t('createApplication')}
              </Button>
            </div>
          </form>
        </div>
      )}
      {hireApplication && <HireCandidateForm application={hireApplication} onClose={() => setHireApplication(null)} />}
    </>
  );
}
