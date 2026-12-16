import type { QueryClient } from "@tanstack/react-query";
import { createRootRouteWithContext, Outlet } from "@tanstack/react-router";
import { AppShell } from "@/components/layout/app-shell";
import { LoginPage } from "@/components/login-page";
import { Icon } from "@/components/ui/icons";
import { useAuth } from "@/auth";

export const Route = createRootRouteWithContext<{ queryClient: QueryClient }>()({
	component: RootComponent,
});

function RootComponent() {
	const { isLoading, isAuthenticated, error } = useAuth();

	if (isLoading) {
		return (
			<div className="flex h-screen items-center justify-center">
				<Icon id="Loader2" className="size-6 animate-spin text-muted-foreground" />
			</div>
		);
	}
	if (error) {
		return <div className="p-8 text-destructive">Serveur injoignable : {error}</div>;
	}
	if (!isAuthenticated) {
		return <LoginPage />;
	}
	return (
		<AppShell>
			<Outlet />
		</AppShell>
	);
}
