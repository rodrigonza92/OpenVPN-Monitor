import { useState, useEffect } from 'react';
import {
  Box,
  Typography,
  CircularProgress,
  Alert,
  FormControl,
  InputLabel,
  Select,
  MenuItem,
  Chip,
  IconButton,
} from '@mui/material';
import {
  AreaChart,
  Area,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  Legend,
} from 'recharts';
import { Close } from '@mui/icons-material';
import { format } from 'date-fns';
import { GlobalStats, ClientStats } from '../types';
import { formatBytes } from '../utils/formatters';
import apiService from '../services/api';

interface HistoryChartProps {
  type: 'global' | 'client';
  commonName?: string;
  onClose?: () => void;
}

type RangeType = '24h' | '7d' | '30d';

export function HistoryChart({ type, commonName, onClose }: HistoryChartProps) {
  const [range, setRange] = useState<RangeType>('24h');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [data, setData] = useState<GlobalStats[] | ClientStats[]>([]);

  useEffect(() => {
    fetchData();
  }, [type, commonName, range]);

  const fetchData = async () => {
    setLoading(true);
    setError(null);

    try {
      let response;
      if (type === 'global') {
        response = await apiService.getGlobalStats(range);
      } else {
        response = await apiService.getClientStats(commonName!, range);
      }
      setData(response.data);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load stats');
    } finally {
      setLoading(false);
    }
  };

  const formatXAxis = (timestamp: string) => {
    const date = new Date(timestamp);
    if (range === '24h') {
      return format(date, 'HH:mm');
    } else if (range === '7d') {
      return format(date, 'dd/MM');
    } else {
      return format(date, 'dd/MM');
    }
  };

  const formatYAxis = (value: number) => {
    return formatBytes(value);
  };

  const CustomTooltip = ({ active, payload, label }: any) => {
    if (active && payload && payload.length) {
      return (
        <Box
          sx={{
            bgcolor: 'background.paper',
            p: 2,
            border: 1,
            borderColor: 'divider',
            borderRadius: 1,
            boxShadow: 3,
          }}
        >
          <Typography variant="body2" sx={{ fontWeight: 'bold', mb: 1 }}>
            {format(new Date(label), 'PPp')}
          </Typography>
          {payload.map((entry: any, index: number) => (
            <Typography
              key={index}
              variant="body2"
              sx={{ color: entry.color, mb: 0.5 }}
            >
              {entry.name}: {formatBytes(entry.value)}
            </Typography>
          ))}
        </Box>
      );
    }
    return null;
  };

  const chartData = data.map((item: any) => ({
    timestamp: item.timestamp,
    bytes_in: item.bytes_in || item.bytes_received,
    bytes_out: item.bytes_out || item.bytes_sent,
  }));

  if (loading) {
    return (
      <Box sx={{ display: 'flex', justifyContent: 'center', p: 4 }}>
        <CircularProgress />
      </Box>
    );
  }

  if (error) {
    return (
      <Alert severity="error" sx={{ mb: 2 }}>
        {error}
      </Alert>
    );
  }

  if (chartData.length === 0) {
    return (
      <Alert severity="info" sx={{ mb: 2 }}>
        No data available for the selected time range
      </Alert>
    );
  }

  return (
    <Box>
      <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', mb: 2 }}>
        <Typography variant="h6">
          {type === 'global' ? 'Global Traffic History' : `Traffic History: ${commonName}`}
        </Typography>
        <Box sx={{ display: 'flex', alignItems: 'center', gap: 2 }}>
          <FormControl size="small" sx={{ minWidth: 120 }}>
            <InputLabel>Range</InputLabel>
            <Select
              value={range}
              label="Range"
              onChange={(e) => setRange(e.target.value as RangeType)}
            >
              <MenuItem value="24h">24 Hours</MenuItem>
              <MenuItem value="7d">7 Days</MenuItem>
              <MenuItem value="30d">30 Days</MenuItem>
            </Select>
          </FormControl>
          {onClose && (
            <IconButton onClick={onClose} size="small">
              <Close />
            </IconButton>
          )}
        </Box>
      </Box>

      <ResponsiveContainer width="100%" height={400}>
        <AreaChart data={chartData} margin={{ top: 10, right: 30, left: 0, bottom: 0 }}>
          <defs>
            <linearGradient id="colorIn" x1="0" y1="0" x2="0" y2="1">
              <stop offset="5%" stopColor="#8884d8" stopOpacity={0.8} />
              <stop offset="95%" stopColor="#8884d8" stopOpacity={0} />
            </linearGradient>
            <linearGradient id="colorOut" x1="0" y1="0" x2="0" y2="1">
              <stop offset="5%" stopColor="#82ca9d" stopOpacity={0.8} />
              <stop offset="95%" stopColor="#82ca9d" stopOpacity={0} />
            </linearGradient>
          </defs>
          <CartesianGrid strokeDasharray="3 3" />
          <XAxis
            dataKey="timestamp"
            tickFormatter={formatXAxis}
            tick={{ fontSize: 12 }}
          />
          <YAxis
            tickFormatter={formatYAxis}
            tick={{ fontSize: 12 }}
          />
          <Tooltip content={<CustomTooltip />} />
          <Legend />
          <Area
            type="monotone"
            dataKey="bytes_in"
            name="Bytes In"
            stroke="#8884d8"
            fillOpacity={1}
            fill="url(#colorIn)"
          />
          <Area
            type="monotone"
            dataKey="bytes_out"
            name="Bytes Out"
            stroke="#82ca9d"
            fillOpacity={1}
            fill="url(#colorOut)"
          />
        </AreaChart>
      </ResponsiveContainer>

      <Box sx={{ mt: 2, display: 'flex', gap: 1, flexWrap: 'wrap' }}>
        <Chip label={`Data Points: ${chartData.length}`} size="small" sx={{ color: 'white' }}/>
        <Chip label={`Range: ${range}`} size="small" sx={{ color: 'white' }}/>
      </Box>
    </Box>
  );
}
