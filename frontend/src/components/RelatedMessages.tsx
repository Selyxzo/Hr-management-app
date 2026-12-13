import { createContext, useContext, useEffect, useRef, useState, type FormEvent, type ReactNode } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { request, upload } from '../lib/api/client';
import type { Collection, RecruitmentEmail } from '../lib/api/types';
import { useAuth } from '../features/auth/store';
import { Button, DetailDrawer, Loading, Problem } from './ui';

export type MessageFilter =
  | { type: 'application'; id: string }
  | { type: 'candidate'; id: string }
  | { type: 'employee'; id: number }
  | { type: 'workflow'; workflowType: 'LEAVE_REQUEST' | 'OFFBOARDING'; id: string };

const MessagePreviewContext = createContext<((messageId: string) => void) | null>(null);

function useMessagePreview() {
  const openMessage = useContext(MessagePreviewContext);
  if (!openMessage) {
    throw new Error('RecruitmentMessageProvider is missing.');
  }
  return openMessage;
}

function MessagePreviewDrawer({
  messageId,
  onClose,
}: {
  messageId: string | null;
  onClose: () => void;
}) {
  const { t } = useTranslation();
  const message = useQuery({
    queryKey: ['recruitment-email-detail', messageId],
    queryFn: () => {
      if (!messageId) {
        throw new Error('A message ID is required.');
      }
      return request<RecruitmentEmail>(`/api/recruitment/emails/${messageId}/`);
    },
    enabled: messageId !== null,
  });

  return (
    <DetailDrawer
      open={messageId !== null}
      title={message.data?.subject || t('noSubject')}
      eyebrow={t('messagePreview')}
      onClose={onClose}
    >
      {message.isLoading ? <Loading /> : message.isError ? (
        <Problem error={message.error} onRetry={() => message.refetch()} />
      ) : message.data ? (
        <>
          <div className="drawer-summary">
            <div className="drawer-summary-item">
              <span>{t('messageFrom')}</span>
              <strong>{message.data.sender}</strong>
            </div>
            <div className="drawer-summary-item">
              <span>{t('messageTo')}</span>
              <strong>{message.data.recipient || '—'}</strong>
            </div>
            <div className="drawer-summary-item">
              <span>{t('receivedAt')}</span>
              <strong>{new Date(message.data.received_at).toLocaleString()}</strong>
            </div>
          </div>
          <div className="drawer-section drawer-section-message-body">
            <span>{t('messageBody')}</span>
            <p className="email-body">{message.data.body || t('noMessageBody')}</p>
          </div>
          {!!message.data.attachments?.length && (
            <div className="drawer-section drawer-section-attachments">
              <span>{t('attachments')}</span>
              <div className="task-list">
                {message.data.attachments.map((attachment) => (
                  <div className="task-item" key={attachment.id}>
                    <a href={attachment.file || undefined} target="_blank" rel="noreferrer">
                      {attachment.original_filename}
                    </a>
                    <span>{attachment.attachment_type}</span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </>
      ) : null}
    </DetailDrawer>
  );
}

export function RecruitmentMessageProvider({ children }: { children: ReactNode }) {
  const user = useAuth((state) => state.user);
  const [messageId, setMessageId] = useState<string | null>(null);

  return (
    <MessagePreviewContext.Provider value={(id) => setMessageId(id)}>
      {children}
      {user?.role === 'HR_MANAGER' && (
        <MessagePreviewDrawer messageId={messageId} onClose={() => setMessageId(null)} />
      )}
    </MessagePreviewContext.Provider>
  );
}

export function RelatedMessages({ filter }: { filter: MessageFilter }) {
  const { t } = useTranslation();
  const user = useAuth((state) => state.user);
  const openMessage = useMessagePreview();
  const [page, setPage] = useState(1);
  const pageSize = 8;
  const filterKey = JSON.stringify(filter);
  useEffect(() => setPage(1), [filterKey]);

  const messages = useQuery({
    queryKey: ['related-messages', filter, page],
    queryFn: () => {
      const params = new URLSearchParams({
        page: String(page),
        page_size: String(pageSize),
      });
      if (filter.type === 'workflow') {
        params.set('workflow_type', filter.workflowType);
        params.set('workflow_record_id', filter.id);
      } else {
        params.set(filter.type, String(filter.id));
      }
      return request<Collection<RecruitmentEmail>>(
        `/api/recruitment/emails/?${params.toString()}`,
      );
    },
    enabled: user?.role === 'HR_MANAGER',
  });
  const rows = messages.data?.results || [];
  const totalPages = Math.max(1, Math.ceil((messages.data?.count || 0) / pageSize));

  if (user?.role !== 'HR_MANAGER') {
    return null;
  }

  return (
    <details className="drawer-section drawer-collapsible drawer-section-messages">
      <summary className="drawer-section-heading">
        <span>{t('messageHistory')}</span>
        {messages.data && <span className="message-count">{messages.data.count || 0}</span>}
      </summary>
      <div className="drawer-collapsible-content">
        {messages.isLoading ? <Loading /> : messages.isError ? (
          <Problem error={messages.error} onRetry={() => messages.refetch()} />
        ) : rows.length === 0 ? (
          <p>{t('noRelatedMessages')}</p>
        ) : (
          <>
            <div className="task-list">
              {rows.map((email) => (
                <div className="task-item" key={email.id}>
                  <div className="related-message-copy">
                    <strong>{email.subject || t('noSubject')}</strong>
                    <small>
                      {email.sender} · {new Date(email.received_at).toLocaleString()}
                    </small>
                  </div>
                  <Button type="button" variant="secondary" onClick={() => openMessage(email.id)}>
                    {t('viewMessage')}
                  </Button>
                </div>
              ))}
            </div>
            {totalPages > 1 && (
              <nav className="pagination" aria-label={t('messageHistory')}>
                <Button
                  type="button"
                  variant="secondary"
                  disabled={!messages.data?.previous || messages.isFetching}
                  onClick={() => setPage((current) => Math.max(1, current - 1))}
                >
                  {t('previous')}
                </Button>
                <span>{t('page')} {page} {t('of')} {totalPages}</span>
                <Button
                  type="button"
                  variant="secondary"
                  disabled={!messages.data?.next || messages.isFetching}
                  onClick={() => setPage((current) => current + 1)}
                >
                  {t('next')}
                </Button>
              </nav>
            )}
          </>
        )}
      </div>
    </details>
  );
}

export function CvAttachments({
  attachments,
  employeeId,
}: {
  attachments?: RecruitmentEmail['attachments'];
  employeeId?: number;
}) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const fileInput = useRef<HTMLInputElement>(null);
  const [uploaded, setUploaded] = useState(false);
  const uploadCv = useMutation({
    mutationFn: (formData: FormData) => {
      if (employeeId === undefined) {
        throw new Error('An employee is required to upload a CV.');
      }
      return upload(
        `/api/employees/${employeeId}/cv-attachments/`,
        formData,
      );
    },
    onSuccess: () => {
      if (employeeId !== undefined) {
        queryClient.invalidateQueries({
          queryKey: ['person-profile', 'employee', employeeId],
        });
      }
      if (fileInput.current) fileInput.current.value = '';
      setUploaded(true);
    },
  });

  function submitUpload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setUploaded(false);
    uploadCv.mutate(new FormData(event.currentTarget));
  }

  return (
    <div className="drawer-section drawer-section-cv">
      <span>{t('cvDocuments')}</span>
      {attachments?.length ? (
        <div className="task-list">
          {attachments.map((attachment) => (
            <div
              className="task-item"
              key={`${attachment.file || ''}-${attachment.id}-${attachment.original_filename}`}
            >
              <a className="cv-file-link" href={attachment.file || undefined} target="_blank" rel="noreferrer">
                {attachment.original_filename}
              </a>
              <small>{new Date(attachment.created_at).toLocaleDateString()}</small>
            </div>
          ))}
        </div>
      ) : (
        <p>{t('noCvOnFile')}</p>
      )}
      {employeeId !== undefined && (
        <form className="employee-cv-upload" onSubmit={submitUpload}>
          <label>
            {t('chooseCvFile')}
            <input
              ref={fileInput}
              name="file"
              type="file"
              accept=".pdf,.docx,.txt"
              required
              onChange={() => {
                setUploaded(false);
                uploadCv.reset();
              }}
            />
          </label>
          <small className="muted">{t('cvUploadHelp')}</small>
          {uploadCv.isError && <Problem error={uploadCv.error} />}
          {uploaded && <p className="success-message">{t('cvUploadSuccess')}</p>}
          <Button type="submit" disabled={uploadCv.isPending}>
            {uploadCv.isPending ? t('uploadingCv') : t('attachCv')}
          </Button>
        </form>
      )}
    </div>
  );
}
