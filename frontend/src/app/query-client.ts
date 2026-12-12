import { QueryClient } from '@tanstack/react-query';
import { ApiError } from '../lib/api/client';
export const queryClient = new QueryClient({ defaultOptions: { queries: { staleTime: 20_000, retry: (n, error) => error instanceof ApiError && (error.problem.status || 500) >= 500 && n < 1, refetchOnWindowFocus: false } } });
