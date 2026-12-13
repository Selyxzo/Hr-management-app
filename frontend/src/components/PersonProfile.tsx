import { createContext, useContext, useState, type FormEvent, type ReactNode } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { collection, request } from '../lib/api/client';
import type { CandidateProfile, Employee, LeaveBalance, LeaveType } from '../lib/api/types';
import { useAuth } from '../features/auth/store';
import { Button, DetailDrawer, Loading, Problem, StatusBadge } from './ui';
import { CvAttachments, RelatedMessages } from './RelatedMessages';

type PersonReference =
  | { type: 'employee'; id: number }
  | { type: 'candidate'; id: string };

const PersonProfileContext = createContext<((person: PersonReference) => void) | null>(null);

export function usePersonProfile() {
  const openProfile = useContext(PersonProfileContext);
  if (!openProfile) {
    throw new Error('PersonProfileProvider is missing.');
  }
  return openProfile;
}

export function ViewPersonProfileButton({ person }: { person: PersonReference }) {
  const openProfile = usePersonProfile();
  const { t } = useTranslation();
  return (
    <Button type="button" variant="secondary" onClick={() => openProfile(person)}>
      {t('viewFullProfile')}
    </Button>
  );
}

function ProfileField({ label, value }: { label: string; value?: string | number | null }) {
  return (
    <div className="drawer-summary-item">
      <span>{label}</span>
      <strong>{value == null || value === '' ? '—' : value}</strong>
    </div>
  );
}

type EmployeeAction = 'leave' | 'offboarding' | 'ai' | null;

function EmployeeRequestActions({ employee }: { employee: Employee }) {
  const { t } = useTranslation();
  const hrEmail = useAuth((state) => state.user?.email);
  const queryClient = useQueryClient();
  const [action, setAction] = useState<EmployeeAction>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const leaveTypes = useQuery({
    queryKey: ['leave-types'],
    queryFn: () => collection<LeaveType>('/api/leave/types/'),
    enabled: action === 'leave',
  });

  const createLeave = useMutation({
    mutationFn: (body: object) =>
      request('/api/leave/requests/on-behalf/', {
        method: 'POST',
        body: JSON.stringify(body),
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['leave'] });
      queryClient.invalidateQueries({ queryKey: ['leave-balances'] });
      setAction(null);
      setNotice('leaveRequestCreated');
    },
  });
  const createOffboarding = useMutation({
    mutationFn: (body: object) =>
      request('/api/offboarding/processes/', {
        method: 'POST',
        body: JSON.stringify(body),
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['offboarding'] });
      setAction(null);
      setNotice('offboardingStarted');
    },
  });
  const submitAiRequest = useMutation({
    mutationFn: (body: object) => {
      if (!hrEmail) {
        throw new Error('The signed-in HR account does not have an email address.');
      }
      return request('/api/recruitment/emails/import/', {
        method: 'POST',
        body: JSON.stringify({ ...body, sender: hrEmail, recipient: hrEmail }),
      });
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['emails'] });
      setAction(null);
      setNotice('aiRequestQueued');
    },
  });

  if (employee.status !== 'ACTIVE') return null;

  function chooseAction(next: Exclude<EmployeeAction, null>) {
    setAction(next);
    setNotice(null);
    createLeave.reset();
    createOffboarding.reset();
    submitAiRequest.reset();
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    if (action === 'leave') {
      createLeave.mutate({
        employee_id: employee.id,
        leave_type: form.get('leave_type'),
        start_date: form.get('start_date'),
        end_date: form.get('end_date'),
        reason: form.get('reason'),
      });
    } else if (action === 'offboarding') {
      createOffboarding.mutate({
        employee_id: employee.id,
        notification_date: form.get('notification_date'),
        last_working_day: form.get('last_working_day'),
        reason: form.get('reason'),
      });
    } else if (action === 'ai') {
      const classification = String(form.get('classification_hint'));
      const description = String(form.get('body') || '');
      const fullName = `${employee.first_name} ${employee.last_name}`;
      submitAiRequest.mutate({
        subject: `HR-assisted request for ${fullName}`,
        body: `Employee: ${fullName}\nEmployee email: ${employee.email}\n\nHR-provided request:\n${description}`,
        employee_id: employee.id,
        classification_hint: classification,
        force_hr_review: true,
      });
    }
  }

  const isPending = createLeave.isPending || createOffboarding.isPending || submitAiRequest.isPending;

  return (
    <section className="drawer-section employee-profile-actions">
      <span>{t('proposedActions')}</span>
      <p>{t('employeeActionsDescription')}</p>
      <div className="employee-action-buttons">
        <Button type="button" variant="secondary" onClick={() => chooseAction('leave')}>
          {t('createLeaveRequest')}
        </Button>
        <Button type="button" variant="secondary" onClick={() => chooseAction('offboarding')}>
          {t('startOffboarding')}
        </Button>
        <Button type="button" variant="secondary" onClick={() => chooseAction('ai')}>
          {t('aiAssistedRequest')}
        </Button>
      </div>
      {notice && <p className="success-message">{t(notice)}</p>}
      {action && (
        <form className="manual-review-form profile-action-form" onSubmit={submit}>
          <div className="eyebrow">
            {action === 'leave'
              ? t('createLeaveRequest')
              : action === 'offboarding'
                ? t('startOffboarding')
                : t('aiAssistedRequest')}
          </div>
          {action === 'leave' && (
            <>
              {leaveTypes.isLoading && <Loading />}
              {leaveTypes.isError && <Problem error={leaveTypes.error} onRetry={() => leaveTypes.refetch()} />}
              {!leaveTypes.isLoading && !leaveTypes.isError && leaveTypes.data?.length === 0 && (
                <p className="muted">{t('noActiveLeaveTypes')}</p>
              )}
              {!leaveTypes.isLoading && !leaveTypes.isError && (
                <label>
                  {t('leaveType')}
                  <select name="leave_type" required defaultValue="">
                    <option value="" disabled>{t('selectLeaveType')}</option>
                    {leaveTypes.data?.map((leaveType) => (
                      <option key={leaveType.id} value={leaveType.id}>{leaveType.name}</option>
                    ))}
                  </select>
                </label>
              )}
              <div className="form-row">
                <label>{t('startDate')}<input name="start_date" type="date" required /></label>
                <label>{t('endDate')}<input name="end_date" type="date" required /></label>
              </div>
              <label>{t('reason')}<textarea name="reason" rows={2} maxLength={5000} /></label>
              {createLeave.isError && <Problem error={createLeave.error} />}
            </>
          )}
          {action === 'offboarding' && (
            <>
              <div className="form-row">
                <label>{t('noticeDate')}<input name="notification_date" type="date" required /></label>
                <label>{t('lastWorkingDay')}<input name="last_working_day" type="date" required /></label>
              </div>
              <label>{t('reason')}<textarea name="reason" rows={2} maxLength={5000} /></label>
              {createOffboarding.isError && <Problem error={createOffboarding.error} />}
            </>
          )}
          {action === 'ai' && (
            <>
              <p>{t('aiReviewNotice')}</p>
              <label>
                {t('requestType')}
                <select name="classification_hint" defaultValue="LEAVE_REQUEST">
                  <option value="LEAVE_REQUEST">{t('leaveRequest')}</option>
                  <option value="OFFBOARDING">{t('offboarding')}</option>
                </select>
              </label>
              <label>
                {t('requestDetails')}
                <textarea name="body" rows={4} maxLength={10000} required />
              </label>
              {submitAiRequest.isError && <Problem error={submitAiRequest.error} />}
            </>
          )}
          <div className="modal-actions">
            <Button type="button" variant="secondary" disabled={isPending} onClick={() => setAction(null)}>
              {t('cancel')}
            </Button>
            <Button
              type="submit"
              disabled={
                isPending ||
                (action === 'leave' && (
                  leaveTypes.isLoading ||
                  leaveTypes.isError ||
                  leaveTypes.data?.length === 0
                ))
              }
            >
              {isPending ? t('saving') : action === 'ai' ? t('submitForReview') : t('create')}
            </Button>
          </div>
        </form>
      )}
    </section>
  );
}

function EmployeeProfile({ employee }: { employee: Employee }) {
  const { t } = useTranslation();
  const currentYear = new Date().getFullYear();
  const leaveBalances = useQuery({
    queryKey: ['leave-balances', employee.id, currentYear],
    queryFn: () =>
      collection<LeaveBalance>(
        `/api/leave/balances/?year=${currentYear}&employee=${employee.id}&page_size=100`,
      ),
  });
  const balanceRows = leaveBalances.data || [];
  const skills = employee.skills || [];

  return (
    <>
      <div className="drawer-summary">
        <ProfileField label={t('status')} value={employee.status} />
        <ProfileField label={t('department')} value={employee.department} />
        <ProfileField label={t('position')} value={employee.position} />
        <ProfileField label={t('emailAddress')} value={employee.email} />
        <ProfileField label={t('phone')} value={employee.phone} />
      </div>
      <div className="drawer-section">
        <span>{t('leaveBalances')} · {currentYear}</span>
        {leaveBalances.isLoading ? (
          <Loading />
        ) : leaveBalances.isError ? (
          <Problem error={leaveBalances.error} onRetry={() => leaveBalances.refetch()} />
        ) : balanceRows.length > 0 ? (
          <div className="drawer-summary drawer-summary-nested">
            {balanceRows.map((balance) => (
              <ProfileField
                key={balance.id}
                label={`${balance.leave_type_name} · ${t('availableDays')}`}
                value={`${balance.available_days} ${t('days')}`}
              />
            ))}
          </div>
        ) : (
          <p className="muted">{t('noLeaveBalances')}</p>
        )}
      </div>
      {skills.length > 0 && (
        <div className="drawer-section">
          <span>{t('skills')}</span>
          <p>{skills.join(', ')}</p>
        </div>
      )}
      <EmployeeRequestActions employee={employee} />
      <details className="drawer-section drawer-collapsible drawer-section-employment">
        <summary className="drawer-section-heading">
          <span>{t('employmentDetails')}</span>
        </summary>
        <div className="drawer-collapsible-content">
          <div className="drawer-summary drawer-summary-nested">
            <ProfileField label={t('employeeId')} value={employee.employee_number} />
            <ProfileField label={t('employmentType')} value={employee.employment_type} />
            <ProfileField label={t('hireDate')} value={employee.hire_date} />
            <ProfileField label={t('terminationDate')} value={employee.termination_date} />
            <ProfileField label={t('salary')} value={employee.salary} />
            <ProfileField label={t('manager')} value={employee.manager_name} />
            <ProfileField label={t('userEmail')} value={employee.user_email} />
          </div>
        </div>
      </details>
      <CvAttachments attachments={employee.cv_attachments} employeeId={employee.id} />
      <RelatedMessages filter={{ type: 'employee', id: employee.id }} />
    </>
  );
}

function CandidateProfileView({ candidate }: { candidate: CandidateProfile }) {
  const { t } = useTranslation();
  const extracted = candidate.extracted_data || {};
  const skills = extracted.skills || [];
  const languages = extracted.languages || [];
  const experience = extracted.experience || [];
  const education = extracted.education || [];

  return (
    <>
      <div className="drawer-summary">
        <ProfileField label={t('emailAddress')} value={candidate.email} />
        <ProfileField label={t('phone')} value={candidate.phone} />
        <ProfileField label={t('location')} value={candidate.location} />
        <ProfileField label={t('source')} value={candidate.source} />
      </div>
      {candidate.ai_summary && (
        <div className="drawer-section drawer-section-summary">
          <span>{t('profileSummary')}</span>
          <p>{candidate.ai_summary}</p>
        </div>
      )}
      {!!candidate.applications?.length && (
        <div className="drawer-section drawer-section-applications">
          <span>{t('applications')}</span>
          <div className="task-list">
            {candidate.applications.map((application) => (
              <div className="task-item" key={application.id}>
                <span>{application.position_title || t('unassigned')}</span>
                <StatusBadge value={application.status} />
              </div>
            ))}
          </div>
        </div>
      )}
      {!!candidate.notes?.length && (
        <div className="drawer-section drawer-section-notes">
          <span>{t('notes')}</span>
          {candidate.notes.map((note) => (
            <p key={note.id}>{note.content} <small>{note.author_email || 'HR'}</small></p>
          ))}
        </div>
      )}
      <CvAttachments attachments={candidate.cv_attachments} />
      <RelatedMessages filter={{ type: 'candidate', id: candidate.id }} />
      <details className="drawer-section drawer-collapsible drawer-section-profile-details">
        <summary className="drawer-section-heading">
          <span>{t('profileDetails')}</span>
        </summary>
        <div className="drawer-collapsible-content">
          <div className="drawer-summary drawer-summary-nested">
            <ProfileField label={t('linkedin')} value={candidate.linkedin_url} />
            <ProfileField
              label={t('createdAt')}
              value={new Date(candidate.created_at).toLocaleDateString()}
            />
          </div>
          {(skills.length > 0 || languages.length > 0) && (
            <div className="drawer-section">
              {skills.length > 0 && <p><strong>{t('skills')}:</strong> {skills.join(', ')}</p>}
              {languages.length > 0 && <p><strong>{t('languages')}:</strong> {languages.join(', ')}</p>}
            </div>
          )}
          {experience.map((item, index) => (
            <div className="drawer-section" key={`experience-${index}`}>
              <span>{t('experience')}</span>
              <p><strong>{[item.position, item.company].filter(Boolean).join(' · ') || t('notProvided')}</strong></p>
              {(item.start_date || item.end_date) && (
                <p>{[item.start_date, item.end_date].filter(Boolean).join(' — ')}</p>
              )}
              {item.description && <p>{item.description}</p>}
            </div>
          ))}
          {education.map((item, index) => (
            <div className="drawer-section" key={`education-${index}`}>
              <span>{t('education')}</span>
              <p><strong>{[item.degree, item.field_of_study].filter(Boolean).join(' · ') || t('notProvided')}</strong></p>
              {item.institution && <p>{item.institution}</p>}
              {(item.start_date || item.end_date) && (
                <p>{[item.start_date, item.end_date].filter(Boolean).join(' — ')}</p>
              )}
            </div>
          ))}
        </div>
      </details>
    </>
  );
}

function PersonProfileDrawer({ person, onClose }: { person: PersonReference | null; onClose: () => void }) {
  const { t } = useTranslation();
  const employeeId = person?.type === 'employee' ? person.id : null;
  const candidateId = person?.type === 'candidate' ? person.id : null;
  const employee = useQuery({
    queryKey: ['person-profile', 'employee', employeeId],
    queryFn: () => {
      if (employeeId === null) {
        throw new Error('An employee ID is required to load this profile.');
      }
      return request<Employee>(`/api/employees/${employeeId}/`);
    },
    enabled: employeeId !== null,
  });
  const candidate = useQuery({
    queryKey: ['person-profile', 'candidate', candidateId],
    queryFn: () => {
      if (candidateId === null) {
        throw new Error('A candidate ID is required to load this profile.');
      }
      return request<CandidateProfile>(`/api/recruitment/candidates/${candidateId}/`);
    },
    enabled: candidateId !== null,
  });

  if (person?.type === 'employee') {
    const title = employee.data
      ? `${employee.data.first_name} ${employee.data.last_name}`
      : t('employeeProfile');
    return (
      <DetailDrawer open title={title} eyebrow={t('employeeProfile')} onClose={onClose}>
        {employee.isLoading ? <Loading /> : employee.isError ? (
          <Problem error={employee.error} onRetry={() => employee.refetch()} />
        ) : employee.data ? <EmployeeProfile employee={employee.data} /> : null}
      </DetailDrawer>
    );
  }

  if (person?.type === 'candidate') {
    const title = candidate.data
      ? `${candidate.data.first_name} ${candidate.data.last_name}`
      : t('candidateProfile');
    return (
      <DetailDrawer open title={title} eyebrow={t('candidateProfile')} onClose={onClose}>
        {candidate.isLoading ? <Loading /> : candidate.isError ? (
          <Problem error={candidate.error} onRetry={() => candidate.refetch()} />
        ) : candidate.data ? <CandidateProfileView candidate={candidate.data} /> : null}
      </DetailDrawer>
    );
  }

  return null;
}

export function PersonProfileProvider({ children }: { children: ReactNode }) {
  const user = useAuth((state) => state.user);
  const [person, setPerson] = useState<PersonReference | null>(null);
  const openProfile = (reference: PersonReference) => {
    if (user?.role === 'HR_MANAGER') {
      setPerson(reference);
    }
  };

  return (
    <PersonProfileContext.Provider value={openProfile}>
      {children}
      {user?.role === 'HR_MANAGER' && (
        <PersonProfileDrawer person={person} onClose={() => setPerson(null)} />
      )}
    </PersonProfileContext.Provider>
  );
}
