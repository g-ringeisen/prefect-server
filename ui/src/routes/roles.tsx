import { useQuery } from "@tanstack/react-query";
import { createFileRoute } from "@tanstack/react-router";
import { buildListRolesQuery } from "@/api/roles";
import { PageHeader } from "@/components/layout/page-header";
import { QueryState } from "@/components/layout/query-state";
import { Badge } from "@/components/ui/badge";

export const Route = createFileRoute("/roles")({
	component: RolesPage,
});

function RolesPage() {
	const query = useQuery(buildListRolesQuery());

	return (
		<div className="flex flex-col gap-4">
			<PageHeader title="Rôles" />
			<QueryState query={query} empty="Aucun rôle.">
				{(roles) => (
					<div className="overflow-hidden rounded-lg border bg-card">
						<table className="w-full text-sm">
							<thead className="border-b bg-muted/50 text-left text-muted-foreground">
								<tr>
									<th className="px-4 py-2 font-medium">Nom</th>
									<th className="px-4 py-2 font-medium">ACL</th>
									<th className="px-4 py-2 font-medium">Scopes</th>
								</tr>
							</thead>
							<tbody>
								{roles.map((role) => (
									<tr key={role.id} className="border-b align-top last:border-0">
										<td className="px-4 py-2 font-medium">{role.name}</td>
										<td className="px-4 py-2">
											<div className="flex flex-wrap gap-1">
												{role.acl_unrestricted ? (
													<Badge variant="secondary">Voit tout</Badge>
												) : role.acl_tags?.length ? (
													role.acl_tags.map((tag) => (
														<Badge key={tag} variant="outline">
															{tag}
														</Badge>
													))
												) : (
													<span className="text-muted-foreground">Aucun accès</span>
												)}
											</div>
										</td>
										<td className="px-4 py-2 text-muted-foreground">
											{role.scopes?.length ? role.scopes.join(", ") : "—"}
										</td>
									</tr>
								))}
							</tbody>
						</table>
					</div>
				)}
			</QueryState>
		</div>
	);
}
