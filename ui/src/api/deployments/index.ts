// Adapted from ui-v2 `src/api/deployments/index.ts` (see NOTICE.md): only the
// queries the deployments list needs.
import { keepPreviousData, queryOptions } from "@tanstack/react-query";
import type { components } from "@/api/prefect";
import { getQueryService } from "@/api/service";

export type Deployment = components["schemas"]["DeploymentResponse"];
export type DeploymentWithFlow = Deployment & {
	flow?: components["schemas"]["Flow"];
};
export type DeploymentsFilter = components["schemas"]["Body_read_deployments"];

/**
 * ```
 * all          => ['deployments']
 * lists        => ['deployments', 'list']
 * list-filter  => ['deployments', 'list', 'filter', { ...filter }]
 * counts       => ['deployments', 'counts']
 * count        => ['deployments', 'counts', { ...filter }]
 * ```
 */
export const queryKeyFactory = {
	all: () => ["deployments"] as const,
	lists: () => [...queryKeyFactory.all(), "list"] as const,
	"lists-filter": () => [...queryKeyFactory.lists(), "filter"] as const,
	"list-filter": (filter: DeploymentsFilter) =>
		[...queryKeyFactory["lists-filter"](), filter] as const,
	counts: () => [...queryKeyFactory.all(), "counts"] as const,
	count: (filter: DeploymentsFilter) =>
		[...queryKeyFactory.counts(), filter] as const,
};

/** Deployments matching `filter`; the server only returns those the ACL lets the user see. */
export const buildFilterDeploymentsQuery = (
	filter: DeploymentsFilter = { offset: 0, sort: "CREATED_DESC" },
	{
		enabled = true,
		refetchInterval = 30_000,
	}: { enabled?: boolean; refetchInterval?: number } = {},
) =>
	queryOptions({
		queryKey: queryKeyFactory["list-filter"](filter),
		queryFn: async () => {
			const res = await (await getQueryService()).POST("/deployments/filter", {
				body: filter,
			});
			return res.data ?? [];
		},
		placeholderData: keepPreviousData,
		enabled,
		refetchInterval,
	});

export const buildCountDeploymentsQuery = (
	filter: DeploymentsFilter = { offset: 0, sort: "NAME_ASC" },
) =>
	queryOptions({
		queryKey: queryKeyFactory.count(filter),
		queryFn: async () => {
			const res = await (await getQueryService()).POST("/deployments/count", {
				body: filter,
			});
			return res.data ?? 0;
		},
		refetchInterval: 30_000,
		placeholderData: keepPreviousData,
	});
