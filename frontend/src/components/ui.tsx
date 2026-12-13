import type { ButtonHTMLAttributes, ReactNode } from 'react';
import { AlertCircle, LoaderCircle, Inbox, X } from 'lucide-react';
import { ApiError } from '../lib/api/client';
import { useTranslation } from 'react-i18next';
export function Button({ children, variant = 'primary', ...props }: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: 'primary' | 'secondary' | 'quiet' | 'danger' }) { return <button className={`button ${variant}`} {...props}>{children}</button>; }
export function PageHeader({ eyebrow, title, description, action }: { eyebrow?: string; title: string; description?: string; action?: ReactNode }) { return <header className="page-header"><div>{eyebrow && <div className="eyebrow">{eyebrow}</div>}<h1>{title}</h1>{description && <p>{description}</p>}</div>{action && <div>{action}</div>}</header>; }
export function Panel({ children, className = '' }: { children: ReactNode; className?: string }) { return <section className={`panel ${className}`}>{children}</section>; }
export function DetailDrawer({
  open,
  title,
  eyebrow,
  onClose,
  children,
  footer,
}: {
  open: boolean;
  title: string;
  eyebrow?: string;
  onClose: () => void;
  children: ReactNode;
  footer?: ReactNode;
}) {
  if (!open) return null;
  return (
    <div
      className="drawer-backdrop"
      role="presentation"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) onClose();
      }}
    >
      <aside className="detail-drawer" role="dialog" aria-modal="true" aria-label={title}>
        <div className="drawer-header">
          <div>
            {eyebrow && <span className="eyebrow">{eyebrow}</span>}
            <h2>{title}</h2>
          </div>
          <button className="icon-button" type="button" aria-label="Close details" onClick={onClose}>
            <X size={16} />
          </button>
        </div>
        <div className="drawer-body">{children}</div>
        {footer && <div className="drawer-footer">{footer}</div>}
      </aside>
    </div>
  );
}
export function StatusBadge({ value }: { value?: string }) {
  const { t } = useTranslation();
  const s = (value || 'unknown').toLowerCase();
  const keyMap: Record<string, string> = {
    'in-progress': 'inProgress',
    'needs-review': 'needsReview',
  };
  const key = keyMap[s] || s.replaceAll('-', '');
  const label = t(key, { defaultValue: s.replaceAll('_', ' ').replaceAll('-', ' ') });
  return <span className={`badge ${s.replaceAll('_', '-')}`}>{label}</span>;
}

export function Problem({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  const { t } = useTranslation();
  const e = error instanceof ApiError ? error.problem : undefined;
  const title = e?.title || t('noData');
  const detail = e?.detail || (error instanceof Error ? error.message : t('tryAgain'));
  return <div className="problem"><AlertCircle size={20}/><div><b>{title}</b><p>{detail}</p>{e?.errors?.map((item, i) => <p className="field-error" key={i}>{item.pointer ? `${item.pointer}: ` : ''}{item.detail}</p>)}</div>{onRetry && <Button variant="secondary" onClick={onRetry}>{t('tryAgain')}</Button>}</div>;
}

export function Loading() {
  const { t } = useTranslation();
  return <div className="loading"><LoaderCircle className="spin" size={20}/> {t('loading')}</div>;
}
export function Empty({
  title = 'No records found',
  description = 'There is nothing to show here yet.',
  icon,
  action,
}: {
  title?: string;
  description?: string;
  icon?: ReactNode;
  action?: ReactNode;
}) {
  const { t } = useTranslation();
  return (
    <div className="empty-state">
      <div className="empty-state-icon">{icon || <Inbox size={20} />}</div>
      <h3>{title || t('noData')}</h3>
      <p>{description}</p>
      {action}
    </div>
  );
}
export function DataTable({
  headers,
  children,
  empty,
  emptyTitle,
  emptyDescription,
}: {
  headers: string[];
  children: ReactNode;
  empty?: boolean;
  emptyTitle?: string;
  emptyDescription?: string;
}) {
  return (
    <div className="table-wrap">
      <table>
        <thead><tr>{headers.map((h) => <th key={h}>{h}</th>)}</tr></thead>
        <tbody>
          {empty
            ? <tr><td colSpan={headers.length}><Empty title={emptyTitle} description={emptyDescription} /></td></tr>
            : children}
        </tbody>
      </table>
    </div>
  );
}
