"use client";

import { useEffect } from "react";
import { ApiError, apiRequest } from "../apiClient";

type PlanningStep = { step_id: string; title: string; state: string };

type UsePlanningPollArgs = {
  apiBase: string;
  runId: string | null | undefined;
  enabled: boolean;
  intervalMs?: number;
  onSteps: (steps: PlanningStep[]) => void;
  onSuccess?: () => void;
  onError: (message: string) => void;
};

export function usePlanningPoll({
  apiBase,
  runId,
  enabled,
  intervalMs = 1500,
  onSteps,
  onSuccess,
  onError,
}: UsePlanningPollArgs) {
  useEffect(() => {
    if (!enabled || !runId) return;
    const timer = setInterval(() => {
      void apiRequest<{ steps?: PlanningStep[] } | null>(
        `${apiBase}/api/planning/current?run_id=${encodeURIComponent(runId)}`
      )
        .then((plan) => {
          if (plan?.steps) onSteps(plan.steps);
          onError("");
          onSuccess?.();
        })
        .catch((err) => {
          onError(err instanceof ApiError ? err.message : "Live monitor polling failed");
        });
    }, intervalMs);
    return () => clearInterval(timer);
  }, [apiBase, enabled, intervalMs, onError, onSteps, onSuccess, runId]);
}
