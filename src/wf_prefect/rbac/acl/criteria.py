"""SQL criteria added to every ORM statement on the ACL-bound tables.

A SQLAlchemy `do_orm_execute` listener adds, for a restricted request (see
`context.py`), one condition per Prefect ORM class with `with_loader_criteria`. The
condition is ANDed outside whatever the request asked for, so it also covers counts,
pagination, reads by id (-> not found), joins, and ORM UPDATE / DELETE statements.
Statements written on the raw tables (`Model.__table__`) are NOT covered.

Rules (docs/acl-design.md, 2.3), with T = ACL tags of the user:
  Deployment          tags has any of T
  FlowRun             tags has any of T (they include the deployment's tags)
  Flow                has a visible deployment or a visible flow run
  TaskRun, Log, Artifact, ArtifactCollection, FlowRunState, FlowRunInput
                      flow_run_id is a visible flow run (no flow run -> hidden)
  TaskRunState        task_run_id is a visible task run
  DeploymentSchedule  deployment_id is a visible deployment
"""
from __future__ import annotations

import sqlalchemy as sa
from prefect.server.database import orm_models as orm
from prefect.server.schemas.filters import DeploymentFilterTags, FlowRunFilterTags
from sqlalchemy import event
from sqlalchemy.orm import ORMExecuteState, Session, with_loader_criteria

from .context import AclContext, restricted_acl

# API routes whose results go through these rules (used to document them in OpenAPI).
FILTERED_ROUTE_PREFIXES = (
    "flows/", "deployments/", "flow_runs/", "task_runs/", "logs/", "artifacts/",
    "flow_run_states/", "task_run_states/", "ui/flows/", "ui/flow_runs/", "ui/task_runs/",
)
FILTERED_ROUTE_SUFFIXES = ("/get_scheduled_flow_runs", "/get_runs")


def is_filtered_route(path: str) -> bool:
    path = path.strip("/") + "/"
    return path.startswith(FILTERED_ROUTE_PREFIXES) or path.rstrip("/").endswith(FILTERED_ROUTE_SUFFIXES)


# ORM classes and columns the rules rely on: checked by `upgrade-prefect`.
REQUIRED_ORM_ATTRIBUTES: dict[str, tuple[str, ...]] = {
    "Deployment": ("id", "flow_id", "tags"),
    "FlowRun": ("id", "flow_id", "tags"),
    "Flow": ("id",),
    "TaskRun": ("id", "flow_run_id"),
    "Log": ("flow_run_id",),
    "Artifact": ("flow_run_id",),
    "ArtifactCollection": ("flow_run_id",),
    "FlowRunState": ("flow_run_id",),
    "FlowRunInput": ("flow_run_id",),
    "TaskRunState": ("task_run_id",),
    "DeploymentSchedule": ("deployment_id",),
}


def _criteria_options(acl: AclContext) -> list:
    tags = sorted(acl.tags)
    # Prefect's own filters build the tag conditions (has_any on the JSON tags).
    deployment_visible = DeploymentFilterTags(any_=tags).as_sql_filter()
    flow_run_visible = FlowRunFilterTags(any_=tags).as_sql_filter()

    # correlate(None): never correlate with the enclosing statement, which may itself
    # select from flow_run / deployment (joins), or the IN would change meaning.
    visible_deployment_ids = sa.select(orm.Deployment.id).where(deployment_visible).correlate(None)
    visible_flow_run_ids = sa.select(orm.FlowRun.id).where(flow_run_visible).correlate(None)
    visible_task_run_ids = (
        sa.select(orm.TaskRun.id).where(orm.TaskRun.flow_run_id.in_(visible_flow_run_ids)).correlate(None)
    )
    flows_with_visible_deployment = (
        sa.select(orm.Deployment.flow_id).where(deployment_visible).correlate(None)
    )
    flows_with_visible_run = sa.select(orm.FlowRun.flow_id).where(flow_run_visible).correlate(None)

    rules = {
        orm.Deployment: deployment_visible,
        orm.FlowRun: flow_run_visible,
        orm.Flow: sa.or_(
            orm.Flow.id.in_(flows_with_visible_deployment),
            orm.Flow.id.in_(flows_with_visible_run),
        ),
        orm.TaskRun: orm.TaskRun.flow_run_id.in_(visible_flow_run_ids),
        orm.Log: orm.Log.flow_run_id.in_(visible_flow_run_ids),
        orm.Artifact: orm.Artifact.flow_run_id.in_(visible_flow_run_ids),
        orm.ArtifactCollection: orm.ArtifactCollection.flow_run_id.in_(visible_flow_run_ids),
        orm.FlowRunState: orm.FlowRunState.flow_run_id.in_(visible_flow_run_ids),
        orm.FlowRunInput: orm.FlowRunInput.flow_run_id.in_(visible_flow_run_ids),
        orm.TaskRunState: orm.TaskRunState.task_run_id.in_(visible_task_run_ids),
        orm.DeploymentSchedule: orm.DeploymentSchedule.deployment_id.in_(visible_deployment_ids),
    }
    # Plain expressions (no lambda): the tag values are bound parameters, so cached
    # statements never reuse another user's tags.
    return [with_loader_criteria(cls, where, include_aliases=True) for cls, where in rules.items()]


def _add_acl_criteria(state: ORMExecuteState) -> None:
    acl = restricted_acl()
    if acl is None:
        return
    if not (state.is_select or state.is_update or state.is_delete):
        return
    # Relationship / column loads inherit the criteria of the statement that started them.
    if state.is_column_load or state.is_relationship_load:
        return
    state.statement = state.statement.options(*_criteria_options(acl))


def install_acl_criteria() -> None:
    """Register the listener on all sessions (idempotent)."""
    if not event.contains(Session, "do_orm_execute", _add_acl_criteria):
        event.listen(Session, "do_orm_execute", _add_acl_criteria)
