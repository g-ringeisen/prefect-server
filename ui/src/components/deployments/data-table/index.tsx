// Adapted from ui-v2 `src/components/deployments/data-table/index.tsx` (see NOTICE.md):
// no links (no deployment/flow pages yet), "Lancer" as the only action, French labels.
import type {
	ColumnFiltersState,
	ColumnSizingState,
	OnChangeFn,
	PaginationState,
} from "@tanstack/react-table";
import { useCallback } from "react";
import type { DeploymentWithFlow } from "@/api/deployments";
import type { components } from "@/api/prefect";
import { DeploymentTagsSelect } from "@/components/deployments/deployment-tags-select";
import { PinDeploymentButton } from "@/components/deployments/pinned-deployments";
import { Button } from "@/components/ui/button";
import { DataTable } from "@/components/ui/data-table";
import { Icon } from "@/components/ui/icons";
import {
	EmptyState,
	EmptyStateActions,
	EmptyStateDescription,
	EmptyStateIcon,
	EmptyStateTitle,
} from "@/components/ui/empty-state";
import { FlowRunActivityBarGraphTooltipProvider } from "@/components/ui/flow-run-activity-bar-graph";
import { SearchInput } from "@/components/ui/input";
import { ScheduleBadgeGroup } from "@/components/ui/schedule-badge";
import {
	Select,
	SelectContent,
	SelectItem,
	SelectTrigger,
	SelectValue,
} from "@/components/ui/select";
import { StatusBadge } from "@/components/ui/status-badge";
import { TagBadgeGroup } from "@/components/ui/tag-badge-group";
import { useLocalStorage } from "@/hooks/use-local-storage";
import { createColumnHelper, useTable } from "@/lib/tanstack-table";
import { pluralize } from "@/utils";
import { ActivityCell, RunCell } from "./cells";

export type DeploymentsDataTableProps = {
	deployments: DeploymentWithFlow[];
	currentDeploymentsCount: number;
	pageCount: number;
	pagination: PaginationState;
	sort: components["schemas"]["DeploymentSort"];
	columnFilters: ColumnFiltersState;
	onPaginationChange: (pagination: PaginationState) => void;
	onSortChange: (sort: components["schemas"]["DeploymentSort"]) => void;
	onColumnFiltersChange: (columnFilters: ColumnFiltersState) => void;
	filteredCount?: number;
	isPending?: boolean;
	isPlaceholderData?: boolean;
	onClearFilters?: () => void;
};

const columnHelper = createColumnHelper<DeploymentWithFlow>();

const createColumns = () =>
	columnHelper.columns([
		columnHelper.display({
			id: "pin",
			header: () => <span className="sr-only">Pin</span>,
			cell: ({ row }) => (
				<PinDeploymentButton deploymentId={row.original.id} revealOnRowHover />
			),
			enableResizing: false,
			size: 48,
		}),
		columnHelper.display({
			id: "name",
			header: "Deployment",
			cell: ({ row }) => (
				// wf_prefect: no deployment or flow page yet, so no links.
				<div className="flex flex-col">
					<span
						className="text-sm font-medium truncate"
						title={row.original.name}
					>
						{row.original.name}
					</span>

					{row.original.flow && (
						<span
							className="text-xs text-muted-foreground flex items-center gap-1"
							title={row.original.flow.name}
						>
							<Icon id="Workflow" size={12} />
							<span className="truncate">{row.original.flow.name}</span>
						</span>
					)}
				</div>
			),
			size: 200,
			minSize: 120,
		}),
		columnHelper.accessor("status", {
			id: "status",
			header: "Statut",
			cell: ({ row }) => {
				const status = row.original.status;
				if (!status) return null;
				return (
					<div className="min-w-28">
						<StatusBadge status={status} />
					</div>
				);
			},
			size: 120,
			minSize: 100,
		}),
		columnHelper.display({
			id: "activity",
			header: "Activité",
			cell: (props) => (
				<div className="flex flex-row gap-2 items-center min-w-28">
					<ActivityCell {...props} />
				</div>
			),
			enableResizing: false,
			size: 300,
			minSize: 160,
		}),
		columnHelper.display({
			id: "tags",
			header: () => null,
			cell: ({ row }) => <TagBadgeGroup tags={row.original.tags ?? []} />,
			size: 160,
			minSize: 100,
		}),
		columnHelper.display({
			id: "schedules",
			header: "Planifications",
			cell: ({ row }) => {
				const schedules = row.original.schedules;
				if (!schedules || schedules.length === 0) return null;
				return <ScheduleBadgeGroup schedules={schedules} />;
			},
			size: 180,
			minSize: 120,
		}),
		columnHelper.display({
			id: "actions",
			cell: (props) => <RunCell {...props} />,
			enableResizing: false,
			size: 110,
		}),
	]);

const COLUMN_SIZING_STORAGE_KEY = "deployments-table-column-sizing";

export const DeploymentsDataTable = ({
	deployments,
	currentDeploymentsCount,
	pagination,
	pageCount,
	sort,
	columnFilters,
	onPaginationChange,
	onSortChange,
	onColumnFiltersChange,
	filteredCount: filteredCountProp,
	isPending = false,
	isPlaceholderData = false,
	onClearFilters,
}: DeploymentsDataTableProps) => {
	const filteredCount = filteredCountProp ?? deployments.length;
	const showFilteredEmptyState =
		filteredCount === 0 &&
		!isPending &&
		!isPlaceholderData &&
		Boolean(onClearFilters);

	const nameSearchValue = (columnFilters.find(
		(filter) => filter.id === "flowOrDeploymentName",
	)?.value ?? "") as string;
	const tagsSearchValue = (columnFilters.find((filter) => filter.id === "tags")
		?.value ?? []) as string[];

	const handleNameSearchChange = useCallback(
		(value?: string) => {
			const filters = columnFilters.filter(
				(filter) => filter.id !== "flowOrDeploymentName",
			);
			onColumnFiltersChange(
				value ? [...filters, { id: "flowOrDeploymentName", value }] : filters,
			);
		},
		[onColumnFiltersChange, columnFilters],
	);

	const handleTagsSearchChange = useCallback(
		(tags: string[]) => {
			const filters = columnFilters.filter((filter) => filter.id !== "tags");
			onColumnFiltersChange(
				tags.length ? [...filters, { id: "tags", value: tags }] : filters,
			);
		},
		[onColumnFiltersChange, columnFilters],
	);

	const handlePaginationChange: OnChangeFn<PaginationState> = useCallback(
		(updater) => {
			const newPagination =
				typeof updater === "function" ? updater(pagination) : updater;
			onPaginationChange(newPagination);
		},
		[pagination, onPaginationChange],
	);

	const [columnSizing, setColumnSizing] = useLocalStorage<ColumnSizingState>(
		COLUMN_SIZING_STORAGE_KEY,
		{},
	);

	const handleColumnSizingChange: OnChangeFn<ColumnSizingState> = useCallback(
		(updater) => {
			setColumnSizing((prev) =>
				typeof updater === "function" ? updater(prev) : updater,
			);
		},
		[setColumnSizing],
	);

	const table = useTable({
		data: deployments,
		columns: createColumns(),
		getRowId: (deployment) => deployment.id,
		pageCount,
		manualPagination: true,
		enableColumnResizing: true,
		columnResizeMode: "onChange",
		state: {
			pagination,
			columnSizing,
		},
		onPaginationChange: handlePaginationChange,
		onColumnSizingChange: handleColumnSizingChange,
	});
	return (
		<div>
			<div className="grid sm:grid-cols-2 md:grid-cols-12 gap-2 pb-4 items-center">
				<div className="sm:col-span-2 md:col-span-3 lg:col-span-4 md:order-first lg:order-first">
					<p className="text-sm text-muted-foreground">
						{currentDeploymentsCount.toLocaleString("fr-FR")}{" "}
						{pluralize(currentDeploymentsCount, "deployment")}
					</p>
				</div>
				<div className="sm:col-span-2 md:col-span-3 lg:col-span-3">
					<SearchInput
						placeholder="Rechercher un deployment ou un flow"
						value={nameSearchValue}
						onChange={(e) => handleNameSearchChange(e.target.value)}
					/>
				</div>
				<div className="sm:col-span-2 md:col-span-3 lg:col-span-3">
					<DeploymentTagsSelect
						onChange={handleTagsSearchChange}
						value={tagsSearchValue}
					/>
				</div>
				<div className="sm:col-span-2 md:col-span-3 lg:col-span-2">
					<Select
						value={sort}
						onValueChange={(value) => {
							if (
								value === "CREATED_DESC" ||
								value === "UPDATED_DESC" ||
								value === "NAME_ASC" ||
								value === "NAME_DESC"
							)
								onSortChange(value);
						}}
					>
						<SelectTrigger
							aria-label="Tri des deployments"
							className="w-full"
						>
							<SelectValue placeholder="Trier par" />
						</SelectTrigger>
						<SelectContent>
							<SelectItem value="CREATED_DESC">Création</SelectItem>
							<SelectItem value="UPDATED_DESC">Mise à jour</SelectItem>
							<SelectItem value="NAME_ASC">De A à Z</SelectItem>
							<SelectItem value="NAME_DESC">De Z à A</SelectItem>
						</SelectContent>
					</Select>
				</div>
			</div>

			{showFilteredEmptyState ? (
				<DeploymentsFilteredEmptyState onClearFilters={onClearFilters} />
			) : (
				<FlowRunActivityBarGraphTooltipProvider>
					<DataTable table={table} animateRowReorder />
				</FlowRunActivityBarGraphTooltipProvider>
			)}
		</div>
	);
};

const DeploymentsFilteredEmptyState = ({
	onClearFilters,
}: {
	onClearFilters?: () => void;
}) => (
	<EmptyState>
		<EmptyStateIcon id="Search" />
		<EmptyStateTitle>Aucun deployment ne correspond aux filtres</EmptyStateTitle>
		<EmptyStateDescription>
			Modifiez la recherche ou les tags sélectionnés.
		</EmptyStateDescription>
		<EmptyStateActions>
			<Button variant="outline" onClick={onClearFilters}>
				Effacer les filtres
			</Button>
		</EmptyStateActions>
	</EmptyState>
);
