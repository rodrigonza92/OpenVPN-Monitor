import { useState, useEffect, useCallback, useRef, MouseEvent, ChangeEvent } from 'react';
import {
  Box,
  Paper,
  Typography,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  TablePagination,
  ToggleButtonGroup,
  ToggleButton,
  Chip,
  CircularProgress,
  Alert,
} from '@mui/material';
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  Cell,
} from 'recharts';
import { UserActivity as UserActivityType } from '../types';
import { formatBytes, formatDurationSeconds } from '../utils/formatters';
import { apiService } from '../services/api';

type RangeOption = 7 | 30 | 90 | 365;

const RANGE_LABELS: Record<RangeOption, string> = {
  7: '7 Days',
  30: '30 Days',
  90: '90 Days',
  365: '1 Year',
};

const CHART_COLORS = ['#1A5FA8', '#4A85D0', '#6AAC2A', '#E8A020', '#D94F4F', '#8BC455', '#4F8A1A', '#134A85', '#FFB74D', '#E57373'];

function getActivityColor(days?: number): 'success' | 'warning' | 'error' {
  if (days === undefined || days === null) return 'success';
  if (days >= 90) return 'error';
  if (days >= 30) return 'warning';
  return 'success';
}

function getActivityLabel(days?: number): string {
  if (days === undefined || days === null) return 'No data';
  if (days === 0) return 'Today';
  if (days === 1) return 'Yesterday';
  return `${days} days ago`;
}

export function UserActivity() {
  const [data, setData] = useState<UserActivityType[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [range, setRange] = useState<RangeOption>(30);
  const [page, setPage] = useState(0);
  const [rowsPerPage, setRowsPerPage] = useState(50);

  const abortRef = useRef<AbortController | null>(null);

  const fetchData = useCallback(async () => {
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    setLoading(true);
    setError(null);

    try {
      const response = await apiService.getUserActivity(range, 500, controller.signal);
      setData(response.users);
      setTotal(response.total);
    } catch (err: any) {
      if (err?.name === 'CanceledError' || err?.code === 'ERR_CANCELED') return;
      setError('Failed to fetch user activity data');
      console.error('Error fetching user activity:', err);
    } finally {
      setLoading(false);
    }
  }, [range]);

  useEffect(() => {
    fetchData();
    return () => abortRef.current?.abort();
  }, [fetchData]);

  const handleRangeChange = (_event: React.MouseEvent<HTMLElement>, newRange: RangeOption | null) => {
    if (newRange !== null) {
      setRange(newRange);
    }
  };

  const chartData = [...data]
    .sort((a, b) => b.total_connections - a.total_connections)
    .slice(0, 10)
    .map(u => ({
      name: u.common_name,
      connections: u.total_connections,
    }))
    .reverse();

  const paginatedData = data.slice(page * rowsPerPage, page * rowsPerPage + rowsPerPage);

  const totalConnections = data.reduce((sum, u) => sum + u.total_connections, 0);
  const activeUsers = data.filter(u => u.total_connections > 0).length;
  const staleUsers = data.filter(u => (u.days_since_last_seen ?? 999) >= 90).length;

  const handleChangePage = (_event: MouseEvent<HTMLButtonElement> | null, newPage: number) => {
    setPage(newPage);
  };

  const handleChangeRowsPerPage = (event: ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => {
    setRowsPerPage(parseInt(event.target.value, 10));
    setPage(0);
  };

  return (
    <Box>
      <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', mb: 2, ml: 2, mr: 2 }}>
        <Typography variant="h6">Usage Analytics</Typography>
        <ToggleButtonGroup
          value={range}
          exclusive
          onChange={handleRangeChange}
          size="small"
        >
          {(Object.entries(RANGE_LABELS) as [string, string][]).map(([value, label]) => (
            <ToggleButton key={value} value={Number(value)}>
              {label}
            </ToggleButton>
          ))}
        </ToggleButtonGroup>
      </Box>

      <Box sx={{ display: 'flex', gap: 2, mb: 2, ml: 2, flexWrap: 'wrap' }}>
        <Chip label={`${total} users in period`} color="info" size="small" />
        <Chip label={`${totalConnections} total connections`} color="primary" size="small" />
        <Chip label={`${activeUsers} active users`} color="success" size="small" />
        <Chip label={`${staleUsers} stale (90d+)`} color="error" size="small" />
      </Box>

      {error && (
        <Alert severity="error" sx={{ mb: 2, ml: 2, mr: 2 }}>
          {error}
        </Alert>
      )}

      {loading && data.length === 0 ? (
        <Box sx={{ display: 'flex', justifyContent: 'center', p: 4 }}>
          <CircularProgress />
        </Box>
      ) : data.length === 0 ? (
        <Paper sx={{ p: 4, textAlign: 'center' }}>
          <Typography variant="body1" color="text.secondary">
            No connection data available for this period
          </Typography>
        </Paper>
      ) : (
        <>
          <Paper sx={{ mb: 2, p: 2, position: 'relative' }}>
            {loading && (
              <Box
                sx={{
                  position: 'absolute',
                  top: 0, left: 0, right: 0, bottom: 0,
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  bgcolor: 'rgba(255, 255, 255, 0.8)',
                  zIndex: 1,
                  borderRadius: 1,
                }}
              >
                <CircularProgress size={40} />
              </Box>
            )}
            <Typography variant="subtitle2" gutterBottom color="text.secondary">
              Top 10 Users by Connections
            </Typography>
            <ResponsiveContainer width="100%" height={300}>
              <BarChart data={chartData} layout="vertical" margin={{ top: 5, right: 30, left: 100, bottom: 5 }}>
                <CartesianGrid strokeDasharray="3 3" />
                <XAxis type="number" />
                <YAxis type="category" dataKey="name" tick={{ fontSize: 12 }} width={90} />
                <Tooltip formatter={(value) => [value ?? 0, 'Connections']} />
                <Bar dataKey="connections" radius={[0, 4, 4, 0]}>
                  {chartData.map((_entry, index) => (
                    <Cell key={`cell-${index}`} fill={CHART_COLORS[index % CHART_COLORS.length]} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </Paper>

          <TableContainer component={Paper}>
            <Table size="small">
              <TableHead>
                <TableRow>
                  <TableCell>User</TableCell>
                  <TableCell align="right">Connections</TableCell>
                  <TableCell align="right">Active Now</TableCell>
                  <TableCell>Last Seen</TableCell>
                  <TableCell align="right">Avg Duration</TableCell>
                  <TableCell align="right">Total Traffic</TableCell>
                </TableRow>
              </TableHead>
              <TableBody>
                {paginatedData.map((user) => (
                  <TableRow key={user.common_name} hover>
                    <TableCell>
                      <Typography variant="body2" sx={{ fontWeight: 'medium' }}>
                        {user.common_name}
                      </Typography>
                    </TableCell>
                    <TableCell align="right">
                      <Typography variant="body2">
                        {user.total_connections}
                      </Typography>
                    </TableCell>
                    <TableCell align="right">
                      {user.active_connections > 0 ? (
                        <Chip label={user.active_connections} color="success" size="small" />
                      ) : (
                        <Typography variant="body2" color="text.secondary">-</Typography>
                      )}
                    </TableCell>
                    <TableCell>
                      {user.last_seen ? (
                        <Chip
                          label={getActivityLabel(user.days_since_last_seen)}
                          color={getActivityColor(user.days_since_last_seen)}
                          size="small"
                        />
                      ) : (
                        <Typography variant="body2" color="text.secondary">Never</Typography>
                      )}
                    </TableCell>
                    <TableCell align="right">
                      {user.avg_duration_seconds ? (
                        <Typography variant="body2">
                          {formatDurationSeconds(user.avg_duration_seconds)}
                        </Typography>
                      ) : (
                        <Typography variant="body2" color="text.secondary">-</Typography>
                      )}
                    </TableCell>
                    <TableCell align="right">
                      <Typography variant="body2" sx={{ fontFamily: 'monospace' }}>
                        {formatBytes(user.total_bytes)}
                      </Typography>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </TableContainer>
          <TablePagination
            component="div"
            count={total}
            page={page}
            onPageChange={handleChangePage}
            rowsPerPage={rowsPerPage}
            onRowsPerPageChange={handleChangeRowsPerPage}
            rowsPerPageOptions={[25, 50, 100]}
            labelRowsPerPage="Rows per page"
            showFirstButton
            showLastButton
          />
        </>
      )}
    </Box>
  );
}
