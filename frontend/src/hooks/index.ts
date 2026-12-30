/* React hooks for HackFusion frontend. */

import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { getGrievances, createGrievance } from "@/lib/api-client";

export function useGrievances(token: string) {
  return useQuery({
    queryKey: ["grievances"],
    queryFn: () => getGrievances(token),
    enabled: !!token,
  });
}

export function useCreateGrievance(token: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: any) => createGrievance(token, body),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["grievances"] });
    },
  });
}
