import { getAclTagPrefix } from "@/api/ui-settings";
import { Icon } from "@/components/ui/icons";
import { cn } from "@/utils";
import { Badge, type BadgeProps } from "./badge";

type TagBadgeProps = {
	tag: string;
	variant?: BadgeProps["variant"];
	onRemove?: () => void;
	onClick?: () => void;
	className?: string;
};

/** ACL tags (prefix from the server) show in orange, without their prefix. */
export const splitAclTag = (tag: string): { isAcl: boolean; label: string } => {
	const prefix = getAclTagPrefix();
	return tag.startsWith(prefix) && tag.length > prefix.length
		? { isAcl: true, label: tag.slice(prefix.length) }
		: { isAcl: false, label: tag };
};

export const TagBadge = ({
	tag,
	variant,
	onRemove,
	onClick,
	className,
}: TagBadgeProps) => {
	const { isAcl, label } = splitAclTag(tag);
	return (
		<Badge
			variant={variant}
			className={cn(
				"ml-1 max-w-40",
				isAcl && "border-transparent bg-orange-500 text-white",
				onClick && "cursor-pointer hover:bg-accent",
				className,
			)}
			title={tag}
			onClick={onClick}
		>
			<span className="truncate">{label}</span>
			{onRemove && (
				<button
					type="button"
					onClick={onRemove}
					className="text-muted-foreground hover:text-foreground rounded-sm focus-visible:outline-hidden focus-visible:ring-1 focus-visible:ring-ring"
					aria-label={`Remove ${tag} tag`}
				>
					<Icon id="X" size={14} />
				</button>
			)}
		</Badge>
	);
};
