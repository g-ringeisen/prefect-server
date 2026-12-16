import { type FormEvent, useState } from "react";
import { type Credentials, useAuth } from "@/auth";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

type Mode = "password" | "apiKey";

export function LoginPage() {
	const { signIn } = useAuth();
	const [mode, setMode] = useState<Mode>("password");
	const [username, setUsername] = useState("");
	const [password, setPassword] = useState("");
	const [apiKey, setApiKey] = useState("");
	const [error, setError] = useState<string | null>(null);
	const [submitting, setSubmitting] = useState(false);

	const onSubmit = async (event: FormEvent) => {
		event.preventDefault();
		setSubmitting(true);
		setError(null);
		const credentials: Credentials =
			mode === "password" ? { kind: "password", username, password } : { kind: "apiKey", apiKey };
		try {
			const result = await signIn(credentials);
			if (!result.success) {
				setError(result.error ?? "Connexion refusée.");
			}
		} catch (err) {
			setError(err instanceof Error ? err.message : String(err));
		} finally {
			setSubmitting(false);
		}
	};

	return (
		<div className="flex min-h-screen items-center justify-center bg-background p-4">
			<Card className="w-full max-w-sm">
				<CardHeader>
					<CardTitle>WurthETL</CardTitle>
					<CardDescription>Connectez-vous pour accéder aux flux.</CardDescription>
				</CardHeader>
				<CardContent>
					<form className="flex flex-col gap-4" onSubmit={(e) => void onSubmit(e)}>
						<div className="flex gap-2 text-sm">
							<Button
								type="button"
								size="sm"
								variant={mode === "password" ? "secondary" : "ghost"}
								onClick={() => setMode("password")}
							>
								Identifiant
							</Button>
							<Button
								type="button"
								size="sm"
								variant={mode === "apiKey" ? "secondary" : "ghost"}
								onClick={() => setMode("apiKey")}
							>
								Clé API
							</Button>
						</div>
						{mode === "password" ? (
							<>
								<div className="flex flex-col gap-2">
									<Label htmlFor="username">Identifiant</Label>
									<Input
										id="username"
										autoComplete="username"
										value={username}
										onChange={(e) => setUsername(e.target.value)}
										required
									/>
								</div>
								<div className="flex flex-col gap-2">
									<Label htmlFor="password">Mot de passe</Label>
									<Input
										id="password"
										type="password"
										autoComplete="current-password"
										value={password}
										onChange={(e) => setPassword(e.target.value)}
										required
									/>
								</div>
							</>
						) : (
							<div className="flex flex-col gap-2">
								<Label htmlFor="api-key">Clé API</Label>
								<Input
									id="api-key"
									type="password"
									value={apiKey}
									onChange={(e) => setApiKey(e.target.value)}
									required
								/>
							</div>
						)}
						{error && <p className="text-sm text-destructive">{error}</p>}
						<Button type="submit" loading={submitting}>
							Se connecter
						</Button>
					</form>
				</CardContent>
			</Card>
		</div>
	);
}
