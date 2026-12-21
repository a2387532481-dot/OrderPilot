"use client";

import React, { createContext, useCallback, useContext, useEffect, useState } from "react";

import { fetchHealth } from "@/lib/api";
import type { ActorProfile, HealthResponse, UserRole } from "@/types/orderpilot";

export const DEMO_ACTORS: Record<UserRole, ActorProfile> = {
  operator: {
    role: "operator",
    userId: "op_lin",
    label: "客服运营",
    token: "operator-demo-token",
  },
  approver: {
    role: "approver",
    userId: "mgr_chen",
    label: "审批主管",
    token: "approver-demo-token",
  },
};

interface RoleContextValue {
  actor: ActorProfile;
  setRole: (role: UserRole) => void;
  health: HealthResponse | null;
  healthError: string | null;
  refreshHealth: () => Promise<void>;
}

const RoleContext = createContext<RoleContextValue | null>(null);

export function RoleProvider({ children }: { children: React.ReactNode }) {
  const [role, setRoleState] = useState<UserRole>("approver");
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [healthError, setHealthError] = useState<string | null>(null);

  const refreshHealth = useCallback(async () => {
    try {
      const data = await fetchHealth();
      setHealth(data);
      setHealthError(null);
    } catch (err) {
      setHealthError(err instanceof Error ? err.message : "后端服务暂不可达");
    }
  }, []);

  useEffect(() => {
    void refreshHealth();
  }, [refreshHealth]);

  const setRole = useCallback((next: UserRole) => {
    setRoleState(next);
  }, []);

  return (
    <RoleContext.Provider
      value={{
        actor: DEMO_ACTORS[role],
        setRole,
        health,
        healthError,
        refreshHealth,
      }}
    >
      {children}
    </RoleContext.Provider>
  );
}

export function useRole() {
  const ctx = useContext(RoleContext);
  if (!ctx) {
    throw new Error("useRole 必须在 RoleProvider 内部使用");
  }
  return ctx;
}
