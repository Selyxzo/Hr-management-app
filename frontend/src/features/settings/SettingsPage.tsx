
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  ArrowUpRight,
  Mail,
  RefreshCw,
  ShieldCheck,
} from 'lucide-react';

import { request } from '../../lib/api/client';
import {
  Button,
  PageHeader,
  Panel,
  Problem,
} from '../../components/ui';

interface GmailStatus {
  connected: boolean;
  email: string | null;
  last_synced_at: string | null;
  _links?: Record<string, { href: string; method?: string }>;
}

export function SettingsPage() {
  const qc = useQueryClient();

  const q = useQuery({
    queryKey: ['gmail-status'],
    queryFn: () => request<GmailStatus>('/api/integrations/gmail/status/'),
  });

  const sync = useMutation({
    mutationFn: () =>
      request<{ detail: string }>(
        q.data?._links?.sync?.href || '/api/integrations/gmail/sync/',
        {
          method: q.data?._links?.sync?.method || 'POST',
        },
      ),
    onSuccess: () =>
      qc.invalidateQueries({ queryKey: ['gmail-status'] }),
  });

  const disconnect = useMutation({
    mutationFn: () =>
      request<{ detail: string }>(
        q.data?._links?.disconnect?.href ||
          '/api/integrations/gmail/disconnect/',
        {
          method: q.data?._links?.disconnect?.method || 'POST',
        },
      ),
    onSuccess: () =>
      qc.invalidateQueries({ queryKey: ['gmail-status'] }),
  });

  const connect = useMutation({
    mutationFn: () =>
      request<{ authorization_url: string }>(
        q.data?._links?.connect?.href ||
          '/api/integrations/gmail/connect/',
      ),
    onSuccess: (r) => {
      window.location.assign(r.authorization_url);
    },
  });

  return (
    <>
      <PageHeader
        eyebrow="WORKSPACE PREFERENCES"
        title="Settings"
        description="Manage integrations connected to your people workflows."
      />

      <Panel className="settings-card">
        <div className="integration-icon">
          <Mail size={21} />
        </div>

        <div className="integration-copy">
          <span className="eyebrow">EMAIL INTEGRATION</span>

          <h2>Gmail</h2>

          <p>
            Import recruiting messages and let the backend process
            them in the background.
          </p>

          {q.data?.connected ? (
            <div className="connected-line">
              <ShieldCheck size={16} />
              Connected as <b>{q.data.email}</b>
            </div>
          ) : (
            <div className="muted">
              Gmail has not been connected.
            </div>
          )}

          {q.data?.last_synced_at && (
            <small className="muted">
              Last synchronized{' '}
              {new Date(q.data.last_synced_at).toLocaleString()}
            </small>
          )}

          {q.data?.connected && (
            <small className="muted">
              Disconnecting keeps previously imported emails and
              recruitment records.
            </small>
          )}
        </div>

        <div className="integration-actions">
          {q.data?.connected ? (
            <div className="integration-buttons">
              <Button
                variant="secondary"
                disabled={sync.isPending}
                onClick={() => sync.mutate()}
              >
                <RefreshCw size={15} />
                {sync.isPending ? 'Starting…' : 'Sync now'}
              </Button>

              <Button
                variant="danger"
                disabled={disconnect.isPending}
                onClick={() => {
                  if (
                    confirm(
                      `Disconnect ${q.data?.email}? Previously imported messages will remain in this workspace.`,
                    )
                  ) {
                    disconnect.mutate();
                  }
                }}
              >
                {disconnect.isPending
                  ? 'Disconnecting…'
                  : 'Disconnect account'}
              </Button>
            </div>
          ) : (
            <Button
              disabled={connect.isPending || q.isLoading}
              onClick={() => connect.mutate()}
            >
              {connect.isPending ? 'Connecting…' : 'Connect Gmail'}
              <ArrowUpRight size={15} />
            </Button>
          )}
        </div>

        {q.isError && <Problem error={q.error} />}
        {sync.isError && <Problem error={sync.error} />}
        {connect.isError && <Problem error={connect.error} />}
        {disconnect.isError && <Problem error={disconnect.error} />}

        {sync.isSuccess && (
          <div className="success-message">
            {sync.data.detail}
          </div>
        )}

        {disconnect.isSuccess && (
          <div className="success-message">
            {disconnect.data.detail}
          </div>
        )}
      </Panel>
    </>
  );
}
