import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { scenarios } from "@/lib/api/endpoints";
import { useAuthStore } from "@/lib/store/auth-store";
import type { ScenarioCreate } from "@/types";

function useUserId() {
  return useAuthStore((s) => s.user?.id ?? "anon");
}

export function useScenarios() {
  const userId = useUserId();
  return useQuery({
    queryKey: ["scenarios", userId],
    queryFn: () => scenarios.list().then((res) => res.data),
  });
}

export function useScenario(id: string) {
  const userId = useUserId();
  return useQuery({
    queryKey: ["scenario", userId, id],
    queryFn: () => scenarios.get(id).then((res) => res.data),
    enabled: !!id,
  });
}

export function useCreateScenario() {
  const userId = useUserId();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (data: ScenarioCreate) =>
      scenarios.create(data).then((res) => res.data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["scenarios", userId] });
    },
  });
}

export function useUpdateScenario(id: string) {
  const userId = useUserId();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (data: Partial<ScenarioCreate>) =>
      scenarios.update(id, data).then((res) => res.data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["scenarios", userId] });
      queryClient.invalidateQueries({ queryKey: ["scenario", userId, id] });
    },
  });
}

export function useDeleteScenario() {
  const userId = useUserId();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => scenarios.delete(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["scenarios", userId] });
    },
  });
}

export function useCloneScenario() {
  const userId = useUserId();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, name }: { id: string; name?: string }) =>
      scenarios.clone(id, name).then((res) => res.data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["scenarios", userId] });
    },
  });
}
