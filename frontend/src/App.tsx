import { useState, useEffect, lazy, Suspense, type ReactNode, type SyntheticEvent } from 'react';
import {
  Container,
  Box,
  Tabs,
  Tab,
  Paper,
  Button,
  Typography,
  Alert,
  Divider,
  IconButton,
  AppBar,
  Toolbar,
} from '@mui/material';
import { Map as MapIcon, List as ListIcon, Route as RouteIcon, Person as PersonIcon, History as HistoryIcon, Logout as LogoutIcon, Group as UsersIcon, BarChart as BarChartIcon } from '@mui/icons-material';
import { useClients } from './hooks/useClients';
import { Dashboard } from './components/Dashboard';
import { ClientList } from './components/ClientList';
import { RoutesTable } from './components/RoutesTable';
import { Login } from './components/Login';
import { RegisteredUsers } from './components/RegisteredUsers';
import { authService } from './services/auth';
import { AUTH_EXPIRED_EVENT } from './services/api';

// Heavy tabs are loaded on demand: leaflet (MapViewer) and recharts
// (ConnectionHistory, UserActivity) stay out of the entry chunk.
const MapViewer = lazy(() =>
  import('./components/MapViewer').then((module) => ({ default: module.MapViewer }))
);
const ConnectionHistory = lazy(() =>
  import('./components/ConnectionHistory').then((module) => ({ default: module.ConnectionHistory }))
);
const UserActivity = lazy(() =>
  import('./components/UserActivity').then((module) => ({ default: module.UserActivity }))
);

const TAB_LOADING_FALLBACK = (
  <Box sx={{ py: 4, textAlign: 'center' }}>
    <Typography variant="body2" color="text.secondary">
      Loading…
    </Typography>
  </Box>
);

interface TabPanelProps {
  children?: ReactNode;
  index: number;
  value: number;
}

function TabPanel(props: TabPanelProps) {
  const { children, value, index, ...other } = props;

  return (
    <div
      role="tabpanel"
      hidden={value !== index}
      id={`tabpanel-${index}`}
      aria-labelledby={`tab-${index}`}
      {...other}
    >
      {value === index && <Box sx={{ py: 3 }}>{children}</Box>}
    </div>
  );
}

function a11yProps(index: number) {
  return {
    id: `tab-${index}`,
    'aria-controls': `tabpanel-${index}`,
  };
}

function App() {
  const [tabValue, setTabValue] = useState(0);
  const [routesOpen, setRoutesOpen] = useState(false);
  const [isAuthenticated, setIsAuthenticated] = useState(false);
  const [restoringSession, setRestoringSession] = useState(true);
  const [sessionMessage, setSessionMessage] = useState<string | null>(null);
  const { data, loading, error, refetch } = useClients(isAuthenticated);

  useEffect(() => {
    // Restore the in-memory session from the HttpOnly cookie on mount.
    // While it resolves the app renders a neutral loading state so neither
    // the login form nor the dashboard flashes.
    let cancelled = false;
    authService.restoreSession()
      .then((user) => {
        if (!cancelled) {
          setIsAuthenticated(user !== null);
        }
      })
      .catch(() => {
        if (!cancelled) {
          setIsAuthenticated(false);
        }
      })
      .finally(() => {
        if (!cancelled) {
          setRestoringSession(false);
        }
      });
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    // api.ts reports an expired/invalid session instead of navigating away.
    const handleAuthExpired = () => {
      authService.logout();
      setIsAuthenticated(false);
      setSessionMessage('Your session expired. Please sign in again.');
    };

    window.addEventListener(AUTH_EXPIRED_EVENT, handleAuthExpired);
    return () => window.removeEventListener(AUTH_EXPIRED_EVENT, handleAuthExpired);
  }, []);

  const handleTabChange = (_event: SyntheticEvent, newValue: number) => {
    setTabValue(newValue);
  };

  const handleLoginSuccess = () => {
    setSessionMessage(null);
    setIsAuthenticated(true);
  };

  const handleLogout = () => {
    authService.logout();
    setIsAuthenticated(false);
  };

  // Neutral loading state while the session cookie is being checked
  if (restoringSession) {
    return (
      <Box sx={{ display: 'flex', justifyContent: 'center', alignItems: 'center', minHeight: '100vh' }}>
        <Typography variant="body2" color="text.secondary">
          Loading…
        </Typography>
      </Box>
    );
  }

  // Show login page if not authenticated
  if (!isAuthenticated) {
    return (
      <>
        {sessionMessage && (
          <Alert severity="warning" role="alert" sx={{ m: 2 }}>
            {sessionMessage}
          </Alert>
        )}
        <Login onLoginSuccess={handleLoginSuccess} />
      </>
    );
  }

  return (
    <>
      <AppBar position="static" sx={{ mb: 3 }}>
        <Toolbar>
          <Typography variant="h6" component="div" sx={{ flexGrow: 1 }}>
            OpenVPN Monitor
          </Typography>
          <Box sx={{ display: 'flex', alignItems: 'center', gap: 2 }}>
            <Typography variant="body2">
              {authService.getUser()?.display_name || 'User'}
            </Typography>
            <IconButton color="inherit" onClick={handleLogout} title="Logout">
              <LogoutIcon />
            </IconButton>
          </Box>
        </Toolbar>
      </AppBar>

      <Container maxWidth="xl" sx={{ py: 4 }}>
        <Dashboard data={data} loading={loading} />

        {error && (
          <Alert severity="error" role="alert" sx={{ mb: 3 }}>
            {error}
          </Alert>
        )}

        <Paper sx={{ mb: 2 }}>
          <Box sx={{ borderBottom: 1, borderColor: 'divider' }}>
            <Tabs value={tabValue} onChange={handleTabChange} aria-label="monitor tabs">
              <Tab icon={<ListIcon />} label="Connected" {...a11yProps(0)} />
              <Tab icon={<MapIcon />} label="Map" {...a11yProps(1)} />
              <Tab icon={<HistoryIcon />} label="History" {...a11yProps(2)} />
              <Tab icon={<UsersIcon />} label="Users" {...a11yProps(3)} />
              <Tab icon={<BarChartIcon />} label="Usage" {...a11yProps(4)} />
            </Tabs>
          </Box>

          <TabPanel value={tabValue} index={0}>
            {data && <ClientList clients={data.clients} onRefresh={refetch} />}
          </TabPanel>

          <TabPanel value={tabValue} index={1}>
            {data && (
              <Suspense fallback={TAB_LOADING_FALLBACK}>
                <MapViewer clients={data.clients} />
              </Suspense>
            )}
          </TabPanel>

          <TabPanel value={tabValue} index={2}>
            <Suspense fallback={TAB_LOADING_FALLBACK}>
              <ConnectionHistory />
            </Suspense>
          </TabPanel>

          <TabPanel value={tabValue} index={3}>
            <RegisteredUsers />
          </TabPanel>
          <TabPanel value={tabValue} index={4}>
            <Suspense fallback={TAB_LOADING_FALLBACK}>
              <UserActivity />
            </Suspense>
          </TabPanel>
        </Paper>

        <Box sx={{ display: 'flex', justifyContent: 'flex-end', mt: 2 }}>
          <Button
            variant="contained"
            startIcon={<RouteIcon />}
            onClick={() => setRoutesOpen(true)}
          >
            Show Routing Table
          </Button>
        </Box>

        <RoutesTable open={routesOpen} onClose={() => setRoutesOpen(false)} />

        <Divider sx={{ my: 3 }} />

        <Box
          sx={{
            display: 'flex',
            justifyContent: 'center',
            alignItems: 'center',
            gap: 1,
            py: 2,
            color: 'text.secondary',
          }}
        >
          <PersonIcon fontSize="small" />
          <Typography variant="body2">
            © {new Date().getFullYear()} - OpenVPN Monitor v1.0.0
          </Typography>
        </Box>
      </Container>
    </>
  );
}

export default App;
