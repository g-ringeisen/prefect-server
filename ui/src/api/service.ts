import createClient, { type Middleware } from "openapi-fetch";
import { clearCredentials, getAuthorizationHeader } from "@/auth/credentials";
import type { paths } from "./prefect";
import { loadUiSettings } from "./ui-settings";

/** Fired when the API answers 401: the UI goes back to the login page. */
export const UNAUTHORIZED_EVENT = "auth:unauthorized";

export class ApiError extends Error {
	constructor(
		readonly status: number,
		message: string,
	) {
		super(message);
	}
}

const authMiddleware: Middleware = {
	onRequest({ request }) {
		const header = getAuthorizationHeader();
		if (header) {
			request.headers.set("Authorization", header);
		}
		return request;
	},
	onResponse({ response }) {
		if (response.status === 401) {
			clearCredentials();
			window.dispatchEvent(new Event(UNAUTHORIZED_EVENT));
		}
	},
};

const throwOnError: Middleware = {
	async onResponse({ response }) {
		if (!response.ok) {
			const body = (await response
				.clone()
				.json()
				.catch(() => ({}))) as Record<string, unknown>;
			const message = (body.detail ?? body.exception_message ?? response.statusText) as string;
			throw new ApiError(response.status, typeof message === "string" ? message : JSON.stringify(message));
		}
	},
};

let client: ReturnType<typeof createClient<paths>> | null = null;

/** Typed client of the wf_prefect API (Prefect routes plus /me, /accounts, /roles). */
export async function getQueryService() {
	if (!client) {
		const { apiUrl } = await loadUiSettings();
		client = createClient<paths>({ baseUrl: apiUrl });
		client.use(authMiddleware);
		client.use(throwOnError);
	}
	return client;
}
