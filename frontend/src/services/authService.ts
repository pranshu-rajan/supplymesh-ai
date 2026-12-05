import { apiClient } from "@/lib/api";
import type {
  ForgotPasswordResponse,
  MemberOut,
  MembershipStatus,
  OrganizationOut,
  RegisterResponse,
  TokenResponse,
  UserMe,
  UserRole,
} from "@/types/auth";

export const authService = {
  async register(payload: { email: string; password: string; full_name: string }) {
    const { data } = await apiClient.post<RegisterResponse>("/auth/register", payload);
    return data;
  },

  async login(payload: { email: string; password: string }) {
    const { data } = await apiClient.post<TokenResponse>("/auth/login", payload);
    return data;
  },

  async loginDemo() {
    const { data } = await apiClient.post<TokenResponse>("/auth/demo");
    return data;
  },

  async logout(refresh_token: string) {
    await apiClient.post("/auth/logout", { refresh_token });
  },

  async verifyEmail(token: string) {
    const { data } = await apiClient.post<{ message: string }>("/auth/verify-email", { token });
    return data;
  },

  async forgotPassword(email: string) {
    const { data } = await apiClient.post<ForgotPasswordResponse>("/auth/forgot-password", {
      email,
    });
    return data;
  },

  async resetPassword(payload: { token: string; new_password: string }) {
    const { data } = await apiClient.post<{ message: string }>("/auth/reset-password", payload);
    return data;
  },

  async getMe() {
    const { data } = await apiClient.get<UserMe>("/me");
    return data;
  },

  async updateProfile(payload: { full_name?: string; avatar_url?: string }) {
    const { data } = await apiClient.patch<UserMe>("/me", payload);
    return data;
  },

  async listOrganizations() {
    const { data } = await apiClient.get<OrganizationOut[]>("/organizations");
    return data;
  },

  async createOrganization(payload: {
    name: string;
    slug: string;
    base_currency: string;
    timezone: string;
  }) {
    const { data } = await apiClient.post<OrganizationOut>("/organizations", payload);
    return data;
  },

  async updateCurrentOrganization(payload: {
    name?: string;
    base_currency?: string;
    timezone?: string;
  }) {
    const { data } = await apiClient.patch<OrganizationOut>("/organizations/current", payload);
    return data;
  },

  async listMembers() {
    const { data } = await apiClient.get<MemberOut[]>("/members");
    return data;
  },

  async inviteMember(payload: { email: string; role: UserRole }) {
    const { data } = await apiClient.post<MemberOut>("/members", payload);
    return data;
  },

  async updateMember(memberId: string, payload: { role?: UserRole; status?: MembershipStatus }) {
    const { data } = await apiClient.patch<MemberOut>(`/members/${memberId}`, payload);
    return data;
  },
};
