import { queryOptions } from "@tanstack/react-query";
import type { components } from "./prefect";
import { getQueryService } from "./service";

export type Role = components["schemas"]["Role"];

export const buildListRolesQuery = () =>
	queryOptions({
		queryKey: ["roles", "list"],
		queryFn: async () => {
			const { data } = await (await getQueryService()).GET("/roles/");
			return data ?? [];
		},
	});
