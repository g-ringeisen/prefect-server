import type { ReactNode } from "react";
import { useAuth } from "./auth-context";

/**
 * Rights of the signed-in user, from `GET /me`. Display only: the server enforces
 * every scope and ACL rule whatever the UI shows.
 */
export function usePermissions() {
	const { authRequired, me } = useAuth();
	const scopes = new Set(me?.scopes ?? []);

	/** True if the user has the `admin` scope or at least one of `required`. */
	const can = (...required: string[]) =>
		!authRequired || scopes.has("admin") || required.some((scope) => scopes.has(scope));

	return {
		can,
		isAdmin: !authRequired || scopes.has("admin"),
		acl: me?.acl ?? null,
	};
}

/** Renders `children` only if the user has one of `scopes` (or `admin`), else `fallback`. */
export function Can({
	scopes,
	children,
	fallback = null,
}: {
	scopes: string[];
	children: ReactNode;
	fallback?: ReactNode;
}) {
	const { can } = usePermissions();
	return <>{can(...scopes) ? children : fallback}</>;
}
