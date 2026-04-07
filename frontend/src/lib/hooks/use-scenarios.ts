import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { scenarios } from "@/lib/api/endpoints";
import type { ScenarioCreate } from "@/types";

export function useScenarios() {
  return useQuery({
    queryKey: ["scenarios"],
    queryFn: () => scenarios.list().then((res) => res.data),
  });
}

export function useScenario(id: string) {
  return useQuery({
    queryKey: ["scenario", id],
    queryFn: () => scenarios.get(id).then((res) => res.data),
    enabled: !!id,
  });
}

export function useCreateScenario() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (data: ScenarioCreate) =>
      scenarios.create(data).then((res) => res.data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["scenarios"] });
    },
  });
}

export function useUpdateScenario(id: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (data: Partial<ScenarioCreate>) =>
      scenarios.update(id, data).then((res) => res.data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["scenarios"] });
      queryClient.invalidateQueries({ queryKey: ["scenario", id] });
    },
  });
}

export function useDeleteScenario() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => scenarios.delete(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["scenarios"] });
    },
  });
}

export function useCloneScenario() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, name }: { id: string; name?: string }) =>
      scenarios.clone(id, name).then((res) => res.data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["scenarios"] });
    },
  });
}
