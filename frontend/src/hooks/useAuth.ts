import { createContext, useContext } from "react";
import type { MembershipSummary, UserMe, UserRole } from "@/types/auth";

export interface AuthContextValue {
  user: UserMe | null;
  activeMembership: MembershipSummary | null;
  activeRole: UserRole | null;
  isLoading: boolean;
  isAuthenticated: boolean;
  login: (email: string, password: string) => Promise<UserMe>;
  loginDemo: () => Promise<UserMe>;
  logout: () => Promise<void>;
  refreshMe: () => Promise<UserMe | null>;
  switchOrganization: (organizationId: string) => void;
}

export const AuthContext = createContext<AuthContextValue | undefined>(undefined);

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used inside an AuthProvider.");
  }
  return ctx;
}
