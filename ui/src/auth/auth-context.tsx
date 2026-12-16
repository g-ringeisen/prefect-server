import { createContext, useContext } from "react";
import type { components } from "@/api/prefect";
import type { Credentials } from "./credentials";

export type AuthState = {
	isLoading: boolean;
	/** False when the server has no authentication: every right is granted. */
	authRequired: boolean;
	isAuthenticated: boolean;
	/** Result of `GET /me`: identity, scopes and tag ACL. */
	me: components["schemas"]["UserInfo"] | null;
	error: string | null;
	signIn: (credentials: Credentials) => Promise<{ success: boolean; error?: string }>;
	signOut: () => void;
};

export const AuthContext = createContext<AuthState | null>(null);

export function useAuth(): AuthState {
	const context = useContext(AuthContext);
	if (!context) {
		throw new Error("useAuth must be used within an AuthProvider");
	}
	return context;
}
