import { DocsLink } from "@/components/ui/docs-link";
import {
	EmptyState,
	EmptyStateActions,
	EmptyStateDescription,
	EmptyStateIcon,
	EmptyStateTitle,
} from "@/components/ui/empty-state";

export const DeploymentsEmptyState = () => (
	<EmptyState>
		<div className="flex items-center gap-3">
			<EmptyStateIcon id="Workflow" />
			<EmptyStateIcon id="MoreHorizontal" />
			<EmptyStateIcon id="Rocket" />
		</div>
		<EmptyStateTitle>Aucun deployment visible</EmptyStateTitle>
		<EmptyStateDescription>
			Aucun deployment n'existe encore, ou vos rôles ne vous donnent accès à
			aucun d'entre eux.
		</EmptyStateDescription>
		<EmptyStateActions>
			<DocsLink id="deployments-guide" />
		</EmptyStateActions>
	</EmptyState>
);
