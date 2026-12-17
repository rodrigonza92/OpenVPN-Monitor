import { useState, useEffect, useCallback, useRef } from 'react';
import { RegisteredUsersResponse } from '../types';
import { apiService } from '../services/api';

interface UseRegisteredUsersOptions {
  filters?: {
    status?: 'enabled' | 'disabled' | 'all';
    search?: string;
  };
  page?: number;
  pageSize?: number;
  sortBy?: string;
  sortOrder?: string;
  autoRefresh?: boolean;
  refreshInterval?: number;
}

export function useRegisteredUsers(options?: UseRegisteredUsersOptions) {
  const [users, setUsers] = useState<RegisteredUsersResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const optionsRef = useRef(options);
  optionsRef.current = options;

  const fetchUsers = useCallback(async (forceRefresh = false) => {
    const controller = new AbortController();

    try {
      setLoading(true);
      setError(null);
      const currentFilters = optionsRef.current?.filters;
      const currentPage = optionsRef.current?.page ?? 0;
      const currentPageSize = optionsRef.current?.pageSize ?? 100;
      const sortBy = optionsRef.current?.sortBy ?? 'common_name';
      const sortOrder = optionsRef.current?.sortOrder ?? 'asc';

      const data = await apiService.getRegisteredUsers({
        ...currentFilters,
        refresh: forceRefresh,
        limit: currentPageSize,
        offset: currentPage * currentPageSize,
        sort_by: sortBy,
        sort_order: sortOrder,
      }, controller.signal);

      setUsers(data);
    } catch (err: any) {
      if (err?.name === 'CanceledError' || err?.code === 'ERR_CANCELED') return;

      if (err?.response?.status === 429) {
        setError('Too many requests. Please wait a moment.');
        console.warn('Rate limited:', err);
      } else {
        setError('Failed to fetch registered users');
        console.error('Error fetching registered users:', err);
      }
    } finally {
      setLoading(false);
    }

    return () => controller.abort();
  }, []);

  const status = options?.filters?.status;
  const search = options?.filters?.search;
  const page = options?.page;
  const pageSize = options?.pageSize;
  const sortBy = options?.sortBy;
  const sortOrder = options?.sortOrder;
  const autoRefresh = options?.autoRefresh;
  const refreshInterval = options?.refreshInterval;

  useEffect(() => {
    const cancel = fetchUsers();

    const shouldAutoRefresh = autoRefresh !== false;
    const interval = refreshInterval || 5 * 60 * 1000;

    let intervalId: ReturnType<typeof setInterval> | null = null;
    if (shouldAutoRefresh) {
      intervalId = setInterval(() => {
        fetchUsers();
      }, interval);
    }

    return () => {
      cancel.then(fn => fn?.());
      if (intervalId) {
        clearInterval(intervalId);
      }
    };
  }, [fetchUsers, status, search, page, pageSize, sortBy, sortOrder, autoRefresh, refreshInterval]);

  return {
    users,
    loading,
    error,
    refetch: (forceRefresh = false) => fetchUsers(forceRefresh),
  };
}
