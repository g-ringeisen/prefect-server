import type { ReactNode } from "react";

export function PageHeader({ title, actions }: { title: string; actions?: ReactNode }) {
	return (
		<div className="flex items-center justify-between">
			<h1 className="text-2xl font-semibold">{title}</h1>
			{actions}
		</div>
	);
}
