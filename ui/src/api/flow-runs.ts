// Adapted from ui-v2 `src/api/flow-runs/index.ts` (see NOTICE.md): filter query and
// flow run creation from a deployment.
import { queryOptions, useMutation, useQueryClient } from "@tanstack/react-query";
import type { components } from "@/api/prefect";
import { getQueryService } from "@/api/service";

export type FlowRun = components["schemas"]["FlowRunResponse"];
export type FlowRunsFilter = components["schemas"]["Body_read_flow_runs"];
export type CreateNewFlowRun = components["schemas"]["DeploymentFlowRunCreate"];

export const queryKeyFactory = {
	all: () => ["flowRuns"] as const,
	lists: () => [...queryKeyFactory.all(), "list"] as const,
	filter: (filter: FlowRunsFilter) =>
		[...queryKeyFactory.lists(), "filter", filter] as const,
};

export const buildFilterFlowRunsQuery = (
	filter: FlowRunsFilter = { sort: "ID_DESC", offset: 0 },
	refetchInterval = 30_000,
) =>
	queryOptions({
		queryKey: queryKeyFactory.filter(filter),
		queryFn: async () => {
			const res = await (await getQueryService()).POST("/flow_runs/filter", {
				body: filter,
			});
			return res.data ?? ([] satisfies FlowRun[]);
		},
		staleTime: 1000,
		refetchInterval,
	});

type MutateCreateFlowRun = { id: string } & CreateNewFlowRun;

/** `POST /deployments/{id}/create_flow_run`; refreshes flow run lists on success. */
export const useDeploymentCreateFlowRun = () => {
	const queryClient = useQueryClient();
	const { mutate: createDeploymentFlowRun, ...rest } = useMutation({
		mutationFn: async ({ id, ...body }: MutateCreateFlowRun) => {
			const res = await (await getQueryService()).POST(
				"/deployments/{id}/create_flow_run",
				{ body, params: { path: { id } } },
			);
			if (!res.data) {
				throw new Error("'data' expected");
			}
			return res.data;
		},
		onSuccess: () =>
			queryClient.invalidateQueries({ queryKey: queryKeyFactory.lists() }),
	});
	return { createDeploymentFlowRun, ...rest };
};
