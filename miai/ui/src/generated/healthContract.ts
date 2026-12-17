// Generated from miai/watch/wire.py by miai/server/contract_ts.py; do not edit by hand.

export const HEALTH_FUNCTIONS = ["analysis", "tenhou", "majsoul", "tables", "api", "bots", "site", "doudizhu.tables", "doudizhu.api", "doudizhu.site", "guandan.tables", "guandan.api", "guandan.site", "bridge.tables", "bridge.api", "bridge.site", "broker.queue", "log", "deploy"] as const;
export const HEALTH_REASONS = ["slow", "failing", "unreachable"] as const;
export const HEALTH_SLOT_LETTERS = {"normal": "n", "degraded": "d", "down": "x", "unknown": "-"} as const;
export const HEALTH_SLOT_SECONDS = 300 as const;
export const HEALTH_SLOTS = 288 as const;
export const HEALTH_STATES = ["normal", "degraded", "down"] as const;

export interface HealthFunctionEntry {
  state: HealthState | null;
  reason: HealthReason | null;
  slots: string;
}

export type HealthFunctionKey = "analysis" | "tenhou" | "majsoul" | "tables" | "api" | "bots" | "site" | "doudizhu.tables" | "doudizhu.api" | "doudizhu.site" | "guandan.tables" | "guandan.api" | "guandan.site" | "bridge.tables" | "bridge.api" | "bridge.site" | "broker.queue" | "log" | "deploy";

export interface HealthPayload {
  now: number;
  slot_seconds: number;
  reports: boolean;
  deploys: Record<string, unknown>[];
  functions: Record<string, HealthFunctionEntry>;
  usage: HealthUsage | null;
}

export type HealthReason = "slow" | "failing" | "unreachable";

export type HealthState = "normal" | "degraded" | "down";

export interface HealthUsage {
  series: Record<string, UsageSeries>;
}

export interface UsageSeries {
  cpu: (number | null)[];
  memory: (number | null)[];
}
