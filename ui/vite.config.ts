import path from "node:path";
import { TanStackRouterVite } from "@tanstack/router-plugin/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// Served at "/" by wf_prefect (`wf_prefect start`) from ui/dist, like Prefect serves
// its own UI. In development, `npm run dev` proxies the API to a running server.
const apiTarget = process.env.WF_PREFECT_API_TARGET ?? "http://127.0.0.1:4200";

export default defineConfig({
	plugins: [TanStackRouterVite({ autoCodeSplitting: true }), react()],
	resolve: {
		alias: { "@": path.resolve(import.meta.dirname, "./src") },
	},
	server: {
		proxy: {
			"/api": { target: apiTarget, changeOrigin: true, ws: true },
			"/ui-settings": { target: apiTarget, changeOrigin: true },
		},
	},
	build: { sourcemap: false },
});
