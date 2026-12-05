import * as React from "react";
import { useCallback, useEffect, useMemo, useState } from "react";
import { AuthContext, type AuthContextValue } from "@/hooks/useAuth";
import { tokenStorage } from "@/lib/api";
import { authService } from "@/services/authService";
import type { UserMe } from "@/types/auth";

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<UserMe | null>(null);
  const [activeOrgId, setActiveOrgId] = useState<string | null>(() => tokenStorage.getOrgId());
  const [isLoading, setIsLoading] = useState<boolean>(() => Boolean(tokenStorage.getAccessToken()));

  const syncActiveOrg = useCallback((me: UserMe, preferredOrgId?: string | null) => {
    const activeMemberships = me.memberships.filter((m) => m.status === "active");
    const targetId = preferredOrgId ?? tokenStorage.getOrgId();
    const matched = activeMemberships.find((m) => m.organization_id === targetId);
    const chosen = matched ?? activeMemberships[0] ?? null;
    const nextOrgId = chosen ? chosen.organization_id : null;
    tokenStorage.setOrgId(nextOrgId);
    setActiveOrgId(nextOrgId);
  }, []);

  const refreshMe = useCallback(async (): Promise<UserMe | null> => {
    if (!tokenStorage.getAccessToken()) {
      setUser(null);
      setIsLoading(false);
      return null;
    }
    try {
      const me = await authService.getMe();
      setUser(me);
      syncActiveOrg(me);
      return me;
    } catch {
      tokenStorage.clear();
      setUser(null);
      setActiveOrgId(null);
      return null;
    } finally {
      setIsLoading(false);
    }
  }, [syncActiveOrg]);

  useEffect(() => {
    if (tokenStorage.getAccessToken()) {
      void refreshMe();
    } else {
      setIsLoading(false);
    }
  }, [refreshMe]);

  const login = useCallback(
    async (email: string, password: string): Promise<UserMe> => {
      const tokens = await authService.login({ email, password });
      tokenStorage.setTokens(tokens.access_token, tokens.refresh_token);
      const me = await authService.getMe();
      setUser(me);
      syncActiveOrg(me, null);
      return me;
    },
    [syncActiveOrg]
  );

  const loginDemo = useCallback(async (): Promise<UserMe> => {
    const tokens = await authService.loginDemo();
    tokenStorage.setTokens(tokens.access_token, tokens.refresh_token);
    const me = await authService.getMe();
    setUser(me);
    syncActiveOrg(me, null);
    return me;
  }, [syncActiveOrg]);

  const logout = useCallback(async () => {
    const refresh = tokenStorage.getRefreshToken();
    try {
      if (refresh) {
        await authService.logout(refresh);
      }
    } finally {
      tokenStorage.clear();
      setUser(null);
      setActiveOrgId(null);
    }
  }, []);

  const switchOrganization = useCallback((organizationId: string) => {
    tokenStorage.setOrgId(organizationId);
    setActiveOrgId(organizationId);
  }, []);

  const activeMembership = useMemo(() => {
    if (!user) return null;
    const active = user.memberships.filter((m) => m.status === "active");
    return active.find((m) => m.organization_id === activeOrgId) ?? active[0] ?? null;
  }, [user, activeOrgId]);

  const value: AuthContextValue = {
    user,
    activeMembership,
    activeRole: activeMembership?.role ?? null,
    isLoading,
    isAuthenticated: Boolean(user),
    login,
    loginDemo,
    logout,
    refreshMe,
    switchOrganization,
  };

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
