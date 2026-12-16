import type { UseQueryResult } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { ApiError } from "@/api/service";
import { Skeleton } from "@/components/ui/skeleton";

/** Loading, error (403 = missing right) and empty states around a list query. */
export function QueryState<T>({
	query,
	empty,
	children,
}: {
	query: UseQueryResult<T[]>;
	empty: string;
	children: (data: T[]) => ReactNode;
}) {
	if (query.isPending) {
		return <Skeleton className="h-40 w-full" />;
	}
	if (query.isError) {
		const forbidden = query.error instanceof ApiError && query.error.status === 403;
		return (
			<p className="text-sm text-destructive">
				{forbidden ? "Vous n'avez pas les droits nécessaires." : query.error.message}
			</p>
		);
	}
	if (query.data.length === 0) {
		return <p className="text-sm text-muted-foreground">{empty}</p>;
	}
	return <>{children(query.data)}</>;
}
