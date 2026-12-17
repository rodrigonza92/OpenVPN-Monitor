import React, { useState, useEffect } from 'react';
import { authService } from '../services/auth';
import { apiService } from '../services/api';
import { AuthModeResponse } from '../types';
import { COLORS } from '../theme/colors';

interface LoginProps {
  onLoginSuccess: () => void;
}

export const Login: React.FC<LoginProps> = ({ onLoginSuccess }) => {
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const [authMode, setAuthMode] = useState<AuthModeResponse | null>(null);

  useEffect(() => {
    apiService.getAuthMode()
      .then(setAuthMode)
      .catch(() => setAuthMode({ auth_mode: 'local', mode_label: 'local credentials', authorized_groups: [] }));
  }, []);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    setLoading(true);

    try {
      await authService.login(username, password);

      const authorized = await authService.isAuthorized();
      if (!authorized) {
        setError('You are not authorized to access this application. Please contact your administrator.');
        authService.logout();
        return;
      }

      onLoginSuccess();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Login failed. Please try again.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div style={{
      display: 'flex',
      justifyContent: 'center',
      alignItems: 'center',
      minHeight: '100vh',
      backgroundColor: COLORS.background.DEFAULT,
    }}>
      <div style={{
        backgroundColor: COLORS.background.PAPER,
        padding: '2rem',
        borderRadius: '8px',
        boxShadow: '0 4px 12px rgba(0, 0, 0, 0.08)',
        width: '100%',
        maxWidth: '400px',
      }}>
        <div style={{ textAlign: 'center', marginBottom: '2rem' }}>
          <img
            src="/logo_openvpn.svg"
            alt="OpenVPN Monitor"
            style={{ width: '80px', height: '80px', marginBottom: '1rem' }}
          />
          <h1 style={{ color: COLORS.primary.MAIN, fontSize: '1.5rem', marginBottom: '0.5rem' }}>
            OpenVPN Monitor
          </h1>
          <p style={{ color: COLORS.text.SECONDARY, fontSize: '0.9rem' }}>
            Please sign in with your {authMode?.mode_label ?? 'credentials'}
          </p>
        </div>

        {error && (
          <div
            id="login-error"
            role="alert"
            style={{
              backgroundColor: '#FFEBEE',
              border: `1px solid ${COLORS.error.MAIN}`,
              color: COLORS.error.MAIN,
              padding: '0.75rem',
              borderRadius: '4px',
              marginBottom: '1rem',
              fontSize: '0.9rem',
            }}
          >
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit}>
          <div style={{ marginBottom: '1rem' }}>
            <label
              htmlFor="login-username"
              style={{
                display: 'block',
                color: COLORS.text.PRIMARY,
                marginBottom: '0.5rem',
                fontSize: '0.9rem',
              }}
            >
              Username
            </label>
            <input
              id="login-username"
              name="username"
              type="text"
              autoComplete="username"
              aria-describedby={error ? 'login-error' : undefined}
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              required
              disabled={loading}
              style={{
                width: '100%',
                padding: '0.75rem',
                backgroundColor: COLORS.background.PAPER,
                border: `1px solid ${COLORS.divider}`,
                borderRadius: '4px',
                color: COLORS.text.PRIMARY,
                fontSize: '1rem',
                boxSizing: 'border-box',
              }}
              placeholder="Enter your username"
            />
          </div>

          <div style={{ marginBottom: '1.5rem' }}>
            <label
              htmlFor="login-password"
              style={{
                display: 'block',
                color: COLORS.text.PRIMARY,
                marginBottom: '0.5rem',
                fontSize: '0.9rem',
              }}
            >
              Password
            </label>
            <input
              id="login-password"
              name="password"
              type="password"
              autoComplete="current-password"
              aria-describedby={error ? 'login-error' : undefined}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
              disabled={loading}
              style={{
                width: '100%',
                padding: '0.75rem',
                backgroundColor: COLORS.background.PAPER,
                border: `1px solid ${COLORS.divider}`,
                borderRadius: '4px',
                color: COLORS.text.PRIMARY,
                fontSize: '1rem',
                boxSizing: 'border-box',
              }}
              placeholder="Enter your password"
            />
          </div>

          <button
            type="submit"
            disabled={loading}
            style={{
              width: '100%',
              padding: '0.75rem',
              backgroundColor: COLORS.primary.MAIN,
              color: COLORS.primary.CONTRAST_TEXT,
              border: 'none',
              borderRadius: '4px',
              fontSize: '1rem',
              fontWeight: 'bold',
              cursor: loading ? 'not-allowed' : 'pointer',
              opacity: loading ? 0.6 : 1,
              transition: 'background-color 0.2s',
            }}
            onMouseEnter={(e) => {
              if (!loading) {
                e.currentTarget.style.backgroundColor = COLORS.primary.DARK;
              }
            }}
            onMouseLeave={(e) => {
              e.currentTarget.style.backgroundColor = COLORS.primary.MAIN;
            }}
          >
            {loading ? 'Signing in...' : 'Sign In'}
          </button>
        </form>

      </div>
    </div>
  );
};
