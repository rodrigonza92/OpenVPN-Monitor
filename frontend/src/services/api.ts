import axios from 'axios';
import { StatusResponse, RoutesResponse, KillRequest, KillResponse, StatsResponse, ConnectionLogsResponse, ConnectionLogFilters, ConfigResponse, AuthModeResponse, RegisteredUsersResponse, UserActivityResponse } from '../types';
import { authService } from './auth';

// Use relative URL for Docker/network access (nginx proxy handles routing)
// Fallback to localhost for local development
const API_BASE_URL = import.meta.env.VITE_API_URL || '';

// The API reports an expired session through an event instead of navigating:
// App.tsx owns the visible message and the logout, so the React tree stays
// mounted and a full page reload is avoided.
export const AUTH_EXPIRED_EVENT = 'openvpn-monitor:auth-expired';

export const ACCESS_DENIED_MESSAGE =
  'Access denied. You do not have permission to access this resource. ' +
  'Please contact your administrator if you believe this is an error.';


const api = axios.create({
  baseURL: `${API_BASE_URL}/api`,
  // The session travels in the HttpOnly `ovpn_session` cookie, so every
  // request must send (and accept) cookies for this origin.
  withCredentials: true,
  headers: {
    'Content-Type': 'application/json',
  },
});

const CSRF_COOKIE_NAME = 'ovpn_csrf';
export const CSRF_TOKEN_HEADER = 'X-CSRF-Token';
const MUTATING_METHODS = new Set(['post', 'put', 'patch', 'delete']);

// Double-submit CSRF: the `ovpn_csrf` cookie is readable by the page (no
// HttpOnly) and mutating requests must echo its value in a header.
export function getCsrfToken(): string | null {
  const cookie = document.cookie
    .split(';')
    .map((part) => part.trim())
    .find((part) => part.startsWith(`${CSRF_COOKIE_NAME}=`));
  return cookie ? decodeURIComponent(cookie.slice(CSRF_COOKIE_NAME.length + 1)) : null;
}

// Mutating requests echo the CSRF cookie value; the browser never holds the
// JWT, so no Authorization header is attached.
api.interceptors.request.use(
  (config) => {
    const method = (config.method ?? 'get').toLowerCase();
    if (MUTATING_METHODS.has(method)) {
      const csrfToken = getCsrfToken();
      if (csrfToken) {
        config.headers[CSRF_TOKEN_HEADER] = csrfToken;
      }
    }
    return config;
  },
  (error) => {
    return Promise.reject(error);
  }
);

// Add response interceptor to handle 401 and 403 errors
api.interceptors.response.use(
  (response) => response,
  (error) => {
    if (axios.isAxiosError(error)) {
      if (error.response?.status === 401) {
        authService.logout();
        window.dispatchEvent(new Event(AUTH_EXPIRED_EVENT));
      }
      if (error.response?.status === 403) {
        // Surface the reason to the caller so the component can render it;
        // the axios error (and its response) is preserved for other consumers.
        error.message = ACCESS_DENIED_MESSAGE;
      }
    }
    return Promise.reject(error);
  }
);

export const apiService = {
  async getConfig(): Promise<ConfigResponse> {
    const response = await api.get<ConfigResponse>('/config');
    return response.data;
  },

  async getAuthMode(): Promise<AuthModeResponse> {
    const response = await api.get<AuthModeResponse>('/auth/mode');
    return response.data;
  },

  async getStatus(): Promise<StatusResponse> {
    const response = await api.get<StatusResponse>('/status');
    return response.data;
  },

  async getRoutes(): Promise<RoutesResponse> {
    const response = await api.get<RoutesResponse>('/routes');
    return response.data;
  },

  async killClient(request: KillRequest): Promise<KillResponse> {
    const response = await api.post<KillResponse>('/kill', request);
    return response.data;
  },

  // Stats endpoints
  async getGlobalStats(range: '24h' | '7d' | '30d' = '24h'): Promise<StatsResponse> {
    const response = await api.get<StatsResponse>('/stats/global', { params: { range } });
    return response.data;
  },

  async getClientStats(commonName: string, range: '24h' | '7d' | '30d' = '24h'): Promise<StatsResponse> {
    const response = await api.get<StatsResponse>(`/stats/client/${commonName}`, { params: { range } });
    return response.data;
  },

  // Connection logs endpoints
  async getConnectionLogs(
    filters: ConnectionLogFilters,
    page: number = 0,
    pageSize: number = 50
  ): Promise<ConnectionLogsResponse> {
    const params = {
      ...filters,
      limit: pageSize,
      offset: page * pageSize
    };
    const response = await api.get<ConnectionLogsResponse>('/logs/connections', { params });
    return response.data;
  },

  async exportConnectionLogs(filters: ConnectionLogFilters): Promise<Blob> {
    const response = await api.get('/logs/connections/export', {
      params: filters,
      responseType: 'blob'
    });
    return response.data;
  },

  async getRegisteredUsers(
    filters?: {
      status?: 'enabled' | 'disabled' | 'all';
      search?: string;
      refresh?: boolean;
      limit?: number;
      offset?: number;
      sort_by?: string;
      sort_order?: string;
    },
    signal?: AbortSignal
  ): Promise<RegisteredUsersResponse> {
    const params = filters || {};
    const response = await api.get<RegisteredUsersResponse>('/users', { params, signal });
    return response.data;
  },

  async getUserActivity(
    range?: number,
    limit?: number,
    signal?: AbortSignal
  ): Promise<UserActivityResponse> {
    const response = await api.get<UserActivityResponse>('/users/activity', {
      params: { range, limit },
      signal,
    });
    return response.data;
  },
};

export default apiService;
