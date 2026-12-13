import { useEffect, useState } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { useAuth } from '../features/auth/store';

const SECTION_QUERY_KEYS: Record<string, string[]> = {
  accounts: ['employees'],
  employees: ['employees', 'dashboard', 'offboarding'],
  recruitment: ['applications', 'candidates', 'positions', 'dashboard'],
  inbox: ['emails', 'applications', 'candidates', 'leave', 'offboarding', 'dashboard'],
  leave: ['leave', 'leave-types', 'leave-balances', 'leave-approval-settings', 'dashboard'],
  settings: ['leave-approval-settings', 'gmail-status', 'outlook-status'],
  offboarding: ['offboarding', 'employees', 'dashboard'],
};

export function useLiveUpdates() {
  const qc = useQueryClient();
  const access = useAuth((state) => state.access);
  const [connected, setConnected] = useState(false);

  useEffect(() => {
    if (!access) {
      setConnected(false);
      return;
    }

    let socket: WebSocket | null = null;
    let reconnectTimer: number | undefined;
    let stopped = false;
    let retryDelay = 1500;

    const connect = () => {
      const apiBase = (import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000').replace(/\/$/, '');
      const wsBase = apiBase.replace(/^http/, 'ws');
      socket = new WebSocket(
        `${wsBase}/ws/hr/?token=${encodeURIComponent(access)}`,
      );

      socket.onopen = () => {
        setConnected(true);
        retryDelay = 1500;
      };

      socket.onclose = () => {
        setConnected(false);
        if (!stopped) {
          reconnectTimer = window.setTimeout(connect, retryDelay);
          retryDelay = Math.min(retryDelay * 2, 30000);
        }
      };

      socket.onerror = () => socket?.close();

      socket.onmessage = (event) => {
        try {
          const update = JSON.parse(event.data) as {
            section: keyof typeof SECTION_QUERY_KEYS;
          };
          const keys = SECTION_QUERY_KEYS[update.section] || [];
          keys.forEach((key) => {
            qc.invalidateQueries({ queryKey: [key] });
          });
        } catch {
          // Ignore malformed live events.
        }
      };
    };

    connect();
    return () => {
      stopped = true;
      if (reconnectTimer) window.clearTimeout(reconnectTimer);
      socket?.close();
    };
  }, [access, qc]);

  return { connected };
}
