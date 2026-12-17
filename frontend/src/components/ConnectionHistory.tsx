import { useState, useEffect, useMemo } from 'react';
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
  TextField,
  Button,
  Grid,
  Chip,
  IconButton,
  CircularProgress,
  Alert,
  TableSortLabel
} from '@mui/material';
import { Download as DownloadIcon, Refresh as RefreshIcon, Clear as ClearIcon } from '@mui/icons-material';
import { apiService } from '../services/api';
import { ConnectionLogsResponse, ConnectionLogFilters } from '../types';
import { formatBytes, formatDurationFromUnix, getSessionStatus, downloadCSV } from '../utils/formatters';

type SortField = 'common_name' | 'real_address' | 'virtual_address' |
                'connected_since_ts' | 'bytes_received' | 'bytes_sent' |
                'disconnected_at';
type SortOrder = 'asc' | 'desc';

export function ConnectionHistory() {
  const [data, setData] = useState<ConnectionLogsResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [page, setPage] = useState(0);
  const [rowsPerPage, setRowsPerPage] = useState(50);

  // Sort states
  const [sortField, setSortField] = useState<SortField>('connected_since_ts');
  const [sortOrder, setSortOrder] = useState<SortOrder>('desc');

  // Filter states
  const [filters, setFilters] = useState<ConnectionLogFilters>({});
  const [userFilter, setUserFilter] = useState('');
  const [startDate, setStartDate] = useState('');
  const [endDate, setEndDate] = useState('');
  const [ipFilter, setIpFilter] = useState('');

  const fetchLogs = async (currentPage: number = page) => {
    setLoading(true);
    setError(null);
    try {
      const response = await apiService.getConnectionLogs(filters, currentPage, rowsPerPage);
      setData(response);
    } catch (err) {
      setError('Failed to fetch connection logs');
      console.error('Error fetching connection logs:', err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchLogs(0);
  }, [filters, rowsPerPage]);

  const handleApplyFilters = () => {
    const newFilters: ConnectionLogFilters = {};
    if (userFilter.trim()) {
      newFilters.user = userFilter.trim();
    }
    if (startDate) {
      newFilters.start_date = startDate;
    }
    if (endDate) {
      newFilters.end_date = endDate;
    }
    if (ipFilter.trim()) {
      newFilters.ip_address = ipFilter.trim();
    }
    setFilters(newFilters);
    setPage(0);
  };

  const handleClearFilters = () => {
    setUserFilter('');
    setStartDate('');
    setEndDate('');
    setIpFilter('');
    setFilters({});
    setPage(0);
  };

  const handleExportCSV = async () => {
    try {
      const blob = await apiService.exportConnectionLogs(filters);
      const filename = `connection_logs_${new Date().toISOString().split('T')[0]}.csv`;
      downloadCSV(blob, filename);
    } catch (err) {
      setError('Failed to export connection logs');
      console.error('Error exporting connection logs:', err);
    }
  };

  const handleChangePage = (_event: unknown, newPage: number) => {
    setPage(newPage);
    fetchLogs(newPage);
  };

  const handleChangeRowsPerPage = (event: React.ChangeEvent<HTMLInputElement>) => {
    const newRowsPerPage = parseInt(event.target.value, 10);
    setRowsPerPage(newRowsPerPage);
    setPage(0);
  };

  const handleSort = (field: SortField) => {
    if (sortField === field) {
      setSortOrder(sortOrder === 'asc' ? 'desc' : 'asc');
    } else {
      setSortField(field);
      setSortOrder('asc');
    }
  };

  const sortedLogs = useMemo(() => {
    if (!data) return [];
    
    return [...data.logs].sort((a, b) => {
      // Primary sort: Status (active first)
      const aStatus = getSessionStatus(a.disconnected_at);
      const bStatus = getSessionStatus(b.disconnected_at);
      
      // Active connections come first
      if (aStatus === 'active' && bStatus === 'disconnected') return -1;
      if (aStatus === 'disconnected' && bStatus === 'active') return 1;
      
      // Secondary sort: Selected field
      let aVal: any = a[sortField];
      let bVal: any = b[sortField];
      
      // Handle null values for disconnected_at
      if (aVal === null) aVal = '';
      if (bVal === null) bVal = '';
      
      if (aVal < bVal) return sortOrder === 'asc' ? -1 : 1;
      if (aVal > bVal) return sortOrder === 'asc' ? 1 : -1;
      return 0;
    });
  }, [data, sortField, sortOrder]);

  const getStatusColor = (status: 'active' | 'disconnected') => {
    return status === 'active' ? 'success' : 'default';
  };

  const getStatusLabel = (status: 'active' | 'disconnected') => {
    return status === 'active' ? 'Connected now' : 'Disconnected';
  };

  return (
    <Box>
      <Typography variant="h4" gutterBottom sx={{ ml: 2 }}>
        Connection History
      </Typography>

      {/* Filters */}
      <Paper sx={{ p: 2, mb: 2 }}>
        <Typography variant="h6" gutterBottom>
          Filters
        </Typography>
        <Grid container spacing={2} sx={{ alignItems: 'center' }}>
          <Grid size={{ xs: 12, sm: 6, md: 3 }}>
            <TextField
              fullWidth
              label="User"
              value={userFilter}
              onChange={(e) => setUserFilter(e.target.value)}
              placeholder="Username"
              size="small"
            />
          </Grid>
          <Grid size={{ xs: 12, sm: 6, md: 3 }}>
            <TextField
              fullWidth
              label="IP Address"
              value={ipFilter}
              onChange={(e) => setIpFilter(e.target.value)}
              placeholder="192.168.1.1"
              size="small"
            />
          </Grid>
          <Grid size={{ xs: 12, sm: 6, md: 2 }}>
            <TextField
              fullWidth
              label="Start Date"
              type="date"
              value={startDate}
              onChange={(e) => setStartDate(e.target.value)}
              slotProps={{ inputLabel: { shrink: true } }}
              size="small"
            />
          </Grid>
          <Grid size={{ xs: 12, sm: 6, md: 2 }}>
            <TextField
              fullWidth
              label="End Date"
              type="date"
              value={endDate}
              onChange={(e) => setEndDate(e.target.value)}
              slotProps={{ inputLabel: { shrink: true } }}
              size="small"
            />
          </Grid>
          <Grid size={{ xs: 12, sm: 6, md: 2 }}>
            <Box sx={{ display: 'flex', gap: 1 }}>
              <Button
                variant="contained"
                onClick={handleApplyFilters}
                fullWidth
              >
                Apply
              </Button>
              <IconButton onClick={handleClearFilters} size="small">
                <ClearIcon />
              </IconButton>
            </Box>
          </Grid>
        </Grid>
      </Paper>

      {/* Action Buttons */}
      <Box sx={{ mb: 2, display: 'flex', gap: 2,ml: 2 }}>
        <Button
          variant="outlined"
          startIcon={<RefreshIcon />}
          onClick={() => fetchLogs(page)}
          disabled={loading}
        >
          Refresh
        </Button>
        <Button
          variant="contained"
          startIcon={<DownloadIcon />}
          onClick={handleExportCSV}
          disabled={loading || !data || data.logs.length === 0}
        >
          Export CSV
        </Button>
      </Box>

      {/* Error Alert */}
      {error && (
        <Alert severity="error" sx={{ mb: 2 }}>
          {error}
        </Alert>
      )}

      {/* Data Table */}
      <Paper>
        {loading && !data ? (
          <Box sx={{ display: 'flex', justifyContent: 'center', p: 3 }}>
            <CircularProgress />
          </Box>
        ) : data && data.logs.length > 0 ? (
          <>
            <TableContainer>
              <Table>
                <TableHead>
                  <TableRow>
                    <TableCell>
                      <TableSortLabel
                        active={sortField === 'common_name'}
                        direction={sortOrder}
                        onClick={() => handleSort('common_name')}
                      >
                        User
                      </TableSortLabel>
                    </TableCell>
                    <TableCell>
                      <TableSortLabel
                        active={sortField === 'real_address'}
                        direction={sortOrder}
                        onClick={() => handleSort('real_address')}
                      >
                        Real Address
                      </TableSortLabel>
                    </TableCell>
                    <TableCell>
                      <TableSortLabel
                        active={sortField === 'virtual_address'}
                        direction={sortOrder}
                        onClick={() => handleSort('virtual_address')}
                      >
                        Virtual Address
                      </TableSortLabel>
                    </TableCell>
                    <TableCell>
                      <TableSortLabel
                        active={sortField === 'connected_since_ts'}
                        direction={sortOrder}
                        onClick={() => handleSort('connected_since_ts')}
                      >
                        Connected Since
                      </TableSortLabel>
                    </TableCell>
                    <TableCell>
                      <TableSortLabel
                        active={sortField === 'disconnected_at'}
                        direction={sortOrder}
                        onClick={() => handleSort('disconnected_at')}
                      >
                        Duration
                      </TableSortLabel>
                    </TableCell>
                    <TableCell>
                      <TableSortLabel
                        active={sortField === 'bytes_received'}
                        direction={sortOrder}
                        onClick={() => handleSort('bytes_received')}
                      >
                        Bytes Received
                      </TableSortLabel>
                    </TableCell>
                    <TableCell>
                      <TableSortLabel
                        active={sortField === 'bytes_sent'}
                        direction={sortOrder}
                        onClick={() => handleSort('bytes_sent')}
                      >
                        Bytes Sent
                      </TableSortLabel>
                    </TableCell>
                    <TableCell>
                      <TableSortLabel
                        active={sortField === 'disconnected_at'}
                        direction={sortOrder}
                        onClick={() => handleSort('disconnected_at')}
                      >
                        Status
                      </TableSortLabel>
                    </TableCell>
                  </TableRow>
                </TableHead>
                <TableBody>
                  {sortedLogs.map((log) => {
                    const status = getSessionStatus(log.disconnected_at);
                    const duration = formatDurationFromUnix(log.connected_since_ts, log.disconnected_at);
                    return (
                      <TableRow key={log.id} hover>
                        <TableCell>{log.common_name}</TableCell>
                        <TableCell>{log.real_address}</TableCell>
                        <TableCell>{log.virtual_address}</TableCell>
                        <TableCell>
                          {new Date(log.connected_since_ts * 1000).toLocaleString()}
                        </TableCell>
                        <TableCell>
                          {status === 'active' ? 'Connected now' : duration}
                        </TableCell>
                        <TableCell>{formatBytes(log.bytes_received)}</TableCell>
                        <TableCell>{formatBytes(log.bytes_sent)}</TableCell>
                        <TableCell>
                          <Chip
                            label={getStatusLabel(status)}
                            color={getStatusColor(status)}
                            size="small"
                            sx={{...(status === 'disconnected' && {color: 'white'})}}
                          />
                        </TableCell>
                      </TableRow>
                    );
                  })}
                </TableBody>
              </Table>
            </TableContainer>
            <TablePagination
              rowsPerPageOptions={[10, 25, 50, 100]}
              component="div"
              count={data.total}
              rowsPerPage={rowsPerPage}
              page={page}
              onPageChange={handleChangePage}
              onRowsPerPageChange={handleChangeRowsPerPage}
              labelRowsPerPage="Rows per page"
              labelDisplayedRows={({ from, to, count }) =>
                `${from}-${to} of ${count !== -1 ? count : `more than ${to}`}`
              }
            />
          </>
        ) : (
          <Box sx={{ p: 3, textAlign: 'center' }}>
            <Typography variant="body1" color="text.secondary">
              No connection records found
            </Typography>
          </Box>
        )}
      </Paper>
    </Box>
  );
}
