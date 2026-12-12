import { create } from 'zustand';
import { persist } from 'zustand/middleware';
import type { User } from '../../lib/api/types';
interface AuthState { access: string | null; refresh: string | null; user: User | null; setTokens: (access: string, refresh: string) => void; setUser: (user: User | null) => void; clear: () => void; }
export const useAuth = create<AuthState>()(persist((set) => ({ access: null, refresh: null, user: null, setTokens: (access, refresh) => set({ access, refresh }), setUser: (user) => set({ user }), clear: () => set({ access: null, refresh: null, user: null }) }), { name: 'heima-session', partialize: (s) => ({ access: s.access, refresh: s.refresh, user: s.user }) }));
