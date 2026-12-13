import { useRef, useState } from 'react';
import type { FormEvent } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ArrowUpRight, Mail, RefreshCw, UploadCloud } from 'lucide-react';

import { request, upload } from '../../lib/api/client';
import { Button, PageHeader, Panel, Problem } from '../../components/ui';
import { useTranslation } from 'react-i18next';

interface GmailStatus {
  connected: boolean;
  email: string | null;
  last_synced_at: string | null;
  _links?: Record<string, { href: string; method?: string }>;
}

interface OutlookStatus {
  connected: boolean;
  email: string | null;
  last_synced_at: string | null;
  _links?: Record<string, { href: string; method?: string }>;
}

export function UploadsPage() {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const fileRef = useRef<HTMLInputElement>(null);
  const [manualMode, setManualMode] = useState<'TEXT' | 'FILE'>('TEXT');

  const gmail = useQuery({
    queryKey: ['gmail-status'],
    queryFn: () => request<GmailStatus>('/api/integrations/gmail/status/'),
  });

  const connect = useMutation({
    mutationFn: () =>
      request<{ authorization_url: string }>(
        gmail.data?._links?.connect?.href || '/api/integrations/gmail/connect/',
      ),
    onSuccess: (result) => window.location.assign(result.authorization_url),
  });

  const sync = useMutation({
    mutationFn: () =>
      request<{ detail: string }>(
        gmail.data?._links?.sync?.href || '/api/integrations/gmail/sync/',
        { method: gmail.data?._links?.sync?.method || 'POST' },
      ),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['gmail-status'] }),
  });

  const disconnect = useMutation({
    mutationFn: () =>
      request<{ detail: string }>(
        gmail.data?._links?.disconnect?.href || '/api/integrations/gmail/disconnect/',
        { method: gmail.data?._links?.disconnect?.method || 'POST' },
      ),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['gmail-status'] }),
  });
  const outlook = useQuery({
    queryKey: ['outlook-status'],
    queryFn: () => request<OutlookStatus>('/api/integrations/outlook/status/'),
  });
  const connectOutlook = useMutation({
    mutationFn: () =>
      request<{ authorization_url: string }>(
        outlook.data?._links?.connect?.href || '/api/integrations/outlook/connect/',
      ),
    onSuccess: (result) => window.location.assign(result.authorization_url),
  });
  const syncOutlook = useMutation({
    mutationFn: () =>
      request<{ detail: string }>(
        outlook.data?._links?.sync?.href || '/api/integrations/outlook/sync/',
        { method: outlook.data?._links?.sync?.method || 'POST' },
      ),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['outlook-status'] }),
  });
  const disconnectOutlook = useMutation({
    mutationFn: () =>
      request<{ detail: string }>(
        outlook.data?._links?.disconnect?.href || '/api/integrations/outlook/disconnect/',
        { method: outlook.data?._links?.disconnect?.method || 'POST' },
      ),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['outlook-status'] }),
  });

  const manualImport = useMutation({
    mutationFn: (formData: FormData) =>
      upload<{ detail: string; email_id: string; task_id: string }>(
        '/api/recruitment/emails/import/',
        formData,
      ),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['emails'] });
      if (fileRef.current) fileRef.current.value = '';
    },
  });

  function submitManual(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    if (!String(form.get('sender') || '').trim()) form.delete('sender');
    manualImport.mutate(form);
  }

  return (
    <>
      <PageHeader
        eyebrow={t('requestIntake')}
        title={t('uploads')}
        description={t('uploadsDescription')}
      />

      <div className="upload-provider-grid">
        <Panel className="upload-provider-card">
          <div className="upload-provider-heading">
            <div className="integration-icon"><Mail size={21} /></div>
            <div>
              <span className="eyebrow">{t('emailProvider')}</span>
              <h2>Gmail</h2>
            </div>
            {gmail.data?.connected && <span className="badge active">{t('connected')}</span>}
          </div>
          {gmail.isLoading ? (
            <div className="muted">{t('checkingConnection')}</div>
          ) : gmail.isError ? (
            <Problem error={gmail.error} />
          ) : (
            <>
              <p>
                {gmail.data?.connected
                  ? t('connectedAs', { email: gmail.data.email })
                  : t('connectGmailDescription')}
              </p>
              <p className="muted">{t('emailSyncHistoryHelp')}</p>
              {gmail.data?.last_synced_at && (
                <small className="muted">
                  {t('lastSynchronized')} {new Date(gmail.data.last_synced_at).toLocaleString()}
                </small>
              )}
              <div className="upload-provider-actions">
                {gmail.data?.connected ? (
                  <>
                    <Button variant="secondary" disabled={sync.isPending} onClick={() => sync.mutate()}>
                      <RefreshCw size={15} /> {sync.isPending ? t('syncing') : t('syncNow')}
                    </Button>
                    <Button
                      variant="danger"
                      disabled={disconnect.isPending}
                      onClick={() => {
                        if (confirm(`Disconnect ${gmail.data?.email}? Previously imported messages will remain.`)) {
                          disconnect.mutate();
                        }
                      }}
                    >
                      {t('disconnect')}
                    </Button>
                  </>
                ) : (
                  <Button disabled={connect.isPending} onClick={() => connect.mutate()}>
                    {connect.isPending ? t('connecting') : t('connectGmail')} <ArrowUpRight size={15} />
                  </Button>
                )}
              </div>
            </>
          )}
        </Panel>

        <Panel className="upload-provider-card">
          <div className="upload-provider-heading">
            <div className="integration-icon"><Mail size={21} /></div>
            <div>
              <span className="eyebrow">{t('emailProvider')}</span>
              <h2>Microsoft Outlook</h2>
            </div>
            {outlook.data?.connected && <span className="badge active">{t('connected')}</span>}
          </div>
          {outlook.isLoading ? (
            <div className="muted">{t('checkingConnection')}</div>
          ) : outlook.isError ? (
            <Problem error={outlook.error} />
          ) : (
            <>
              <p>
                {outlook.data?.connected
                  ? `Connected as ${outlook.data.email}`
                  : 'Connect Microsoft 365 or Outlook to import inbox messages.'}
              </p>
              <p className="muted">{t('emailSyncHistoryHelp')}</p>
              {outlook.data?.last_synced_at && (
                <small className="muted">
                  Last synchronized {new Date(outlook.data.last_synced_at).toLocaleString()}
                </small>
              )}
              <div className="upload-provider-actions">
                {outlook.data?.connected ? (
                  <>
                    <Button variant="secondary" disabled={syncOutlook.isPending} onClick={() => syncOutlook.mutate()}>
                      <RefreshCw size={15} /> {syncOutlook.isPending ? 'Syncing…' : 'Sync now'}
                    </Button>
                    <Button
                      variant="danger"
                      disabled={disconnectOutlook.isPending}
                      onClick={() => {
                        if (confirm(`Disconnect ${outlook.data?.email}? Previously imported messages will remain.`)) {
                          disconnectOutlook.mutate();
                        }
                      }}
                    >
                      Disconnect
                    </Button>
                  </>
                ) : (
                  <Button disabled={connectOutlook.isPending} onClick={() => connectOutlook.mutate()}>
                    {connectOutlook.isPending ? 'Connecting…' : 'Connect Outlook'} <ArrowUpRight size={15} />
                  </Button>
                )}
              </div>
            </>
          )}
        </Panel>
      </div>

      <Panel className="manual-upload-panel">
        <div className="manual-upload-heading">
          <div className="integration-icon"><UploadCloud size={21} /></div>
          <div>
            <span className="eyebrow">MANUAL INTAKE</span>
            <h2>Add a request manually</h2>
          </div>
        </div>

        <div className="tabs inbox-tabs">
          <button className={manualMode === 'TEXT' ? 'tab active' : 'tab'} onClick={() => setManualMode('TEXT')}>Text request</button>
          <button className={manualMode === 'FILE' ? 'tab active' : 'tab'} onClick={() => setManualMode('FILE')}>Upload file</button>
        </div>

        <form className="manual-upload-form" onSubmit={submitManual}>
          <div className="form-row">
            <label>
              Subject
              <input name="subject" maxLength={500} placeholder="e.g. Leave request or resignation" />
            </label>
            <label>
              Request type
              <select name="classification_hint" defaultValue="UNKNOWN">
                <option value="UNKNOWN">Detect automatically</option>
                <option value="APPLICATION">Application</option>
                <option value="LEAVE_REQUEST">Leave request</option>
                <option value="OFFBOARDING">Offboarding</option>
                <option value="FOLLOW_UP">Follow-up</option>
                <option value="INTERVIEW">Interview</option>
                <option value="OTHER">Other</option>
              </select>
            </label>
          </div>
          <label>
            {t('manualSenderEmail')}
            <input
              type="email"
              name="sender"
              placeholder="employee@company.com"
            />
            <small className="muted">{t('manualSenderEmailHelp')}</small>
          </label>
          {manualMode === 'TEXT' ? (
            <label>
              Request text
              <textarea name="body" rows={7} required placeholder="Paste or type the HR request here…" />
            </label>
          ) : (
            <label className="upload-drop-zone">
              <UploadCloud size={22} />
              <b>Choose a PDF, DOCX, or TXT file</b>
              <span>Maximum individual file size should be configured by the server.</span>
              <input ref={fileRef} name="file" type="file" accept=".pdf,.docx,.txt" required />
            </label>
          )}
          {manualImport.isError && <Problem error={manualImport.error} />}
          {manualImport.isSuccess && (
            <div className="success-message">{manualImport.data.detail}</div>
          )}
          <div className="modal-actions">
            <Button type="submit" disabled={manualImport.isPending}>
              {manualImport.isPending ? 'Processing…' : 'Submit for processing'}
            </Button>
          </div>
        </form>
      </Panel>
    </>
  );
}
