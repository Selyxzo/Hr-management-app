import { useState } from 'react';
import type { FormEvent } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Plus } from 'lucide-react';
import { collection, request } from '../../lib/api/client';
import type { Application, Candidate, Position, Link } from '../../lib/api/types';
import { Button, DataTable, Loading, PageHeader, Panel, Problem, StatusBadge } from '../../components/ui';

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

export function RecruitmentPage() {
  const [tab, setTab] = useState<Tab>('applications');
  const [createPosition, setCreatePosition] = useState(false);
  const qc = useQueryClient();
  const applications = useQuery({ queryKey: ['applications'], queryFn: () => collection<Application>('/api/recruitment/applications/') });
  const candidates = useQuery({ queryKey: ['candidates'], queryFn: () => collection<Candidate>('/api/recruitment/candidates/') });
  const positions = useQuery({ queryKey: ['positions'], queryFn: () => collection<Position>('/api/recruitment/positions/') });
  const update = useMutation({ mutationFn: ({ link, status }: { link: Link; status: string }) => request(link, { method: link.method || 'POST', body: JSON.stringify({ status }) }), onSuccess: () => qc.invalidateQueries({ queryKey: ['applications'] }) });
  const assignPosition = useMutation({ mutationFn: ({ link, position_id }: { link: Link; position_id: number | null }) => request(link, { method: link.method || 'POST', body: JSON.stringify({ position_id }) }), onSuccess: () => qc.invalidateQueries({ queryKey: ['applications'] }) });
  const openPositions = (positions.data || []).filter(p => p.status === 'OPEN');
  const query = tab === 'applications' ? applications : tab === 'candidates' ? candidates : positions;
  const tabs: Tab[] = ['applications', 'candidates', 'positions'];
  return <><PageHeader eyebrow="TALENT PIPELINE" title="Recruitment" description="Keep hiring work organized from open role to final decision." action={tab === 'positions' && <Button onClick={() => setCreatePosition(true)}><Plus size={15}/> New position</Button>}/>
    <Panel><div className="tabs">{tabs.map(x => <button key={x} className={tab === x ? 'tab active' : 'tab'} onClick={() => setTab(x)}>{x[0].toUpperCase() + x.slice(1)} <span>{x === 'applications' ? applications.data?.length : x === 'candidates' ? candidates.data?.length : positions.data?.length}</span></button>)}</div>
      {query.isLoading ? <Loading/> : query.isError ? <Problem error={query.error} onRetry={() => query.refetch()}/> : tab === 'applications' ? <><DataTable headers={['Candidate','Position','Applied','Match','Status','Update']}>{(applications.data || []).map(a => <tr key={a.id}><td><b>{a.candidate_name}</b><small className="cell-sub">{a.candidate_email}</small></td><td>{a._links?.['assign-position'] ? <select aria-label={`Assign position for ${a.candidate_name}`} value={a.position?.toString() || ''} disabled={assignPosition.isPending || positions.isLoading} onChange={e => assignPosition.mutate({ link: a._links!['assign-position'], position_id: e.target.value ? Number(e.target.value) : null })}><option value="">Unassigned</option>{a.position && a.position_title && !openPositions.some(p=>p.id===a.position) && <option value={a.position}>{a.position_title} (closed)</option>}{openPositions.map(p => <option key={p.id} value={p.id}>{p.title}</option>)}</select> : a.position_title || 'Unassigned'}</td><td>{new Date(a.applied_at).toLocaleDateString()}</td><td>{a.ai_match_score == null ? '—' : `${Math.round(a.ai_match_score)}%`}</td><td><StatusBadge value={a.status}/></td><td>{a._links?.['change-status'] && <select aria-label={`Update ${a.candidate_name} status`} value={a.status} disabled={update.isPending} onChange={e => update.mutate({ link: a._links!['change-status'], status: e.target.value })}><option value={a.status}>{a.status}</option>{['NEW','SCREENING','SHORTLISTED','INTERVIEW','OFFER','HIRED','REJECTED'].filter(s => s !== a.status).map(s => <option key={s}>{s}</option>)}</select>}</td></tr>)}</DataTable>{update.isError && <Problem error={update.error} onRetry={() => { update.reset(); applications.refetch(); }}/ >}{assignPosition.isError && <Problem error={assignPosition.error} onRetry={() => { assignPosition.reset(); applications.refetch(); }}/>}</> : tab === 'candidates' ? <DataTable headers={['Candidate','Email','Phone','Source','Added']}>{(candidates.data || []).map(c => <tr key={c.id}><td><b>{c.first_name} {c.last_name}</b></td><td>{c.email}</td><td>{c.phone || '—'}</td><td>{c.source || '—'}</td><td>{new Date(c.created_at).toLocaleDateString()}</td></tr>)}</DataTable> : <DataTable headers={['Position','Department','Status','Created']}>{(positions.data || []).map(p => <tr key={p.id}><td><b>{p.title}</b></td><td>{p.department}</td><td><StatusBadge value={p.status}/></td><td>{new Date(p.created_at).toLocaleDateString()}</td></tr>)}</DataTable>}
    </Panel>{createPosition && <PositionForm onClose={() => setCreatePosition(false)}/>}</>;
}
