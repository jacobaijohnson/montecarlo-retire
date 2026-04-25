import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { simulations } from "@/lib/api/endpoints";
import { useAuthStore } from "@/lib/store/auth-store";
import type { SimulationRequest } from "@/types";

function useUserId() {
  return useAuthStore((s) => s.user?.id ?? "anon");
}

export function useLatestSimulation(scenarioId: string) {
  const userId = useUserId();
  return useQuery({
    queryKey: ["simulation", userId, scenarioId, "latest"],
    queryFn: () => simulations.latest(scenarioId).then((res) => res.data),
    enabled: !!scenarioId,
    retry: false,
  });
}

export function useRunSimulation(scenarioId: string) {
  const userId = useUserId();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (data?: SimulationRequest) =>
      simulations.run(scenarioId, data).then((res) => res.data),
    onSuccess: () => {
      queryClient.invalidateQueries({
        queryKey: ["simulation", userId, scenarioId],
      });
      queryClient.invalidateQueries({ queryKey: ["scenarios", userId] });
    },
  });
}

export function useSensitivityAnalysis(scenarioId: string) {
  const userId = useUserId();
  return useQuery({
    queryKey: ["simulation", userId, scenarioId, "sensitivity"],
    queryFn: () =>
      simulations.sensitivityAnalysis(scenarioId).then((res) => res.data),
    enabled: !!scenarioId,
  });
}

export function useWhatIfScenarios(scenarioId: string) {
  const userId = useUserId();
  return useQuery({
    queryKey: ["simulation", userId, scenarioId, "what-if"],
    queryFn: () =>
      simulations.whatIfScenarios(scenarioId).then((res) => res.data),
    enabled: !!scenarioId,
  });
}

export function useTaxOptimization(scenarioId: string) {
  const userId = useUserId();
  return useQuery({
    queryKey: ["simulation", userId, scenarioId, "tax"],
    queryFn: () =>
      simulations.taxOptimization(scenarioId).then((res) => res.data),
    enabled: !!scenarioId,
  });
}
