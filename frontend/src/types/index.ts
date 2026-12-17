export interface Location {
  city?: string;
  region?: string;
  region_name?: string;
  country?: string;
  lat?: number;
  lon?: number;
  isp?: string;
  status: string;
}

export interface AlertConfig {
  alert_hours: number;
  warning_hours: number;
}

export interface Client {
  common_name: string;
  real_address: string;
  bytes_received: number;
  bytes_sent: number;
  connected_since: string;
  duration: string;
  hours: number;
  location?: Location;
  status?: 'normal' | 'warning' | 'danger';
}

export interface StatusResponse {
  clients: Client[];
  total_in: number;
  total_out: number;
  timestamp: string;
  config: AlertConfig;
}

export interface ConfigResponse {
  alert_hours: number;
  warning_hours: number;
  authorized_groups: string[];
}

export interface AuthModeResponse {
  auth_mode: string;
  mode_label: string;
  authorized_groups: string[];
}

export interface Route {
  virtual_address: string;
  common_name: string;
  real_address: string;
  last_ref: string;
}

export interface RoutesResponse {
  routes: Route[];
}

export interface KillRequest {
  common_name: string;
}

export interface KillResponse {
  success: boolean;
  message: string;
}

export interface WebSocketMessage {
  type: 'update' | 'error';
  data?: StatusResponse;
  message?: string;
}

export interface GlobalStats {
  id: number;
  timestamp: string;
  bytes_in: number;
  bytes_out: number;
  client_count: number;
}

export interface ClientStats {
  id: number;
  common_name: string;
  timestamp: string;
  bytes_received: number;
  bytes_sent: number;
}

export interface StatsResponse {
  data: GlobalStats[] | ClientStats[];
  range: '24h' | '7d' | '30d';
  start_time: string;
  end_time: string;
}

export interface ConnectionLog {
  id: number;
  common_name: string;
  real_address: string;
  virtual_address: string;
  connected_since: string;
  connected_since_ts: number;
  disconnected_at: string | null;
  bytes_received: number;
  bytes_sent: number;
  created_at: string;
  updated_at: string;
  // Computed fields (calculated in frontend)
  duration?: string;
  status?: 'active' | 'disconnected';
}

export interface ConnectionLogsResponse {
  logs: ConnectionLog[];
  total: number;
  page: number;
  page_size: number;
}

export interface ConnectionLogFilters {
  user?: string;
  start_date?: string;
  end_date?: string;
  ip_address?: string;
}

export interface UserRoute {
  destination: string;
  netmask: string;
  gateway?: string;
}

export interface RegisteredUser {
  filename: string;
  common_name: string;
  enabled: boolean;
  virtual_ip?: string;
  virtual_netmask?: string;
  routes: UserRoute[];
  raw_config?: string;
  file_size?: number;
  last_modified?: string;
}

export interface RegisteredUsersResponse {
  users: RegisteredUser[];
  total: number;
  enabled_count: number;
  disabled_count: number;
  timestamp: string;
  cache_ttl: number;
  limit?: number;
  offset?: number;
}

export interface UserActivity {
  common_name: string;
  total_connections: number;
  active_connections: number;
  total_bytes: number;
  last_seen?: string;
  avg_duration_seconds?: number;
  days_since_last_seen?: number;
}

export interface UserActivityResponse {
  users: UserActivity[];
  total: number;
  range_days: number;
  start_time: string;
  end_time: string;
}
