export type UserRole =
  | "administrator"
  | "supply_chain_manager"
  | "warehouse_manager"
  | "logistics_manager"
  | "data_analyst"
  | "demo_viewer";

export type MembershipStatus = "active" | "invited" | "suspended";

export interface MembershipSummary {
  membership_id: string;
  organization_id: string;
  organization_name: string;
  organization_slug: string;
  is_demo: boolean;
  role: UserRole;
  status: MembershipStatus;
}

export interface UserMe {
  id: string;
  email: string;
  full_name: string;
  avatar_url: string | null;
  is_verified: boolean;
  memberships: MembershipSummary[];
}

export interface TokenResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in_seconds: number;
}

export interface RegisterResponse {
  user_id: string;
  email: string;
  full_name: string;
  is_verified: boolean;
  verification_token_preview: string | null;
}

export interface ForgotPasswordResponse {
  message: string;
  reset_token_preview: string | null;
}

export interface OrganizationOut {
  id: string;
  name: string;
  slug: string;
  base_currency: string;
  timezone: string;
  is_demo: boolean;
  role: UserRole | null;
  created_at: string;
}

export interface MemberOut {
  id: string;
  organization_id: string;
  user_id: string;
  email: string;
  full_name: string;
  role: UserRole;
  status: MembershipStatus;
  created_at: string;
}
