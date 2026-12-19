import React, {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
} from "react";
import { api, bindOrg, changeSession } from "../services/api";
import type { AuthUser, Organization, RoleType } from "../types/api";

const ROLE_LEVEL: Record<RoleType, number> = {
  viewer: 10,
  analyst: 20,
  cloud_admin: 25,
  owner: 35,
  org_admin: 30,
  platform_admin: 100,
};

interface AuthContextValue {
  user: AuthUser | null;
  org: Organization | null;
  loading: boolean;
  refresh: () => Promise<void>;
  setSessionUser: (user: AuthUser | null) => Promise<void>;
  logout: () => Promise<void>;
  hasRole: (minRole: RoleType) => boolean;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [org, setOrg] = useState<Organization | null>(null);
  const [loading, setLoading] = useState(true);

  const refresh = useCallback(async () => {
    try {
      const me = await api.me();
      bindOrg(me.org_id);
      setUser((previous) =>
        previous?.user_id === me.user_id &&
        previous.org_id === me.org_id &&
        !previous.mfa_verified &&
        me.mfa_verified
          ? previous
          : me,
      );
      if (ROLE_LEVEL[me.role] >= 25 && !me.mfa_verified) return;
      const orgData = await api.getOrg();
      setOrg(orgData);
    } catch {
      setUser(null);
      setOrg(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void refresh();
    const check = () => {
      if (!document.hidden) void refresh();
    };
    document.addEventListener("visibilitychange", check);
    return () => document.removeEventListener("visibilitychange", check);
  }, [refresh]);

  const setSessionUser = useCallback(async (nextUser: AuthUser | null) => {
    setUser(nextUser);
    if (nextUser) {
      const orgData = await api.getOrg();
      setOrg(orgData);
    } else {
      setOrg(null);
    }
  }, []);

  const logout = useCallback(async () => {
    try {
      await api.logout();
      changeSession("/login");
    } finally {
      setUser(null);
      setOrg(null);
    }
  }, []);

  const hasRole = useCallback(
    (minRole: RoleType) => {
      if (!user || user.role === "platform_admin") return false;
      return (ROLE_LEVEL[user.role] ?? 0) >= ROLE_LEVEL[minRole];
    },
    [user],
  );

  return (
    <AuthContext.Provider
      value={{ user, org, loading, refresh, setSessionUser, logout, hasRole }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
