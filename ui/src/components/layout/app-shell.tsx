import { Link } from "@tanstack/react-router";
import type { ReactNode } from "react";
import { useAuth, usePermissions } from "@/auth";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Icon, type IconId } from "@/components/ui/icons";
import { TagBadge } from "@/components/ui/tag-badge";

type NavItem = { to: string; label: string; icon: IconId; scopes: string[] };

// Each entry is shown only if the user has one of its scopes (same as the API requires).
const NAV_ITEMS: NavItem[] = [
	{ to: "/deployments", label: "Deployments", icon: "Rocket", scopes: ["see_deployments"] },
	{ to: "/roles", label: "Rôles", icon: "Cog", scopes: ["manage_roles"] },
];

export function AppShell({ children }: { children: ReactNode }) {
	const { me, authRequired, signOut } = useAuth();
	const { can, acl } = usePermissions();

	return (
		<div className="flex min-h-screen bg-background">
			<aside className="flex w-60 shrink-0 flex-col border-r bg-card">
				<div className="px-4 py-5 text-lg font-semibold">WurthETL</div>
				<nav className="flex flex-1 flex-col gap-1 px-2">
					{NAV_ITEMS.filter((item) => can(...item.scopes)).map((item) => (
						<Link
							key={item.to}
							to={item.to}
							className="flex items-center gap-2 rounded-md px-3 py-2 text-sm hover:bg-accent"
							activeProps={{ className: "bg-accent font-medium" }}
						>
							<Icon id={item.icon} className="size-4" />
							{item.label}
						</Link>
					))}
				</nav>
				{authRequired && me?.is_authenticated && (
					<div className="flex flex-col gap-2 border-t p-4 text-sm">
						<div className="font-medium">{me.display_name}</div>
						<div className="flex flex-wrap gap-1">
							{acl?.unrestricted ? (
								<Badge variant="secondary">Voit tout</Badge>
							) : (
								acl?.tags.map((tag) => <TagBadge key={tag} tag={tag} className="ml-0" />)
							)}
						</div>
						<Button variant="outline" size="sm" onClick={signOut}>
							Se déconnecter
						</Button>
					</div>
				)}
			</aside>
			<main className="flex-1 overflow-auto p-6">{children}</main>
		</div>
	);
}
