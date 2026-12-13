import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { RotateCw, Search } from 'lucide-react';
import { collection, request } from '../../lib/api/client';
import type { Application, CandidateProfile, Collection, Employee, LeaveRequest, LeaveType, OffboardingProcess, Position, RecruitmentEmail, Link } from '../../lib/api/types';
import { Button, Loading, PageHeader, Panel, Problem, StatusBadge } from '../../components/ui';
import { ViewPersonProfileButton } from '../../components/PersonProfile';
import { HireCandidateForm } from '../recruitment/RecruitmentPage';
import { useTranslation } from 'react-i18next';

function EmailReview({ email, onClose }: { email: RecruitmentEmail; onClose: () => void }) {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const [hireApplication, setHireApplication] = useState<Application | null>(null);
  const [manualOpen, setManualOpen] = useState(false);
  const [manualAction, setManualAction] = useState(['APPLICATION','LEAVE_REQUEST','OFFBOARDING'].includes(email.classification) ? email.classification : 'APPLICATION');
  const [reviewEmployeeId, setReviewEmployeeId] = useState(String(email.ai_suggestions?.employee_id ?? ''));
  const [reviewLeaveTypeId, setReviewLeaveTypeId] = useState(email.ai_suggestions?.leave?.leave_type_id ?? '');
  const employees = useQuery({ queryKey: ['employees'], queryFn: () => collection<Employee>('/api/employees/'), enabled: manualOpen && !!email._links?.['manual-review'] });
  const positions = useQuery({ queryKey: ['positions'], queryFn: () => collection<Position>('/api/recruitment/positions/?status=OPEN'), enabled: manualOpen && !!email._links?.['manual-review'] });
  const leaveTypes = useQuery({ queryKey: ['leave-types'], queryFn: () => collection<LeaveType>('/api/leave/types/'), enabled: manualOpen && !!email._links?.['manual-review'] });
  const application = useQuery({ queryKey: ['email-application', email.id], queryFn: () => request<Application>(email._links!.application!), enabled: !!email._links?.application });
  const hiredEmployee = useQuery({
    queryKey: ['email-hired-employee', email.id, application.data?.hired_employee_id],
    queryFn: () =>
      request<Employee>(
        `/api/employees/${application.data!.hired_employee_id}/`,
      ),
    enabled: !!application.data?.hired_employee_id,
  });
  const candidate = useQuery({ queryKey: ['email-candidate', email.id], queryFn: () => request<CandidateProfile>(email._links!.candidate!), enabled: !!email._links?.candidate });
  const leave = useQuery({ queryKey: ['email-leave', email.id], queryFn: () => request<LeaveRequest>(email._links!['leave-request']!), enabled: !!email._links?.['leave-request'] });
  const offboarding = useQuery({ queryKey: ['email-offboarding', email.id], queryFn: () => request<OffboardingProcess>(email._links!['offboarding-process']!), enabled: !!email._links?.['offboarding-process'] });
  const retry = useMutation({ mutationFn: (link: Link) => request<{ detail: string }>(link, { method: link.method || 'POST' }), onSuccess: () => qc.invalidateQueries({ queryKey: ['emails'] }) });
  const review = useMutation({ mutationFn: ({ link, data }: { link: Link; data: object }) => request(link, { method: link.method || 'POST', body: JSON.stringify(data) }), onSuccess: () => { qc.invalidateQueries({ queryKey: ['emails'] }); qc.invalidateQueries({ queryKey: ['email-application', email.id] }); qc.invalidateQueries({ queryKey: ['email-leave', email.id] }); qc.invalidateQueries({ queryKey: ['email-offboarding', email.id] }); } });
  const addNote = useMutation({ mutationFn: ({ link, content }: { link: Link; content: string }) => request(link, { method: link.method || 'POST', body: JSON.stringify({ content }) }), onSuccess: () => { setNote(''); qc.invalidateQueries({ queryKey: ['email-candidate', email.id] }); } });
  const manual = useMutation({ mutationFn: (data: Record<string, string | null>) => request(email._links!['manual-review']!, { method: email._links!['manual-review']!.method || 'POST', body: JSON.stringify(data) }), onSuccess: () => { qc.invalidateQueries({ queryKey: ['emails'] }); qc.invalidateQueries({ queryKey: ['applications'] }); qc.invalidateQueries({ queryKey: ['candidates'] }); qc.invalidateQueries({ queryKey: ['leave'] }); qc.invalidateQueries({ queryKey: ['offboarding'] }); onClose(); } });
  const archiveAction = useMutation({
    mutationFn: (link: Link) =>
      request(link, { method: link.method || 'POST', body: JSON.stringify({}) }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['emails'] });
      onClose();
    },
  });
  const deleteApplication = useMutation({
    mutationFn: (applicationId: string) =>
      request(`/api/recruitment/applications/${applicationId}/`, {
        method: 'DELETE',
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['applications'] });
      qc.invalidateQueries({ queryKey: ['emails'] });
      qc.invalidateQueries({ queryKey: ['email-application', email.id] });
    },
  });
  const [note, setNote] = useState('');
  const invoke = (link?: Link, data: object = {}) => { if (link) review.mutate({ link, data }); };
  return <div className="modal-backdrop" role="presentation" onMouseDown={e => { if (e.target === e.currentTarget) onClose(); }}><section className="modal email-modal" aria-labelledby="email-title"><div className="panel-heading"><div><span className="eyebrow">RECRUITMENT MESSAGE</span><h2 id="email-title">{email.subject || '(No subject)'}</h2></div><div className="email-modal-actions">{email._links?.archive && <Button variant="danger" disabled={archiveAction.isPending} onClick={() => { if (confirm('Archive this message? Linked workflow records will remain available.')) archiveAction.mutate(email._links!.archive); }}>Archive</Button>}{email._links?.restore && <><Button variant="secondary" disabled={archiveAction.isPending} onClick={() => archiveAction.mutate(email._links!.restore)}>Restore</Button><Button variant="danger" disabled={archiveAction.isPending} onClick={() => { if (confirm('Permanently delete this archived message? This cannot be undone.')) archiveAction.mutate(email._links!.delete); }}>Delete permanently</Button></>}<button className="icon-button" aria-label="Close message" onClick={onClose}>×</button></div></div><p className="muted">From {email.sender} · {email.received_at ? new Date(email.received_at).toLocaleString() : 'Date unavailable'}</p>{email.ai_summary && <div className="email-summary"><span className="eyebrow">AI SUMMARY</span><p>{email.ai_summary}</p></div>}{email.ai_review_note && <div className="email-summary"><span className="eyebrow">{t('aiReviewNote')}</span><p>{email.ai_review_note}</p></div>}<div className="email-body">{email.body || 'No message body was provided by the API.'}</div><div className="email-tags"><StatusBadge value={email.classification}/><StatusBadge value={email.processing_status}/>{email.ai_confidence != null && <span className="badge">Model confidence {Math.round(email.ai_confidence * 100)}%</span>}</div>
    {email._links?.['retry-processing'] && <div className="review-action"><div><b>Needs another pass?</b><small>Queue this message for extraction and classification again.</small></div><Button variant="secondary" disabled={retry.isPending||retry.isSuccess} onClick={() => retry.mutate(email._links!['retry-processing'])}><RotateCw size={14}/>{retry.isPending ? 'Queueing…' : retry.isSuccess?'Queued':'Retry processing'}</Button></div>}
    {retry.isSuccess && <div className="success-message">Processing queued. The inbox will update when you refresh.</div>}
    {email._links?.['manual-review'] && <div className="review-action"><div><b>Finish this review manually</b><small>Create the correct workflow record from the message details.</small></div><Button onClick={() => setManualOpen(v=>!v)}>{manualOpen?'Close review form':'Review manually'}</Button></div>}
    {manualOpen && <form className="manual-review-form" onSubmit={e=>{e.preventDefault();const data=Object.fromEntries(new FormData(e.currentTarget)) as Record<string,string|null>;if(data.action==='APPLICATION'&&data.position_id==='')data.position_id=null;manual.mutate(data);}}><div className="eyebrow">HR REVIEW ACTION</div><label>What should this message create?<select name="action" value={manualAction} onChange={e=>setManualAction(e.target.value)}><option value="APPLICATION">Candidate application</option><option value="LEAVE_REQUEST">Leave request</option><option value="OFFBOARDING">Offboarding process</option><option value="DISMISS">Mark as reviewed — no workflow needed</option></select></label>{manualAction==='APPLICATION'&&<><div className="form-row"><label>Candidate first name<input name="first_name" maxLength={100}/></label><label>Candidate last name<input name="last_name" maxLength={100}/></label></div><div className="form-row"><label>Candidate email<input type="email" name="candidate_email" required defaultValue={email.sender}/></label><label>Phone<input name="phone" maxLength={30}/></label></div><label>Open position <small className="muted">Optional — you can assign one later</small><select name="position_id" defaultValue=""><option value="">Unassigned</option>{(positions.data||[]).filter(p=>p.status==='OPEN').map(p=><option key={p.id} value={p.id}>{p.title} · {p.department}</option>)}</select></label>{positions.isLoading&&<Loading/>}{positions.isError&&<Problem error={positions.error} onRetry={()=>positions.refetch()}/>}</>}{(manualAction==='LEAVE_REQUEST'||manualAction==='OFFBOARDING')&&<label>Employee<select name="employee_id" required value={reviewEmployeeId} onChange={e=>setReviewEmployeeId(e.target.value)}><option value="" disabled>Select an employee</option>{(employees.data||[]).filter(x=>x.status==='ACTIVE').map(x=><option key={x.id} value={x.id}>{x.first_name} {x.last_name} · {x.email}</option>)}</select></label>}{manualAction==='LEAVE_REQUEST'&&<><label>Leave type<select name="leave_type_id" required value={reviewLeaveTypeId} onChange={e=>setReviewLeaveTypeId(e.target.value)}><option value="" disabled>Select a leave type</option>{(leaveTypes.data||[]).map(x=><option key={x.id} value={x.id}>{x.name}</option>)}</select></label><div className="form-row"><label>Start date<input name="start_date" type="date" required defaultValue={email.ai_suggestions?.leave?.start_date || ''}/></label><label>End date<input name="end_date" type="date" required defaultValue={email.ai_suggestions?.leave?.end_date || ''}/></label></div><label>Reason<textarea name="reason" rows={2} maxLength={5000} defaultValue={email.ai_suggestions?.leave?.reason || ''}/></label></>}{manualAction==='OFFBOARDING'&&<><div className="form-row"><label>Notice date<input name="notification_date" type="date" required defaultValue={email.received_at?.slice(0,10)}/></label><label>Last working day<input name="last_working_day" type="date" required/></label></div><label>Reason<textarea name="reason" rows={2} maxLength={5000}/></label></>}{(manualAction==='LEAVE_REQUEST'&&leaveTypes.isLoading||['LEAVE_REQUEST','OFFBOARDING'].includes(manualAction)&&employees.isLoading)&&<Loading/>}{employees.isError&&<Problem error={employees.error} onRetry={()=>employees.refetch()}/ >}{manualAction==='LEAVE_REQUEST'&&leaveTypes.isError&&<Problem error={leaveTypes.error} onRetry={()=>leaveTypes.refetch()}/ >}{manual.isError&&<Problem error={manual.error}/ >}<div className="modal-actions"><Button type="button" variant="secondary" onClick={()=>setManualOpen(false)}>Cancel</Button><Button type="submit" disabled={manual.isPending||(['LEAVE_REQUEST','OFFBOARDING'].includes(manualAction)&&employees.isLoading)||(manualAction==='LEAVE_REQUEST'&&leaveTypes.isLoading)}>{manual.isPending?'Saving review…':'Save and continue'}</Button></div></form>}
    {application.isLoading && <Loading/>}
    {application.isError && <Problem error={application.error}/>}
    {application.data && (
      <div className="linked-record">
        <div className="linked-heading">
          <div>
            <span className="eyebrow">LINKED APPLICATION</span>
            <h3>{application.data.candidate_name}</h3>
            <small>{application.data.candidate_email} · {application.data.position_title || 'Unassigned'}</small>
          </div>
          <StatusBadge value={application.data.status}/>
        </div>
        <ViewPersonProfileButton person={{ type: 'candidate', id: application.data.candidate }} />

        {application.data.status !== 'HIRED' && application.data.status !== 'REJECTED' && (
          <div className="application-controls">
            <label className="application-choice">
              Application stage
              <div className={`application-choice-control status-control-${application.data.status.toLowerCase()}`}>
                <span className="status-choice-dot" aria-hidden="true"/>
                <select
                  value={application.data.status}
                  disabled={review.isPending || !application.data._links?.['change-status']}
                  onChange={(event) =>
                    event.target.value === 'HIRED'
                      ? setHireApplication(application.data!)
                      : invoke(application.data?._links?.['change-status'], {
                          status: event.target.value,
                          description: 'Updated from recruitment inbox.',
                        })
                  }
                >
                  {['NEW','SCREENING','SHORTLISTED','INTERVIEW','OFFER','HIRED','REJECTED'].map((stage) =>
                    <option key={stage} value={stage}>{stage.replaceAll('_',' ')}</option>
                  )}
                </select>
              </div>
            </label>
          </div>
        )}

        {application.data.status === 'HIRED' && (
          <div className="linked-action-row">
            {hiredEmployee.isLoading && <Loading />}
            {hiredEmployee.data && (
              <div className="linked-employee-summary">
                <span className="eyebrow">HIRED EMPLOYEE</span>
                <b>{hiredEmployee.data.first_name} {hiredEmployee.data.last_name}</b>
                <small>{hiredEmployee.data.department} · {hiredEmployee.data.position}</small>
                <ViewPersonProfileButton person={{ type: 'employee', id: hiredEmployee.data.id }} />
              </div>
            )}
            {hiredEmployee.isError && (
              <small className="muted">Employee record is linked but could not be loaded.</small>
            )}
          </div>
        )}

        {application.data.status !== 'HIRED' && (
          <div className="linked-record-actions">
            {application.data.status !== 'REJECTED' && (
              <Button
                variant="secondary"
                disabled={review.isPending}
                onClick={() =>
                  invoke(application.data?._links?.['change-status'], {
                    status: 'REJECTED',
                    description: 'Application rejected from recruitment inbox.',
                  })
                }
              >
                Reject
              </Button>
            )}
            <Button
              variant="danger"
              disabled={deleteApplication.isPending}
              onClick={() => {
                if (confirm(`Permanently delete ${application.data?.candidate_name}'s application? The candidate profile will remain.`)) {
                  deleteApplication.mutate(application.data!.id);
                }
              }}
            >
              Delete application
            </Button>
          </div>
        )}

        {deleteApplication.isError && <Problem error={deleteApplication.error}/>}
        {application.data.ai_summary && <p className="summary-copy">{application.data.ai_summary}</p>}
        {application.data.ai_match_score != null && <small className="muted">CV match score: {application.data.ai_match_score}%</small>}
      </div>
    )}
    {candidate.isLoading && <Loading/>}
    {candidate.isError && <Problem error={candidate.error}/>}
    {candidate.data && (
      <div className="linked-record">
        <div className="linked-heading">
          <div>
            <span className="eyebrow">CANDIDATE PROFILE</span>
            <h3>{candidate.data.first_name} {candidate.data.last_name}</h3>
            <small>{candidate.data.email}{candidate.data.phone ? ` · ${candidate.data.phone}` : ''}</small>
          </div>
          <StatusBadge value={candidate.data.source}/>
        </div>
        {candidate.data.ai_summary && <p className="summary-copy">{candidate.data.ai_summary}</p>}
        <ViewPersonProfileButton person={{ type: 'candidate', id: candidate.data.id }} />
        <div className="candidate-notes">
          {(candidate.data.notes || []).map(item => (
            <div className="candidate-note" key={item.id}>
              <span>{item.content}</span>
              <small>{item.author_email || 'HR'} · {new Date(item.created_at).toLocaleDateString()}</small>
            </div>
          ))}
        </div>
        {candidate.data._links?.notes && (
          <form
            className="note-form"
            onSubmit={event => {
              event.preventDefault();
              if (note.trim()) addNote.mutate({ link: candidate.data!._links!.notes!, content: note.trim() });
            }}
          >
            <input aria-label="Add a candidate note" placeholder="Add a note to this candidate…" value={note} onChange={event => setNote(event.target.value)} />
            <Button type="submit" variant="secondary" disabled={!note.trim() || addNote.isPending}>
              {addNote.isPending ? 'Saving…' : 'Add note'}
            </Button>
          </form>
        )}
        {addNote.isError && <Problem error={addNote.error}/>}
      </div>
    )}
    {leave.isLoading && <Loading/>}
    {leave.isError && <Problem error={leave.error}/>}
    {leave.data && (
      <div className="linked-record">
        <div className="linked-heading">
          <div>
            <span className="eyebrow">LEAVE REQUEST FROM MESSAGE</span>
            <h3>{leave.data.employee_name}</h3>
            <small>{leave.data.leave_type_name} · {leave.data.start_date} to {leave.data.end_date} · {leave.data.total_days} days</small>
          </div>
          <StatusBadge value={leave.data.status}/>
        </div>
        <ViewPersonProfileButton person={{ type: 'employee', id: leave.data.employee_id }} />
        {leave.data.reason && <p className="summary-copy">{leave.data.reason}</p>}
        {(leave.data._links?.approve || leave.data._links?.reject) && (
          <div className="review-buttons">
            {leave.data._links?.approve && <Button disabled={review.isPending} onClick={() => invoke(leave.data?._links?.approve)}>Approve leave</Button>}
            {leave.data._links?.reject && <Button variant="secondary" disabled={review.isPending} onClick={() => invoke(leave.data?._links?.reject, { comments: note })}>Reject</Button>}
            <input aria-label="Decision comment" placeholder="Optional decision comment" value={note} onChange={event => setNote(event.target.value)}/>
          </div>
        )}
      </div>
    )}
    {offboarding.isLoading && <Loading/>}
    {offboarding.isError && <Problem error={offboarding.error}/>}
    {offboarding.data && (
      <div className="linked-record">
        <div className="linked-heading">
          <div>
            <span className="eyebrow">OFFBOARDING FROM MESSAGE</span>
            <h3>{offboarding.data.employee_name}</h3>
            <small>Last working day {offboarding.data.last_working_day}</small>
          </div>
          <StatusBadge value={offboarding.data.status}/>
        </div>
        <ViewPersonProfileButton person={{ type: 'employee', id: offboarding.data.employee }} />
        <div className="task-list">
          {(offboarding.data.tasks || []).map(task => (
            <div className="task-item" key={task.id}>
              <span>{task.title}</span>
              <StatusBadge value={task.status}/>
              {task.status === 'PENDING' && task._links?.complete && (
                <button className="small-action" disabled={review.isPending} onClick={() => invoke(task._links?.complete)}>Mark complete</button>
              )}
            </div>
          ))}
        </div>
        {offboarding.data._links?.complete && (
          <Button variant="secondary" disabled={review.isPending} onClick={() => invoke(offboarding.data?._links?.complete)}>
            Complete offboarding
          </Button>
        )}
      </div>
    )}
    {review.isError && <Problem error={review.error}/ >}
    {hireApplication && (
      <HireCandidateForm
        application={hireApplication}
        onClose={() => setHireApplication(null)}
      />
    )}
    </section></div>;
}

export function InboxPage() {
  const { t } = useTranslation();
  const [selected, setSelected] = useState<RecruitmentEmail | null>(null);
  const [filter, setFilter] = useState('ALL');
  const [classification, setClassification] = useState('');
  const [search, setSearch] = useState('');
  const [page, setPage] = useState(1);
  const [chosen, setChosen] = useState<Set<string>>(new Set());
  const qc = useQueryClient();
  const pageSize = 12;
  const q = useQuery({
    queryKey: ['emails', filter, classification, search.trim(), page],
    queryFn: () => {
      const params = new URLSearchParams({
        page: String(page),
        page_size: String(pageSize),
        archived: String(filter === 'ARCHIVED'),
      });
      if (filter !== 'ARCHIVED' && filter !== 'ALL') {
        params.set('processing_status', filter);
      }
      if (classification) params.set('classification', classification);
      if (search.trim()) params.set('search', search.trim());
      return request<Collection<RecruitmentEmail>>(
        `/api/recruitment/emails/?${params.toString()}`,
      );
    },
  });
  const bulk = useMutation({
    mutationFn: ({ action, ids }: { action: 'archive' | 'restore' | 'delete'; ids: string[] }) =>
      request<{ detail: string; count: number }>(
        `/api/recruitment/emails/bulk/${action}/`,
        { method: 'POST', body: JSON.stringify({ ids }) },
      ),
    onSuccess: () => {
      setChosen(new Set());
      qc.invalidateQueries({ queryKey: ['emails'] });
    },
  });
  const filters = ['ALL', 'NEEDS_REVIEW', 'FAILED', 'PROCESSED', 'ARCHIVED'];
  const classifications = [
    ['APPLICATION', 'application'],
    ['FOLLOW_UP', 'followUp'],
    ['INTERVIEW', 'interview'],
    ['LEAVE_REQUEST', 'leaveRequest'],
    ['OFFBOARDING', 'offboardingStatus'],
    ['OTHER', 'other'],
    ['UNKNOWN', 'unknown'],
  ] as const;
  const emails = q.data?.results || [];
  const totalPages = Math.max(1, Math.ceil((q.data?.count || 0) / pageSize));

  return (
    <>
      <PageHeader
        eyebrow={t('workspace')}
        title={t('inbox')}
        description={t('inboxDescription')}
      />
      <Panel>
        <div className="tabs inbox-tabs">
          {filters.map((item) => (
            <button
              key={item}
              className={filter === item ? 'tab active' : 'tab'}
              onClick={() => {
                setFilter(item);
                setPage(1);
                setChosen(new Set());
              }}
            >
              {item === 'ALL'
                ? t('allMessages')
                : item === 'NEEDS_REVIEW'
                  ? t('needsReviewLabel')
                  : t(item.toLowerCase())}
              <span>
                {q.data?.counts?.[item] ?? 0}
              </span>
            </button>
          ))}
        </div>

        <div className="inbox-filter-toolbar">
          <label className="filter-box">
            <Search size={16} aria-hidden="true" />
            <input
              type="search"
              aria-label={t('searchInbox')}
              placeholder={t('searchInbox')}
              value={search}
              onChange={(event) => {
                setSearch(event.target.value);
                setPage(1);
                setChosen(new Set());
              }}
            />
          </label>
          <select
            className="inbox-classification-filter"
            aria-label={t('filterByType')}
            value={classification}
            onChange={(event) => {
              setClassification(event.target.value);
              setPage(1);
              setChosen(new Set());
            }}
          >
            <option value="">{t('allTypes')}</option>
            {classifications.map(([value, key]) => (
              <option key={value} value={value}>{t(key)}</option>
            ))}
          </select>
        </div>

        <div className="inbox-bulk-toolbar">
          <div className="inbox-selection-summary">
            <button
              type="button"
              className="inbox-select-button"
              onClick={() => {
                setChosen((current) => {
                  const allSelected = emails.length > 0 && emails.every((email) => current.has(email.id));
                  const next = new Set(current);
                  emails.forEach((email) => {
                    if (allSelected) next.delete(email.id);
                    else next.add(email.id);
                  });
                  return next;
                });
              }}
              disabled={emails.length === 0}
            >
              <input
                type="checkbox"
                checked={emails.length > 0 && emails.every((email) => chosen.has(email.id))}
                readOnly
              />
              {emails.length > 0 && emails.every((email) => chosen.has(email.id))
                ? 'Clear page'
                : 'Select all on page'}
            </button>
            <span className="inbox-selection-count">
              {chosen.size === 0
                ? 'No messages selected'
                : `${chosen.size} message${chosen.size === 1 ? '' : 's'} selected`}
            </span>
          </div>
          {chosen.size > 0 && (
            <div className="inbox-bulk-actions">
              {filter === 'ARCHIVED' ? (
                <>
                  <Button
                    variant="secondary"
                    disabled={bulk.isPending}
                    onClick={() => bulk.mutate({ action: 'restore', ids: [...chosen] })}
                  >
                    Restore {chosen.size}
                  </Button>
                  <Button
                    variant="danger"
                    disabled={bulk.isPending}
                    onClick={() => {
                      if (confirm(`Permanently delete ${chosen.size} archived message(s)? This cannot be undone and only messages without linked workflows can be deleted.`)) {
                        bulk.mutate({ action: 'delete', ids: [...chosen] });
                      }
                    }}
                  >
                    Delete {chosen.size}
                  </Button>
                </>
              ) : (
                <Button
                  variant="danger"
                  disabled={bulk.isPending}
                  onClick={() => {
                    if (confirm(`Archive ${chosen.size} message(s)? Linked workflow records will remain available.`)) {
                      bulk.mutate({ action: 'archive', ids: [...chosen] });
                    }
                  }}
                >
                  Archive {chosen.size}
                </Button>
              )}
            </div>
          )}
        </div>

        {q.isLoading ? (
          <Loading />
        ) : q.isError ? (
          <Problem error={q.error} onRetry={() => q.refetch()} />
        ) : (
          <div className="inbox-card-grid inbox-message-list">
            <div className="inbox-message-header" aria-hidden="true">
              <span />
              <span>Sender</span>
              <span>Subject</span>
              <span>Type</span>
              <span>Status</span>
              <span>Received</span>
              <span />
            </div>
            {emails.map((email) => (
              <article
                key={email.id}
                className={`inbox-card inbox-message-row ${chosen.has(email.id) ? 'selected' : ''}`}
                onClick={() => setSelected(email)}
              >
                <input
                  type="checkbox"
                  className="inbox-card-check"
                  aria-label={`Select ${email.subject || 'message'}`}
                  checked={chosen.has(email.id)}
                  onClick={(event) => event.stopPropagation()}
                  onChange={(event) => {
                    setChosen((current) => {
                      const next = new Set(current);
                      if (event.target.checked) next.add(email.id);
                      else next.delete(email.id);
                      return next;
                    });
                  }}
                />
                <div className="inbox-message-sender">
                  <span>{email.sender}</span>
                </div>
                <button
                  type="button"
                  className="inbox-message-main"
                  onClick={(event) => {
                    event.stopPropagation();
                    setSelected(email);
                  }}
                >
                  <b>{email.subject || '(No subject)'}</b>
                </button>
                <div className="inbox-message-classification">
                  <StatusBadge value={email.classification} />
                </div>
                <span className={`inbox-processing-text processing-${email.processing_status.toLowerCase().replaceAll('_', '-')}`}>
                  {email.processing_status.replaceAll('_', ' ').toLowerCase()}
                </span>
                <time className="inbox-message-time">
                  {email.received_at
                    ? new Date(email.received_at).toLocaleString([], {
                        month: 'short',
                        day: 'numeric',
                        hour: '2-digit',
                        minute: '2-digit',
                      })
                    : '—'}
                </time>
                <div className="inbox-card-actions inbox-message-actions">
                  {email._links?.archive && (
                    <Button
                      type="button"
                      variant="quiet"
                      disabled={bulk.isPending}
                      onClick={(event) => {
                        event.stopPropagation();
                        if (confirm('Archive this message? Linked workflow records will remain available.')) {
                          bulk.mutate({ action: 'archive', ids: [email.id] });
                        }
                      }}
                    >
                      Archive
                    </Button>
                  )}
                  {email._links?.restore && (
                    <Button
                      type="button"
                      variant="quiet"
                      disabled={bulk.isPending}
                      onClick={(event) => {
                        event.stopPropagation();
                        bulk.mutate({ action: 'restore', ids: [email.id] });
                      }}
                    >
                      Restore
                    </Button>
                  )}
                  <Button
                    type="button"
                    variant="secondary"
                    onClick={(event) => {
                      event.stopPropagation();
                      setSelected(email);
                    }}
                  >
                    {email._links?.['retry-processing']
                      ? 'Review / retry'
                      : 'Open message'}
                  </Button>
                </div>
              </article>
            ))}
          </div>
        )}

        {!q.isLoading && !q.isError && emails.length === 0 && (
          <div className="empty-state">No messages in this view.</div>
        )}

        {!q.isLoading && !q.isError && (q.data?.count || 0) > pageSize && (
          <nav className="pagination" aria-label="Inbox pages">
            <Button
              type="button"
              variant="secondary"
              disabled={!q.data?.previous || q.isFetching}
              onClick={() => setPage((current) => Math.max(1, current - 1))}
            >
              Previous
            </Button>
            <span>
              Page {page} of {totalPages}
            </span>
            <Button
              type="button"
              variant="secondary"
              disabled={!q.data?.next || q.isFetching}
              onClick={() => setPage((current) => current + 1)}
            >
              Next
            </Button>
          </nav>
        )}
      </Panel>
      {selected && (
        <EmailReview
          key={selected.id}
          email={selected}
          onClose={() => setSelected(null)}
        />
      )}
    </>
  );
}
