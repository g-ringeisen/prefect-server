// Adapted from ui-v2 `src/components/deployments/data-table/cells.tsx` (see NOTICE.md):
// the actions menu is replaced by a "Lancer" button (quick run).
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { subSeconds } from "date-fns";
import { secondsInWeek } from "date-fns/constants";
import { useCallback, useState } from "react";
import type { DeploymentWithFlow } from "@/api/deployments";
import { buildFilterFlowRunsQuery } from "@/api/flow-runs";
import { Can } from "@/auth";
import { useQuickRun } from "@/components/deployments/use-quick-run";
import { Button } from "@/components/ui/button";
import { FlowRunActivityBarChart } from "@/components/ui/flow-run-activity-bar-graph";
import { Icon } from "@/components/ui/icons";
import useDebounce from "@/hooks/use-debounce";
import { useNow } from "@/hooks/use-now";
import type { CellContext } from "@/lib/tanstack-table";

export const RunCell = ({ row }: CellContext<DeploymentWithFlow, unknown>) => (
	<div className="flex flex-row justify-end">
		<Can scopes={["run_deployments"]}>
			<RunButton deployment={row.original} />
		</Can>
	</div>
);

const RunButton = ({ deployment }: { deployment: DeploymentWithFlow }) => {
	const { onQuickRun, isPending, hasRequiredParameters } = useQuickRun(deployment);
	return (
		<Button
			size="sm"
			variant="outline"
			loading={isPending}
			disabled={isPending || hasRequiredParameters}
			title={
				hasRequiredParameters
					? "Ce deployment a des paramètres obligatoires : lancement personnalisé à venir."
					: "Lancer un run avec les paramètres par défaut"
			}
			onClick={(event) => {
				event.stopPropagation();
				onQuickRun();
			}}
		>
			Lancer <Icon id="Play" className="size-4" />
		</Button>
	);
};

const BAR_WIDTH = 8;
const BAR_GAP = 4;

export const ActivityCell = ({
	row,
}: CellContext<DeploymentWithFlow, unknown>) => {
	const [numberOfBars, setNumberOfBars] = useState<number>(0);
	const debouncedNumberOfBars = useDebounce(numberOfBars, 150);

	const chartRef = useCallback((node: HTMLDivElement | null) => {
		if (!node) return;

		const updateBars = () => {
			const chartWidth = node.getBoundingClientRect().width;
			setNumberOfBars(Math.floor(chartWidth / (BAR_WIDTH + BAR_GAP)));
		};

		// Set the initial number of bars based on the chart width
		updateBars();

		// Observe the chart for resize events
		const resizeObserver = new ResizeObserver(updateBars);
		resizeObserver.observe(node);
		return () => {
			resizeObserver.disconnect();
		};
	}, []);

	const now = useNow({ interval: 60_000 });
	const startDate = subSeconds(now, secondsInWeek);

	const { data: flowRuns } = useQuery({
		...buildFilterFlowRunsQuery({
			deployments: {
				operator: "and_",
				id: {
					any_: [row.original.id],
				},
			},
			// Bound to the charted window so future scheduled runs don't crowd out recent runs
			flow_runs: {
				operator: "and_",
				start_time: {
					after_: startDate.toISOString(),
					before_: now.toISOString(),
				},
			},
			sort: "START_TIME_DESC",
			limit: debouncedNumberOfBars || numberOfBars,
			offset: 0,
		}),
		placeholderData: keepPreviousData,
		enabled: (debouncedNumberOfBars || numberOfBars) > 0,
	});

	const { flow, ...deployment } = row.original;
	const enrichedFlowRuns =
		flowRuns?.map((flowRun) => ({
			...flowRun,
			deployment,
			flow,
		})) ?? [];

	return (
		<div className="w-full" ref={chartRef}>
			<FlowRunActivityBarChart
				startDate={startDate}
				endDate={now}
				// If debouncedNumberOfBars is 0, use numberOfBars for an asymmetric debounce to avoid rendering an empty chart on initial paint.
				numberOfBars={debouncedNumberOfBars || numberOfBars}
				barWidth={BAR_WIDTH}
				enrichedFlowRuns={enrichedFlowRuns}
				className="h-12 w-full"
				chartId={row.original.id}
			/>
		</div>
	);
};
