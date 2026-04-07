import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { simulations } from "@/lib/api/endpoints";
import type { SimulationRequest } from "@/types";

export function useLatestSimulation(scenarioId: string) {
  return useQuery({
    queryKey: ["simulation", scenarioId, "latest"],
    queryFn: () => simulations.latest(scenarioId).then((res) => res.data),
    enabled: !!scenarioId,
    retry: false,
  });
}

export function useRunSimulation(scenarioId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (data?: SimulationRequest) =>
      simulations.run(scenarioId, data).then((res) => res.data),
    onSuccess: () => {
      queryClient.invalidateQueries({
        queryKey: ["simulation", scenarioId],
      });
      queryClient.invalidateQueries({ queryKey: ["scenarios"] });
    },
  });
}

export function useSensitivityAnalysis(scenarioId: string) {
  return useQuery({
    queryKey: ["simulation", scenarioId, "sensitivity"],
    queryFn: () =>
      simulations.sensitivityAnalysis(scenarioId).then((res) => res.data),
    enabled: !!scenarioId,
  });
}

export function useWhatIfScenarios(scenarioId: string) {
  return useQuery({
    queryKey: ["simulation", scenarioId, "what-if"],
    queryFn: () =>
      simulations.whatIfScenarios(scenarioId).then((res) => res.data),
    enabled: !!scenarioId,
  });
}

export function useTaxOptimization(scenarioId: string) {
  return useQuery({
    queryKey: ["simulation", scenarioId, "tax"],
    queryFn: () =>
      simulations.taxOptimization(scenarioId).then((res) => res.data),
    enabled: !!scenarioId,
  });
}
