import { useAuth } from '../../features/auth/store';
import type { ApiProblem, Collection, Link } from './types';
const base = (import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000').replace(/\/$/, '');
export class ApiError extends Error { problem: ApiProblem; constructor(problem: ApiProblem) { super(problem.detail || problem.title || 'The request failed.'); this.problem = problem; } }
let refreshing: Promise<boolean> | null = null;
async function refreshAccess() { const { refresh, setTokens, clear } = useAuth.getState(); if (!refresh) return false; if (!refreshing) refreshing = fetch(`${base}/api/accounts/token/refresh/`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ refresh }) }).then(async (r) => { if (!r.ok) throw new Error('refresh failed'); const data = await r.json(); setTokens(data.access, refresh); return true; }).catch(() => { clear(); return false; }).finally(() => { refreshing = null; }); return refreshing; }
export async function request<T>(pathOrLink: string | Link, options: RequestInit = {}, retry = true): Promise<T> {
  const href = typeof pathOrLink === 'string' ? pathOrLink : pathOrLink.href;
  const url = href.startsWith('http') ? href : `${base}${href.startsWith('/') ? '' : '/'}${href}`;
  const method = options.method || (typeof pathOrLink === 'string' ? 'GET' : pathOrLink.method || 'GET');
  const token = useAuth.getState().access;
  const response = await fetch(url, { ...options, method, headers: { Accept: 'application/json, application/problem+json', ...(options.body ? { 'Content-Type': 'application/json' } : {}), ...(token ? { Authorization: `Bearer ${token}` } : {}), ...options.headers } });
  if (response.status === 401 && retry && await refreshAccess()) return request(pathOrLink, options, false);
  if (!response.ok) { let body: ApiProblem; try { body = await response.json(); } catch { body = { title: response.statusText || 'Request failed', status: response.status }; } throw new ApiError(body); }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}
export async function collection<T>(path: string): Promise<T[]> { const data = await request<Collection<T> | T[]>(path); return Array.isArray(data) ? data : (data.items || data.results || []); }

export async function upload<T>(path: string, formData: FormData, retry = true): Promise<T> {
  const url = `${base}${path.startsWith('/') ? '' : '/'}${path}`;
  const token = useAuth.getState().access;
  const response = await fetch(url, {
    method: 'POST',
    headers: {
      Accept: 'application/json, application/problem+json',
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: formData,
  });
  if (response.status === 401 && retry && await refreshAccess()) {
    return upload<T>(path, formData, false);
  }
  if (!response.ok) {
    let body: ApiProblem;
    try {
      body = await response.json();
    } catch {
      body = { title: response.statusText || 'Upload failed', status: response.status };
    }
    throw new ApiError(body);
  }
  return response.json() as Promise<T>;
}
