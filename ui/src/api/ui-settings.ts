/**
 * UI settings served by wf_prefect at `/ui-settings` (same contract as Prefect's UI):
 * where the API is, whether it requires authentication, and the ACL tag prefix.
 */
export type UiSettings = {
	apiUrl: string;
	authRequired: boolean;
	aclTagPrefix: string;
};

type UiSettingsResponse = {
	api_url: string;
	auth: string | null;
	acl_tag_prefix?: string;
};

const DEFAULT_ACL_TAG_PREFIX = "ACL:";
let aclTagPrefix = DEFAULT_ACL_TAG_PREFIX;

/**
 * Prefix of the ACL tags (`RBAC_ACL_TAG_PREFIX` on the server). Synchronous: the
 * settings are loaded by the AuthProvider before any page renders.
 */
export const getAclTagPrefix = (): string => aclTagPrefix;

let settings: Promise<UiSettings> | null = null;

export function loadUiSettings(): Promise<UiSettings> {
	settings ??= (async () => {
		const response = await fetch("/ui-settings");
		if (!response.ok) {
			settings = null;
			throw new Error(`Failed to load UI settings: status ${response.status}`);
		}
		const data = (await response.json()) as UiSettingsResponse;
		aclTagPrefix = data.acl_tag_prefix || DEFAULT_ACL_TAG_PREFIX;
		return {
			// In development the Vite proxy forwards /api to the server (same origin).
			apiUrl: import.meta.env.DEV ? "/api" : data.api_url,
			authRequired: Boolean(data.auth),
			aclTagPrefix,
		};
	})();
	return settings;
}
