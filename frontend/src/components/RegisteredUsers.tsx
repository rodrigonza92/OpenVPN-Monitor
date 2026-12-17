import {
  Paper,
  Box,
  Typography,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  Chip,
  IconButton,
  TextField,
  Select,
  MenuItem,
  FormControl,
  InputLabel,
  Button,
  CircularProgress,
  Alert,
  Dialog,
  DialogTitle,
  DialogContent,
  DialogActions,
  Tooltip,
  SelectChangeEvent,
  TableSortLabel,
  TablePagination,
} from '@mui/material';
import {
  Refresh as RefreshIcon,
  Search as SearchIcon,
  Code as CodeIcon,
} from '@mui/icons-material';
import { useState, useMemo, ChangeEvent, MouseEvent } from 'react';
import { useRegisteredUsers } from '../hooks/useRegisteredUsers';
import { useDebounce } from '../hooks/useDebounce';
import { RegisteredUser } from '../types';
import { formatBytes } from '../utils/formatters';

type SortField = 'common_name' | 'enabled' | 'virtual_ip' | 'file_size' | 'last_modified' | 'routes_count';
type SortOrder = 'asc' | 'desc';

export function RegisteredUsers() {
  const [searchTerm, setSearchTerm] = useState('');
  const [statusFilter, setStatusFilter] = useState<'all' | 'enabled' | 'disabled'>('all');
  const [page, setPage] = useState(0);
  const [rowsPerPage, setRowsPerPage] = useState(100);
  const [rawConfigOpen, setRawConfigOpen] = useState(false);
  const [selectedUser, setSelectedUser] = useState<RegisteredUser | null>(null);
  const [sortField, setSortField] = useState<SortField>('common_name');
  const [sortOrder, setSortOrder] = useState<SortOrder>('asc');

  const debouncedSearch = useDebounce(searchTerm, 300);

  const { users, loading, error, refetch } = useRegisteredUsers({
    filters: { status: statusFilter === 'all' ? undefined : statusFilter, search: debouncedSearch || undefined },
    page,
    pageSize: rowsPerPage,
    sortBy: sortField,
    sortOrder,
    autoRefresh: true,
    refreshInterval: 24 * 60 * 60 * 1000,
  });

  const handleRefresh = () => {
    refetch(true);
  };

  const handleSearch = (event: ChangeEvent<HTMLInputElement>) => {
    setPage(0);
    setSearchTerm(event.target.value);
  };

  const handleStatusFilter = (event: SelectChangeEvent<'all' | 'enabled' | 'disabled'>) => {
    setPage(0);
    setStatusFilter(event.target.value as 'all' | 'enabled' | 'disabled');
  };

  const handleChangePage = (_event: MouseEvent<HTMLButtonElement> | null, newPage: number) => {
    setPage(newPage);
  };

  const handleChangeRowsPerPage = (event: ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => {
    setRowsPerPage(parseInt(event.target.value, 10));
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

  const handleViewRawConfig = (user: RegisteredUser) => {
    setSelectedUser(user);
    setRawConfigOpen(true);
  };

  const handleCloseRawConfig = () => {
    setRawConfigOpen(false);
    setSelectedUser(null);
  };

  const cacheMinutes = useMemo(() => {
    if (!users) return 0;
    const expiresAt = new Date(users.timestamp).getTime() + users.cache_ttl * 1000;
    return Math.max(0, Math.floor((expiresAt - Date.now()) / 60000));
  }, [users]);

  if (loading && !users) {
    return (
      <Box sx={{ display: 'flex', justifyContent: 'center', p: 4 }}>
        <CircularProgress />
      </Box>
    );
  }

  if (error) {
    return <Alert severity="error">{error}</Alert>;
  }

  return (
    <Box>
      <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', mb: 2, ml:2, mr:2 }}>
        <Typography variant="h6">Registered Users</Typography>
        <Box sx={{ display: 'flex', gap: 2, alignItems: 'center', flexWrap: 'wrap' }}>
          {users && (
            <>
              <Chip
                label={`${users.enabled_count} Enabled`}
                color="success"
                size="small"
              />
              <Chip
                label={`${users.disabled_count} Disabled`}
                color="error"
                size="small"
              />
              <Chip
                label={`${users.total} Total`}
                color="info"
                size="small"
              />
            </>
          )}
        </Box>
      </Box>

      <Box sx={{ display: 'flex', gap: 2, mb: 2, flexWrap: 'wrap', ml:2 }}>
        <TextField
          size="small"
          placeholder="Search users..."
          value={searchTerm}
          onChange={handleSearch}
          slotProps={{
            input: {
              startAdornment: <SearchIcon sx={{ mr: 1, color: 'text.secondary' }} />,
            },
          }}
          sx={{ minWidth: 250, maxWidth: 400, flexGrow: 1 }}
        />
        <FormControl size="small" sx={{ minWidth: 150 }}>
          <InputLabel>Status</InputLabel>
          <Select value={statusFilter} onChange={handleStatusFilter} label="Status">
            <MenuItem value="all">All</MenuItem>
            <MenuItem value="enabled">Enabled</MenuItem>
            <MenuItem value="disabled">Disabled</MenuItem>
          </Select>
        </FormControl>
        <Tooltip title="Refresh">
          <IconButton onClick={handleRefresh} disabled={loading}>
            <RefreshIcon />
          </IconButton>
        </Tooltip>
      </Box>

      {users && users.users.length === 0 ? (
        <Paper sx={{ p: 4, textAlign: 'center' }}>
          <Typography variant="body1" color="text.secondary">
            No registered users found
          </Typography>
        </Paper>
      ) : (
        <Box sx={{ position: 'relative' }}>
          {loading && users && (
            <Box
              sx={{
                position: 'absolute',
                top: 0,
                left: 0,
                right: 0,
                bottom: 0,
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                bgcolor: 'rgba(255, 255, 255, 0.8)',
                zIndex: 1,
              }}
            >
              <CircularProgress size={40} />
            </Box>
          )}
          <TableContainer component={Paper}>
            <Table size="small">
              <TableHead>
                <TableRow>
                  <TableCell>
                    <TableSortLabel
                      active={sortField === 'common_name'}
                      direction={sortField === 'common_name' ? sortOrder : 'asc'}
                      onClick={() => handleSort('common_name')}
                    >
                      Common Name
                    </TableSortLabel>
                  </TableCell>
                  <TableCell>
                    <TableSortLabel
                      active={sortField === 'enabled'}
                      direction={sortField === 'enabled' ? sortOrder : 'asc'}
                      onClick={() => handleSort('enabled')}
                    >
                      Status
                    </TableSortLabel>
                  </TableCell>
                  <TableCell>
                    <TableSortLabel
                      active={sortField === 'virtual_ip'}
                      direction={sortField === 'virtual_ip' ? sortOrder : 'asc'}
                      onClick={() => handleSort('virtual_ip')}
                    >
                      Virtual IP
                    </TableSortLabel>
                  </TableCell>
                  <TableCell>
                    <TableSortLabel
                      active={sortField === 'routes_count'}
                      direction={sortField === 'routes_count' ? sortOrder : 'asc'}
                      onClick={() => handleSort('routes_count')}
                    >
                      Routes
                    </TableSortLabel>
                  </TableCell>
                  <TableCell align="right">
                    <TableSortLabel
                      active={sortField === 'file_size'}
                      direction={sortField === 'file_size' ? sortOrder : 'asc'}
                      onClick={() => handleSort('file_size')}
                    >
                      File Size
                    </TableSortLabel>
                  </TableCell>
                  <TableCell align="right">
                    <TableSortLabel
                      active={sortField === 'last_modified'}
                      direction={sortField === 'last_modified' ? sortOrder : 'asc'}
                      onClick={() => handleSort('last_modified')}
                    >
                      Last Modified
                    </TableSortLabel>
                  </TableCell>
                  <TableCell align="center">Actions</TableCell>
                </TableRow>
              </TableHead>
              <TableBody>
                {users?.users?.map((user) => (
                  <TableRow key={user.filename} hover>
                    <TableCell>
                      <Typography variant="body2" sx={{ fontWeight: 'medium' }}>
                        {user.common_name}
                      </Typography>
                      {user.filename !== user.common_name && (
                        <Typography variant="caption" color="text.secondary" sx={{ display: 'block' }}>
                          {user.filename}
                        </Typography>
                      )}
                    </TableCell>
                    <TableCell>
                      <Chip
                        label={user.enabled ? 'Enabled' : 'Disabled'}
                        color={user.enabled ? 'success' : 'error'}
                        size="small"
                      />
                    </TableCell>
                    <TableCell>
                      {user.virtual_ip ? (
                        <Typography variant="body2" sx={{ fontFamily: 'monospace' }}>
                          {user.virtual_ip}
                        </Typography>
                      ) : (
                        <Typography variant="body2" color="text.secondary">
                          -
                        </Typography>
                      )}
                    </TableCell>
                    <TableCell>
                      {user.routes.length > 0 ? (
                        <Chip
                          label={`${user.routes.length} route${user.routes.length > 1 ? 's' : ''}`}
                          size="small"
                          variant="outlined"
                        />
                      ) : (
                        <Typography variant="body2" color="text.secondary">
                          -
                        </Typography>
                      )}
                    </TableCell>
                    <TableCell align="right">
                      {user.file_size ? formatBytes(user.file_size) : '-'}
                    </TableCell>
                    <TableCell align="right">
                      {user.last_modified ? (
                        <Typography variant="caption">
                          {new Date(user.last_modified).toLocaleString()}
                        </Typography>
                      ) : (
                        '-'
                      )}
                    </TableCell>
                    <TableCell align="center">
                      {user.raw_config && (
                        <Tooltip title="View Configuration">
                          <IconButton
                            size="small"
                            onClick={() => handleViewRawConfig(user)}
                          >
                            <CodeIcon fontSize="small" />
                          </IconButton>
                        </Tooltip>
                      )}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </TableContainer>

          {users && (
            <Box sx={{ mt: 2, display: 'flex', justifyContent: 'space-between', alignItems: 'center', ml:2, mr:2, flexWrap: 'wrap', gap: 1 }}>
              <Typography variant="caption" color="text.secondary">
                Last updated: {new Date(users.timestamp).toLocaleString()}
                {' | '}Cache expires in ~{cacheMinutes} minutes
              </Typography>
              <Typography variant="caption" color="text.secondary">
                Showing {page * rowsPerPage + 1}-{page * rowsPerPage + users.users.length} of {users.total} users
              </Typography>
            </Box>
          )}

          {users && (
            <TablePagination
              component="div"
              count={users.total}
              page={page}
              onPageChange={handleChangePage}
              rowsPerPage={rowsPerPage}
              onRowsPerPageChange={handleChangeRowsPerPage}
              rowsPerPageOptions={[25, 50, 100]}
              labelRowsPerPage="Rows per page"
              showFirstButton
              showLastButton
            />
          )}
        </Box>
      )}

      <Dialog
        open={rawConfigOpen}
        onClose={handleCloseRawConfig}
        maxWidth="md"
        fullWidth
      >
        <DialogTitle>
          Configuration: {selectedUser?.common_name}
        </DialogTitle>
        <DialogContent>
          {selectedUser?.raw_config && (
            <Box
              component="pre"
              sx={{
                p: 2,
                bgcolor: 'grey.900',
                color: 'grey.100',
                borderRadius: 1,
                overflow: 'auto',
                maxHeight: 400,
                fontSize: '0.875rem',
                fontFamily: 'monospace',
              }}
            >
              {selectedUser.raw_config}
            </Box>
          )}
        </DialogContent>
        <DialogActions>
          <Button onClick={handleCloseRawConfig}>Close</Button>
        </DialogActions>
      </Dialog>
    </Box>
  );
}
