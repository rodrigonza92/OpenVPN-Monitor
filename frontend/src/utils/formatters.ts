import { STATUS } from '../theme/colors';

export function formatBytes(bytes: number, precision: number = 2): string {
  const suffixes = ['B', 'KB', 'MB', 'GB', 'TB'];
  let suffixIndex = 0;
  let size = bytes;

  while (size > 1024 && suffixIndex < 4) {
    suffixIndex++;
    size = size / 1024;
  }

  return `${size.toFixed(precision)} ${suffixes[suffixIndex]}`;
}

export function formatLocation(location?: {
  city?: string;
  region?: string;
  region_name?: string;
  country?: string;
}): string {
  if (!location) return 'Unknown';

  const parts: string[] = [];
  if (location.city) parts.push(location.city);
  const region = location.region_name || location.region;
  if (region) parts.push(region);
  if (location.country) parts.push(location.country);

  return parts.length > 0 ? parts.join(', ') : 'Unknown';
}

export function getConnectionStatus(
  hours: number,
  config: { alert_hours: number; warning_hours: number }
): 'normal' | 'warning' | 'danger' {
  if (hours >= config.alert_hours) return 'danger';
  if (hours >= config.warning_hours) return 'warning';
  return 'normal';
}

export function getConnectionStatusColor(status: 'normal' | 'warning' | 'danger'): string {
  switch (status) {
    case 'danger':
      return STATUS.DANGER;
    case 'warning':
      return STATUS.WARNING;
    default:
      return STATUS.NORMAL;
  }
}

export function getSessionStatus(
  disconnectedAt: string | null
): 'active' | 'disconnected' {
  return disconnectedAt ? 'disconnected' : 'active';
}

export function formatDurationFromUnix(
  connectedSinceTs: number,
  disconnectedAt: string | null
): string {
  const start = connectedSinceTs * 1000; // Convert Unix timestamp to milliseconds

  // Parse disconnected_at as UTC to avoid timezone issues
  // The database stores UTC timestamps, but new Date() parses them as local time
  // We need to ensure it's parsed as UTC
  let end: number;
  if (disconnectedAt) {
    // Replace space with 'T' and add 'Z' to ensure UTC parsing
    const utcString = disconnectedAt.replace(' ', 'T') + 'Z';
    end = new Date(utcString).getTime();
  } else {
    end = Date.now();
  }

  const diffMs = end - start;

  const days = Math.floor(diffMs / (1000 * 60 * 60 * 24));
  const hours = Math.floor((diffMs % (1000 * 60 * 60 * 24)) / (1000 * 60 * 60));
  const minutes = Math.floor((diffMs % (1000 * 60 * 60)) / (1000 * 60));
  const seconds = Math.floor((diffMs % (1000 * 60)) / 1000);

  if (days > 0) {
    return `${days}d ${hours}h ${minutes}m`;
  } else if (hours > 0) {
    return `${hours}h ${minutes}m ${seconds}s`;
  } else if (minutes > 0) {
    return `${minutes}m ${seconds}s`;
  } else {
    return `${seconds}s`;
  }
}

export function formatDurationSeconds(totalSeconds: number): string {
  const days = Math.floor(totalSeconds / 86400);
  const hours = Math.floor((totalSeconds % 86400) / 3600);
  const minutes = Math.floor((totalSeconds % 3600) / 60);
  const seconds = Math.floor(totalSeconds % 60);

  if (days > 0) {
    return `${days}d ${hours}h ${minutes}m`;
  } else if (hours > 0) {
    return `${hours}h ${minutes}m ${seconds}s`;
  } else if (minutes > 0) {
    return `${minutes}m ${seconds}s`;
  } else {
    return `${seconds}s`;
  }
}

export function downloadCSV(blob: Blob, filename: string): void {
  const url = window.URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  window.URL.revokeObjectURL(url);
}
