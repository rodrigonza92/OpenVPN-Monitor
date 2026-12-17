import { useState, useEffect } from 'react';
import {
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  Paper,
  Typography,
  Box,
  Dialog,
  DialogTitle,
  DialogContent,
  IconButton,
  TextField,
  InputAdornment,
} from '@mui/material';
import CloseIcon from '@mui/icons-material/Close';
import SearchIcon from '@mui/icons-material/Search';
import { Route } from '../types';
import apiService from '../services/api';

interface RoutesTableProps {
  open: boolean;
  onClose: () => void;
}

export function RoutesTable({ open, onClose }: RoutesTableProps) {
  const [routes, setRoutes] = useState<Route[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [searchQuery, setSearchQuery] = useState('');

  useEffect(() => {
    if (open) {
      fetchRoutes();
      setSearchQuery('');
    }
  }, [open]);

  const fetchRoutes = async () => {
    try {
      setLoading(true);
      setError(null);
      const response = await apiService.getRoutes();
      setRoutes(response.routes);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to fetch routes');
    } finally {
      setLoading(false);
    }
  };

  const filteredRoutes = routes.filter(route => {
    const query = searchQuery.toLowerCase();
    return (
      route.virtual_address.toLowerCase().includes(query) ||
      route.common_name.toLowerCase().includes(query) ||
      route.real_address.toLowerCase().includes(query)
    );
  });

  return (
    <Dialog open={open} onClose={onClose} maxWidth="lg" fullWidth>
      <DialogTitle>
        <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
          <Typography variant="h6">Routing Table</Typography>
          <IconButton onClick={onClose}>
            <CloseIcon />
          </IconButton>
        </Box>
      </DialogTitle>
      <DialogContent>
        {loading && (
          <Typography variant="body1" sx={{ py: 4, textAlign: 'center' }}>
            Loading routing table...
          </Typography>
        )}

        {error && (
          <Typography variant="body1" color="error" sx={{ py: 4, textAlign: 'center' }}>
            {error}
          </Typography>
        )}

        {!loading && !error && (
          <>
            <Box sx={{ mb: 2 }}>
              <TextField
                fullWidth
                placeholder="Search by Virtual Address, Common Name, or Real Address..."
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                slotProps={{
                  input: {
                    startAdornment: (
                      <InputAdornment position="start">
                        <SearchIcon />
                      </InputAdornment>
                    ),
                  },
                }}
                variant="outlined"
                size="small"
              />
            </Box>

            {routes.length === 0 ? (
              <Typography variant="body1" sx={{ py: 4, textAlign: 'center' }}>
                No routes found
              </Typography>
            ) : filteredRoutes.length === 0 ? (
              <Typography variant="body1" sx={{ py: 4, textAlign: 'center' }}>
                No routes match your search
              </Typography>
            ) : (
              <TableContainer component={Paper}>
                <Table>
                  <TableHead>
                    <TableRow>
                      <TableCell>Virtual Address</TableCell>
                      <TableCell>Common Name</TableCell>
                      <TableCell>Real Address</TableCell>
                      <TableCell>Last Ref</TableCell>
                    </TableRow>
                  </TableHead>
                  <TableBody>
                    {filteredRoutes.map((route, index) => (
                      <TableRow key={index}>
                        <TableCell>{route.virtual_address}</TableCell>
                        <TableCell>{route.common_name}</TableCell>
                        <TableCell>{route.real_address}</TableCell>
                        <TableCell>{route.last_ref}</TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </TableContainer>
            )}
          </>
        )}
      </DialogContent>
    </Dialog>
  );
}
