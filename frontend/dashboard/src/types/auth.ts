export interface UserProfile {
  id: string;
  email: string;
  full_name: string;
  is_platform_admin: boolean;
  is_email_verified: boolean;
  created_at: string;
}

export interface UserOrganizationSummary {
  organization_id: string;
  name: string;
  slug: string;
  role: string;
}

export interface LoginResponse {
  mfa_required?: boolean;
  mfa_challenge_token?: string;
  methods?: string[];
  access_token?: string;
  session_id?: string;
  user?: UserProfile;
}

export interface MeResponse {
  user: UserProfile;
  organizations: UserOrganizationSummary[];
}

export interface UserSession {
  id: string;
  user_agent: string;
  created_at: string;
  last_seen_at: string;
  absolute_expires_at: string;
  revoked_at: string | null;
  is_current: boolean;
}
