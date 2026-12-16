import { useQueryClient } from "@tanstack/react-query";
import { type ReactNode, useCallback, useEffect, useMemo, useState } from "react";
import type { components } from "@/api/prefect";
import { UNAUTHORIZED_EVENT } from "@/api/service";
import { loadUiSettings } from "@/api/ui-settings";
import { AuthContext, type AuthState } from "./auth-context";
import {
	type Credentials,
	clearCredentials,
	getAuthorizationHeader,
	storeAuthorizationHeader,
	toAuthorizationHeader,
} from "./credentials";

type UserInfo = components["schemas"]["UserInfo"];

/** `GET /me` with an explicit header (to validate credentials before storing them). */
async function fetchMe(apiUrl: string, authorization: string | null): Promise<UserInfo | null> {
	const response = await fetch(`${apiUrl}/me`, {
		headers: authorization ? { Authorization: authorization } : {},
	});
	if (response.status === 401) {
		return null;
	}
	if (!response.ok) {
		throw new Error(`GET /me failed: status ${response.status}`);
	}
	return (await response.json()) as UserInfo;
}

export function AuthProvider({ children }: { children: ReactNode }) {
	const queryClient = useQueryClient();
	const [isLoading, setIsLoading] = useState(true);
	const [authRequired, setAuthRequired] = useState(true);
	const [me, setMe] = useState<UserInfo | null>(null);
	const [error, setError] = useState<string | null>(null);

	const signOut = useCallback(() => {
		clearCredentials();
		setMe(null);
		queryClient.clear();
	}, [queryClient]);

	useEffect(() => {
		window.addEventListener(UNAUTHORIZED_EVENT, signOut);
		return () => window.removeEventListener(UNAUTHORIZED_EVENT, signOut);
	}, [signOut]);

	useEffect(() => {
		void (async () => {
			try {
				const settings = await loadUiSettings();
				setAuthRequired(settings.authRequired);
				const stored = getAuthorizationHeader();
				if (stored || !settings.authRequired) {
					const user = await fetchMe(settings.apiUrl, stored);
					if (stored && !user?.is_authenticated) {
						clearCredentials();
					}
					setMe(user);
				}
			} catch (err) {
				setError(err instanceof Error ? err.message : String(err));
			} finally {
				setIsLoading(false);
			}
		})();
	}, []);

	const signIn = useCallback(async (credentials: Credentials) => {
		const { apiUrl } = await loadUiSettings();
		const header = toAuthorizationHeader(credentials);
		const user = await fetchMe(apiUrl, header);
		if (!user?.is_authenticated) {
			return { success: false, error: "Identifiants invalides." };
		}
		storeAuthorizationHeader(header);
		setMe(user);
		return { success: true };
	}, []);

	const value = useMemo<AuthState>(
		() => ({
			isLoading,
			authRequired,
			// Without authentication on the server, everyone is signed in with every right.
			isAuthenticated: !authRequired || Boolean(me?.is_authenticated),
			me,
			error,
			signIn,
			signOut,
		}),
		[isLoading, authRequired, me, error, signIn, signOut],
	);

	return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
