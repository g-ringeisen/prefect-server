// Adapted from ui-v2 `src/api/flows/index.ts` (see NOTICE.md): list query only.
import { keepPreviousData, queryOptions } from "@tanstack/react-query";
import type { components } from "@/api/prefect";
import { getQueryService } from "@/api/service";

export type Flow = components["schemas"]["Flow"];
export type FlowsFilter = components["schemas"]["Body_read_flows"];

export const queryKeyFactory = {
	all: () => ["flows"] as const,
	lists: () => [...queryKeyFactory.all(), "list"] as const,
	list: (filter: FlowsFilter) => [...queryKeyFactory.lists(), filter] as const,
};

export const buildListFlowsQuery = (
	filter: FlowsFilter = { offset: 0, sort: "CREATED_DESC" },
	{
		enabled = true,
		refetchInterval = 30_000,
	}: { enabled?: boolean; refetchInterval?: number } = {},
) =>
	queryOptions({
		queryKey: queryKeyFactory.list(filter),
		queryFn: async () => {
			const result = await (await getQueryService()).POST("/flows/filter", {
				body: filter,
			});
			return result.data ?? [];
		},
		staleTime: 1000,
		placeholderData: keepPreviousData,
		enabled,
		refetchInterval,
	});
