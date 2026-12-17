export interface LoginResponse {
  access_token: string;
  token_type: string;
  username: string;
  display_name: string;
  email: string;
  groups: string[];
  expires_in: number;
}

export interface AuthUser {
  username: string;
  display_name: string;
  email: string;
  groups: string[];
  token: string;
  expiresAt: number;
}
