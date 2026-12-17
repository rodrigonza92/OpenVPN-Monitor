import {
  Paper,
  Box,
  Typography,
  Grid,
  Card,
  CardContent,
  Avatar,
  Dialog,
} from '@mui/material';
import { People, Download, Upload, Update} from '@mui/icons-material';
import { StatusResponse } from '../types';
import { formatBytes } from '../utils/formatters';
import { HistoryChart } from './HistoryChart';
import { useState } from 'react';

interface DashboardProps {
  data: StatusResponse | null;
  loading: boolean;
}

export function Dashboard({ data, loading }: DashboardProps) {
  const [globalStatsModalOpen, setGlobalStatsModalOpen] = useState(false);

  if (loading || !data) {
    return (
      <Paper sx={{ p: 2, mb: 2 }}>
        <Typography variant="body1">Loading...</Typography>
      </Paper>
    );
  }

  return (
    <Box sx={{ mb: 3 }}>
      {/* Announced to screen readers on every refresh, without interrupting.
          Only the summary is announced, never the individual cards/rows. */}
      <Box
        aria-live="polite"
        aria-atomic="true"
        sx={{
          position: 'absolute',
          width: 1,
          height: 1,
          overflow: 'hidden',
          clip: 'rect(0 0 0 0)',
          whiteSpace: 'nowrap',
        }}
      >
        {data.clients.length} connected clients
      </Box>

      <Box sx={{ display: 'flex', alignItems: 'center', gap: 2, mb: 2 }}>
        <Avatar
          src="/icon.ico"
          alt="OpenVPN Monitor Logo"
          sx={{
            width: 150,
            height: 48,
            objectFit: 'contain',
          }}
          variant="square"
          slotProps={{
            img: {
              style: { objectFit: 'contain' }
            }
          }}
        />
        <Typography variant="h6" gutterBottom>
          Last update: {new Date(data.timestamp).toLocaleString()}
        </Typography>
      </Box>

      <Grid container spacing={2} sx={{ mt: 2 }}>
        <Grid size={{ xs: 12, sm: 6, md: 3 }}>
          <Card>
            <CardContent>
              <Box sx={{ display: 'flex', alignItems: 'center', gap: 2 }}>
                <People color="primary" fontSize="large" />
                <Box>
                  <Typography variant="h4">{data.clients.length}</Typography>
                  <Typography variant="body2" color="text.secondary">
                    Connected Clients
                  </Typography>
                </Box>
              </Box>
            </CardContent>
          </Card>
        </Grid>

        <Grid size={{ xs: 12, sm: 6, md: 3 }}>
          <Card
            sx={{ cursor: 'pointer', '&:hover': { boxShadow: 6 } }}
            onClick={() => setGlobalStatsModalOpen(true)}
          >
            <CardContent>
              <Box sx={{ display: 'flex', alignItems: 'center', gap: 2 }}>
                <Download color="success" fontSize="large" />
                <Box>
                  <Typography variant="h4">{formatBytes(data.total_in)}</Typography>
                  <Typography variant="body2" color="text.secondary">
                    Total Received
                  </Typography>
                </Box>
              </Box>
            </CardContent>
          </Card>
        </Grid>

        <Grid size={{ xs: 12, sm: 6, md: 3 }}>
          <Card
            sx={{ cursor: 'pointer', '&:hover': { boxShadow: 6 } }}
            onClick={() => setGlobalStatsModalOpen(true)}
          >
            <CardContent>
              <Box sx={{ display: 'flex', alignItems: 'center', gap: 2 }}>
                <Upload color="info" fontSize="large" />
                <Box>
                  <Typography variant="h4">{formatBytes(data.total_out)}</Typography>
                  <Typography variant="body2" color="text.secondary">
                    Total Sent
                  </Typography>
                </Box>
              </Box>
            </CardContent>
          </Card>
        </Grid>

        <Grid size={{ xs: 12, sm: 6, md: 3 }}>
          <Card>
            <CardContent>
              <Box sx={{ display: 'flex', alignItems: 'center', gap: 2 }}>
                <Update color="action" fontSize="large" />
                <Box>
                  <Typography variant="h4">30s</Typography>
                  <Typography variant="body2" color="text.secondary">
                    Auto Refresh
                  </Typography>
                </Box>
              </Box>
            </CardContent>
          </Card>
        </Grid>
      </Grid>

      {/* Global Stats Modal */}
      <Dialog
        open={globalStatsModalOpen}
        onClose={() => setGlobalStatsModalOpen(false)}
        maxWidth="lg"
        fullWidth
      >
        <Box sx={{ padding: 3 }}>
          <HistoryChart type="global" onClose={() => setGlobalStatsModalOpen(false)} />
        </Box>
      </Dialog>
    </Box>
  );
}
