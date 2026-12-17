import { useState, useMemo, useEffect } from 'react';
import {
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  Paper,
  Button,
  TextField,
  Dialog,
  DialogActions,
  DialogContent,
  DialogContentText,
  DialogTitle,
  Alert,
  Box,
  Typography,
  Chip,
  TableSortLabel,
  FormControlLabel,
  Checkbox,
  InputAdornment,
  IconButton,
} from '@mui/material';
import { Refresh, Delete, ContentCopy, Search, LocationOn, ShowChart } from '@mui/icons-material';
import { Client, AlertConfig } from '../types';
import { formatBytes, formatLocation, getConnectionStatusColor, getConnectionStatus } from '../utils/formatters';
import apiService from '../services/api';
import { HistoryChart } from './HistoryChart';

interface ClientListProps {
  clients: Client[];
  onRefresh: () => void;
}

type SortField = 'common_name' | 'real_address' | 'bytes_received' | 'bytes_sent' | 'connected_since' | 'duration' | 'hours';
type SortOrder = 'asc' | 'desc';

export function ClientList({ clients, onRefresh }: ClientListProps) {
  const [_selectedClient, _setSelectedClient] = useState<Client | null>(null);
  const [killDialogOpen, setKillDialogOpen] = useState(false);
  const [killMessage, setKillMessage] = useState('');
  const [commonName, setCommonName] = useState('');
  const [sortField, setSortField] = useState<SortField>('common_name');
  const [sortOrder, setSortOrder] = useState<SortOrder>('asc');
  const [showLocation, setShowLocation] = useState(() => sessionStorage.getItem('showLocation') === 'true');
  const [searchFilter, setSearchFilter] = useState('');
  const [selectedClientForChart, setSelectedClientForChart] = useState<Client | null>(null);
  const [chartModalOpen, setChartModalOpen] = useState(false);
  const [alertConfig, setAlertConfig] = useState<AlertConfig>({
    alert_hours: parseInt(import.meta.env.VITE_ALERT_HOURS || ''),
    warning_hours: parseInt(import.meta.env.VITE_WARNING_HOURS || '')
  });

  // Load alert configuration on component mount
  useEffect(() => {
    const loadConfig = async () => {
      try {
        const config = await apiService.getConfig();
        setAlertConfig(config);
      } catch (error) {
        console.error('Failed to load alert config:', error);
        // Keep default values if config fetch fails
      }
    };
    loadConfig();
  }, []);

  useEffect(() => {
  if (!killMessage) return;

  const timer = setTimeout(() => {
    setKillMessage('');
  }, 5000); // desaparecer después de 5 segundos

  return () => clearTimeout(timer);
  }, [killMessage]);

  const handleKill = async () => {
    if (!commonName.trim()) return;

    try {
      const response = await apiService.killClient({ common_name: commonName });
      setKillMessage(response.message);
      setKillDialogOpen(false);
      setCommonName('');
      onRefresh();
    } catch (error) {
      setKillMessage(error instanceof Error ? error.message : 'Failed to kill client');
    }
  };

  const handleCopyCommonName = (cn: string) => {
    navigator.clipboard.writeText(cn);
    setCommonName(cn);
  };

  const handleDoubleClick = (client: Client) => {
    handleCopyCommonName(client.common_name);
  };

  const handleShowChart = (client: Client) => {
    setSelectedClientForChart(client);
    setChartModalOpen(true);
  };

  const handleSort = (field: SortField) => {
    if (sortField === field) {
      setSortOrder(sortOrder === 'asc' ? 'desc' : 'asc');
    } else {
      setSortField(field);
      setSortOrder('asc');
    }
  };

  const handleShowLocationChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const checked = e.target.checked;
    setShowLocation(checked);
    sessionStorage.setItem('showLocation', String(checked));
  };

  const sortedClients = useMemo(() => {
    let filtered = [...clients];

    // Apply search filter
    if (searchFilter.trim()) {
      const searchTerm = searchFilter.toLowerCase();
      filtered = filtered.filter(client =>
        client.common_name.toLowerCase().includes(searchTerm) ||
        client.real_address.toLowerCase().includes(searchTerm)
      );
    }

    // Apply sorting
    filtered.sort((a, b) => {
      let aVal: any = a[sortField];
      let bVal: any = b[sortField];

      if (typeof aVal === 'string') {
        aVal = aVal.toLowerCase();
        bVal = bVal.toLowerCase();
      }

      if (aVal < bVal) return sortOrder === 'asc' ? -1 : 1;
      if (aVal > bVal) return sortOrder === 'asc' ? 1 : -1;
      return 0;
    });
    return filtered;
  }, [clients, sortField, sortOrder, searchFilter]);

  return (
    <Box>
      <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', mb: 2, ml:2, mr:2 }}>
        <Typography variant="h5">Connected Clients ({sortedClients.length})</Typography>
        <Button variant="outlined" startIcon={<Refresh />} onClick={onRefresh}>
          Refresh
        </Button>
      </Box>

      {killMessage && (
        <Alert severity={killMessage.includes('success') ? 'success' : 'error'} sx={{ mb: 2 }}>
          {killMessage}
        </Alert>
      )}

      <Box sx={{ 
        display: 'flex', 
        alignItems: 'center', 
        gap: 2,
        mb: 2,
        p: 2,
        bgcolor: 'background.paper',
        borderRadius: 1,
        border: 1,
        borderColor: 'divider',
        ml: 2,
        mr: 2
      }}>
        <Typography variant="body2" color="text.secondary">
          Alert Thresholds:
        </Typography>
        <Chip
          label={`Warning: ≥${alertConfig.warning_hours}h`}
          size="small"
          color="warning"
        />
        <Chip
          label={`Danger: ≥${alertConfig.alert_hours}h`}
          size="small"
          color="error"
        />
      </Box>

      <Box sx={{ display: 'flex', gap: 2, mb: 2, alignItems: 'center', flexWrap: 'wrap', ml:2 }}>
        <TextField
          label="Search"
          placeholder="Search by Common Name or Real Address"
          value={searchFilter}
          onChange={(e) => setSearchFilter(e.target.value)}
          size="small"
          sx={{ minWidth: 300 }}
          slotProps={{
            input: {
              startAdornment: (
                <InputAdornment position="start">
                  <Search />
                </InputAdornment>
              ),
            },
          }}
        />
        <FormControlLabel
          control={
            <Checkbox
              checked={showLocation}
              onChange={handleShowLocationChange}
              icon={<LocationOn />}
              checkedIcon={<LocationOn color="primary" />}
            />
          }
          label="Show Location"
        />
      </Box>

      <Box sx={{ display: 'flex', gap: 2, mb: 2, alignItems: 'center', ml: 2 }}>
        <TextField
          label="Common Name"
          value={commonName}
          onChange={(e) => setCommonName(e.target.value)}
          size="small"
          sx={{ minWidth: 250 }}
        />
        <Button
          variant="contained"
          color="error"
          startIcon={<Delete />}
          onClick={() => setKillDialogOpen(true)}
          disabled={!commonName.trim()}
        >
          Kill Client
        </Button>
      </Box>

      <TableContainer component={Paper}>
        <Table>
          <TableHead>
            <TableRow>
              <TableCell>
                <TableSortLabel
                  active={sortField === 'common_name'}
                  direction={sortOrder}
                  onClick={() => handleSort('common_name')}
                >
                  Common Name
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
              {showLocation && <TableCell>Location</TableCell>}
              <TableCell align="right">
                <TableSortLabel
                  active={sortField === 'bytes_received'}
                  direction={sortOrder}
                  onClick={() => handleSort('bytes_received')}
                >
                  Bytes Received
                </TableSortLabel>
              </TableCell>
              <TableCell align="right">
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
                  active={sortField === 'connected_since'}
                  direction={sortOrder}
                  onClick={() => handleSort('connected_since')}
                >
                  Connected Since
                </TableSortLabel>
              </TableCell>
              <TableCell align="right">
                <TableSortLabel
                  active={sortField === 'hours'}
                  direction={sortOrder}
                  onClick={() => handleSort('hours')}
                >
                  Duration
                </TableSortLabel>
              </TableCell>
              <TableCell align="center">Actions</TableCell>
            </TableRow>
          </TableHead>
          <TableBody>
            {sortedClients.map((client) => {
              // Use status from backend if available, otherwise calculate locally
              const status = client.status || getConnectionStatus(client.hours, alertConfig);
              const bgColor = getConnectionStatusColor(status);

              return (
                <TableRow
                  key={client.common_name}
                  sx={{ backgroundColor: bgColor, cursor: 'pointer' }}
                  onDoubleClick={() => handleDoubleClick(client)}
                >
                  <TableCell>{client.common_name}</TableCell>
                  <TableCell>{client.real_address}</TableCell>
                  {showLocation && (
                    <TableCell>
                      {client.location?.status === 'success'
                        ? formatLocation(client.location)
                        : <span style={{ color: '#999', fontStyle: 'italic' }}>Unknown</span>
                      }
                    </TableCell>
                  )}
                  <TableCell align="right">{formatBytes(client.bytes_received)}</TableCell>
                  <TableCell align="right">{formatBytes(client.bytes_sent)}</TableCell>
                  <TableCell>{client.connected_since}</TableCell>
                  <TableCell align="right">
                    <Box sx={{ display: 'flex', alignItems: 'center', justifyContent: 'flex-end', gap: 1 }}>
                      {client.duration}
                      {status !== 'normal' && (
                        <Chip
                          label={status}
                          size="small"
                          color={status === 'danger' ? 'error' : 'warning'}
                        />
                      )}
                    </Box>
                  </TableCell>
                  <TableCell align="center">
                    <Button
                      size="small"
                      startIcon={<ContentCopy />}
                      onClick={() => handleCopyCommonName(client.common_name)}
                    >
                      Copy
                    </Button>
                    <IconButton
                      size="small"
                      onClick={() => handleShowChart(client)}
                      title="Show Traffic History"
                    >
                      <ShowChart />
                    </IconButton>
                  </TableCell>
                </TableRow>
              );
            })}
            {sortedClients.length === 0 && (
              <TableRow>
                <TableCell colSpan={showLocation ? 8 : 7} align="center">
                  <Typography variant="body1" sx={{ py: 4 }}>
                    No clients connected
                  </Typography>
                </TableCell>
              </TableRow>
            )}
          </TableBody>
        </Table>
      </TableContainer>

      <Dialog open={killDialogOpen} onClose={() => setKillDialogOpen(false)}>
        <DialogTitle>Confirm Kill Client</DialogTitle>
        <DialogContent>
          <DialogContentText>
            Are you sure you want to disconnect client '{commonName}'? This action cannot be undone.
          </DialogContentText>
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setKillDialogOpen(false)}>Cancel</Button>
          <Button onClick={handleKill} color="error" variant="contained">
            Kill Client
          </Button>
        </DialogActions>
      </Dialog>

      {/* Chart Modal */}
      <Dialog
        open={chartModalOpen}
        onClose={() => setChartModalOpen(false)}
        maxWidth="lg"
        fullWidth
      >
        {selectedClientForChart && (
          <Box sx={{ padding: 3 }}>
            <HistoryChart
              type="client"
              commonName={selectedClientForChart.common_name}
              onClose={() => setChartModalOpen(false)}
            />
          </Box>
        )}
      </Dialog>
    </Box>
  );
}
