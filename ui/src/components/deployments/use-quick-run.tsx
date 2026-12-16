// Adapted from ui-v2 `src/components/deployments/use-quick-run.tsx` (see NOTICE.md):
// no parameters dialog yet (deployments with required parameters cannot be quick-run)
// and no link to the flow run page, which does not exist yet.
import { toast } from "sonner";
import type { Deployment } from "@/api/deployments";
import { type FlowRun, useDeploymentCreateFlowRun } from "@/api/flow-runs";

const DEPLOYMENT_QUICK_RUN_PAYLOAD = {
	state: {
		type: "SCHEDULED",
		message: "Run from the wf_prefect UI with defaults",
		state_details: {
			deferred: false,
			untrackable_result: false,
			pause_reschedule: false,
		},
	},
} as const;

/** Creates a flow run of `deployment` with its default parameters, with toasts. */
export const useQuickRun = (
	deployment: Deployment,
	{ onRunCreated }: { onRunCreated?: (flowRun: FlowRun) => void } = {},
) => {
	const { createDeploymentFlowRun, isPending } = useDeploymentCreateFlowRun();
	const requiredParameters = deployment.parameter_openapi_schema?.required;
	const hasRequiredParameters =
		Array.isArray(requiredParameters) && requiredParameters.length > 0;

	const onQuickRun = () => {
		if (isPending || hasRequiredParameters) {
			return;
		}
		createDeploymentFlowRun(
			{ id: deployment.id, ...DEPLOYMENT_QUICK_RUN_PAYLOAD },
			{
				onSuccess: (res) => {
					toast.success("Run créé", {
						description: (
							<p>
								<span className="font-bold">{res.name}</span> planifié pour
								démarrer <span className="font-bold">maintenant</span>
							</p>
						),
					});
					onRunCreated?.(res);
				},
				onError: (error) => {
					toast.error(error.message || "Erreur inconnue à la création du run.");
				},
			},
		);
	};

	return { onQuickRun, isPending, hasRequiredParameters };
};
