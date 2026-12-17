import axios from 'axios';
import { apiService, getCsrfToken, CSRF_TOKEN_HEADER } from './api';

const API_BASE_URL = import.meta.env.VITE_API_URL || '';

// The session lives in the HttpOnly `ovpn_session` cookie set by the backend;
// the browser never holds the JWT. Only the non-secret user profile is kept
// in memory (AuthUser in types/auth.ts requires a `token` field, so a local
// type without any credential is used instead).
export interface SessionUser {
  username: string;
  display_name: string;
  email: string;
  groups: string[];
  expiresAt: number;
}

// Login and /api/auth/me share this shape; the login response may carry
// additional fields (access_token) that are deliberately ignored.
interface SessionResponse {
  username: string;
  display_name: string;
  email: string;
  groups: string[];
  expires_in: number;
}

export class AuthService {
  private user: SessionUser | null = null;
  private authorizedGroups: string[] | null = null;

  async login(username: string, password: string): Promise<SessionUser> {
    try {
      const response = await axios.post<SessionResponse>(
        `${API_BASE_URL}/api/auth/login`,
        { username, password },
        {
          headers: {
            'Content-Type': 'application/json',
          },
          // The HttpOnly session and CSRF cookies must be stored by the browser.
          withCredentials: true,
        }
      );

      this.user = this.userFromResponse(response.data);
      return this.user;
    } catch (error) {
      if (axios.isAxiosError(error)) {
        if (error.response?.status === 401) {
          throw new Error('Invalid credentials');
        }
        if (error.response?.status === 429) {
          throw new Error('Too many login attempts. Please try again later.');
        }
      }
      throw new Error('Login failed. Please try again.');
    }
  }

  // Restores the in-memory user from the HttpOnly session cookie after a
  // page reload. Returns null when there is no valid session.
  async restoreSession(): Promise<SessionUser | null> {
    try {
      const response = await axios.get<SessionResponse>(
        `${API_BASE_URL}/api/auth/me`,
        { withCredentials: true }
      );

      this.user = this.userFromResponse(response.data);
      return this.user;
    } catch {
      this.user = null;
      return null;
    }
  }

  async logout(): Promise<void> {
    // Best-effort server-side cookie deletion; the local session is cleared
    // even if the request fails.
    try {
      const headers: Record<string, string> = {};
      const csrfToken = getCsrfToken();
      if (csrfToken) {
        headers[CSRF_TOKEN_HEADER] = csrfToken;
      }
      await axios.post(`${API_BASE_URL}/api/auth/logout`, {}, {
        withCredentials: true,
        headers,
      });
    } catch {
      // The session is discarded regardless of the server response.
    }
    this.user = null;
  }

  isAuthenticated(): boolean {
    if (!this.user) {
      return false;
    }

    // Local expiration estimate; the cookie remains authoritative and a 401
    // from the API clears the session through AUTH_EXPIRED_EVENT.
    if (Date.now() >= this.user.expiresAt) {
      this.user = null;
      return false;
    }

    return true;
  }

  // The JWT is never held by the browser; this stays only as the optional
  // WS subprotocol source and always reports "no token".
  getToken(): string | null {
    return null;
  }

  getUser(): SessionUser | null {
    return this.user;
  }

  async isAuthorized(): Promise<boolean> {
    if (!this.isAuthenticated()) {
      return false;
    }

    if (!this.authorizedGroups) {
      try {
        const config = await apiService.getConfig();
        this.authorizedGroups = config.authorized_groups;
      } catch {
        return false;
      }
    }

    const userGroups = this.user?.groups ?? [];
    return userGroups.some(group => this.authorizedGroups!.includes(group));
  }

  private userFromResponse(data: SessionResponse): SessionUser {
    return {
      username: data.username,
      display_name: data.display_name,
      email: data.email,
      groups: data.groups,
      expiresAt: Date.now() + (data.expires_in * 1000),
    };
  }
}

// Singleton instance
export const authService = new AuthService();
