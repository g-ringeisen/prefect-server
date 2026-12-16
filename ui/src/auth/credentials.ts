/**
 * Credentials of the signed-in user, kept for the browser tab only (sessionStorage):
 * the value of the `Authorization` header (Basic credentials or Bearer API key).
 */
const STORAGE_KEY = "wf-prefect-authorization";

export type Credentials =
	| { kind: "password"; username: string; password: string }
	| { kind: "apiKey"; apiKey: string };

export function toAuthorizationHeader(credentials: Credentials): string {
	return credentials.kind === "password"
		? `Basic ${btoa(`${credentials.username}:${credentials.password}`)}`
		: `Bearer ${credentials.apiKey}`;
}

export function getAuthorizationHeader(): string | null {
	return sessionStorage.getItem(STORAGE_KEY);
}

export function storeAuthorizationHeader(header: string): void {
	sessionStorage.setItem(STORAGE_KEY, header);
}

export function clearCredentials(): void {
	sessionStorage.removeItem(STORAGE_KEY);
}
