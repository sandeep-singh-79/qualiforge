"use client";

import { useCallback } from "react";
import { apiRequest } from "../apiClient";
import {
  CircuitBreakers,
  EnvironmentProfile,
  IntegrationInfo,
  JiraIssue,
  ProviderInfo,
  SprintInfo,
} from "../types";

type QaBootstrapCore = {
  issues: JiraIssue[];
  providers: ProviderInfo[];
  integrations: IntegrationInfo[];
  breakers: CircuitBreakers;
  environments: EnvironmentProfile[];
};

type QaBootstrapWithSprints = QaBootstrapCore & { sprints: SprintInfo[] };

async function loadQaBootstrapCore(apiBase: string): Promise<QaBootstrapCore> {
  const [issues, providers, integrations, breakers, environments] = await Promise.all([
    apiRequest<JiraIssue[]>(`${apiBase}/api/jira/issues`),
    apiRequest<ProviderInfo[]>(`${apiBase}/api/settings/providers`),
    apiRequest<IntegrationInfo[]>(`${apiBase}/api/settings/integrations`),
    apiRequest<CircuitBreakers>(`${apiBase}/api/settings/circuit-breakers`),
    apiRequest<EnvironmentProfile[]>(`${apiBase}/api/settings/environments`),
  ]);
  return { issues, providers, integrations, breakers, environments };
}

export function useQaBootstrapLoader(apiBase: string) {
  return useCallback(async () => loadQaBootstrapCore(apiBase), [apiBase]);
}

export function useQaBootstrapLoaderWithSprints(apiBase: string) {
  return useCallback(async (): Promise<QaBootstrapWithSprints> => {
    const [core, sprintPayload] = await Promise.all([
      loadQaBootstrapCore(apiBase),
      apiRequest<{ sprints: SprintInfo[] }>(`${apiBase}/api/sprints`),
    ]);
    return { ...core, sprints: sprintPayload.sprints || [] };
  }, [apiBase]);
}
