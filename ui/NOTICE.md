# Third-party code

Some files of this UI are copied, unchanged or adapted, from Prefect's `ui-v2`
(https://github.com/PrefectHQ/prefect, Apache License 2.0), taken from the
`prefect-rbac` checkout at commit `42dc77457`:

| Here | Origin (`ui-v2/`) |
|---|---|
| `src/index.css`, `postcss.config.js`, `tsconfig.json`, `tsconfig.node.json` | same paths (adapted) |
| `public/fonts/` (Geist, SIL Open Font License) | `public/fonts/` |
| `src/utils/css.ts` | `src/utils/css.ts` |
| `src/hooks/use-debounce.ts` | `src/hooks/use-debounce.ts` |
| `src/components/ui/{button,badge,icons}/`, `input.tsx`, `label.tsx`, `card.tsx`, `skeleton.tsx` | `src/components/ui/` |
| `src/components/ui/{chart,command,data-table,dialog,empty-state,hover-card,pagination,popover,route-error-state,select,table,tag-badge-group,tooltip}.tsx` | `src/components/ui/` |
| `src/components/ui/{combobox,cron-input,docs-link,schedule-badge,state-badge,status-badge,tags-select}/` | `src/components/ui/` |
| `src/components/ui/tag-badge.tsx` (adapted: ACL tags in orange, without their prefix) | `src/components/ui/tag-badge.tsx` |
| `src/components/ui/flow-run-activity-bar-graph/` (adapted: no links to flow/flow run pages) | same path |
| `src/components/deployments/data-table/` (adapted: no links, "Lancer" button instead of the actions menu, French labels) | same path |
| `src/components/deployments/{deployment-tags-select.tsx,pinned-deployments/,empty-state/}` (empty state reworded) | same paths |
| `src/components/deployments/use-quick-run.tsx` (adapted: no parameters dialog, no flow run link) | same path |
| `src/routes/deployments.tsx` (adapted) | `src/routes/deployments/index.tsx` |
| `src/api/deployments/` (subset), `src/api/flow-runs.ts`, `src/api/flows.ts` (subsets), `src/api/error-utils.ts` | `src/api/deployments/`, `src/api/flow-runs/index.ts`, `src/api/flows/index.ts`, `src/api/error-utils.ts` |
| `src/hooks/{use-animated-reorder,use-is-overflowing,use-local-storage,use-now,use-page-size-preference}.ts` | `src/hooks/` |
| `src/lib/tanstack-table.ts`, `src/utils/{seconds,state-colors,utils}.ts` | same paths |

When copying more components, add them here with the commit they come from, so
upstream fixes can be found later.
