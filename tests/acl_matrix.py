"""ACL non-regression matrix, run against a live server (docs/acl-design.md, section 7).

The server must run with RBAC_ENABLED=true and RBAC_ADMIN_AUTH_STRING set:

    python tests/acl_matrix.py --url http://127.0.0.1:4200/api --admin admin:password

It creates its own roles, accounts, flows, deployments and runs (names prefixed with a
random run id), checks what each user sees, then deletes what it created. Exit code 0
when every check passes. Uses only httpx (shipped with Prefect).
"""
from __future__ import annotations

import base64
import sys
import uuid
from datetime import datetime, timezone

import cyclopts
import httpx

RUN = uuid.uuid4().hex[:8]
TAG_A, TAG_B = f"ACL:T{RUN}A", f"ACL:T{RUN}B"
PASSWORD = f"pw-{uuid.uuid4().hex}"
NON_ADMIN_SCOPES = None  # filled from the server's scope list

results: list[tuple[bool, str]] = []


def check(ok: bool, label: str) -> None:
    results.append((bool(ok), label))
    print(("PASS " if ok else "FAIL ") + label)


def basic(user: str, password: str) -> dict:
    return {"Authorization": "Basic " + base64.b64encode(f"{user}:{password}".encode()).decode()}


def ids(response: httpx.Response) -> set[str]:
    body = response.json()
    items = body["results"] if isinstance(body, dict) and "results" in body else body
    return {item["id"] for item in items}


app = cyclopts.App(help="ACL non-regression matrix against a live server.")


@app.default
def main(*, admin: str, url: str = "http://127.0.0.1:4200/api") -> int:
    """
    Parameters
    ----------
    admin
        RBAC_ADMIN_AUTH_STRING of the server (user:password).
    url
        API base URL.
    """
    admin_user, _, admin_password = admin.partition(":")
    admin = httpx.Client(base_url=url, headers=basic(admin_user, admin_password), timeout=30)
    created: dict[str, list[str]] = {"roles": [], "accounts": [], "flows": [], "artifacts": []}

    def make_user(key: str, **role_fields) -> httpx.Client:
        from wf_prefect.rbac.scopes import Scope  # noqa: PLC0415 (installed package)

        scopes = [s.value for s in Scope if s.value not in ("manage_accounts", "manage_roles", "manage_acl_tags")]
        role = admin.post("/roles/", json={"name": f"acl-{RUN}-{key}", "scopes": scopes, **role_fields})
        role.raise_for_status()
        created["roles"].append(role.json()["id"])
        account = admin.post(
            "/accounts/", json={"name": f"acl-{RUN}-{key}", "username": f"acl-{RUN}-{key}", "password": PASSWORD}
        )
        account.raise_for_status()
        created["accounts"].append(account.json()["id"])
        admin.post(f"/accounts/{account.json()['id']}/roles/{role.json()['id']}").raise_for_status()
        return httpx.Client(base_url=url, headers=basic(f"acl-{RUN}-{key}", PASSWORD), timeout=30)

    try:
        user_a = make_user("a", acl_tags=[TAG_A])
        user_b = make_user("b", acl_tags=[TAG_B])
        user_all = make_user("all", acl_unrestricted=True)
        user_none = make_user("none")

        # ---------------------------------------------------------------- data --
        def flow(name: str) -> str:
            r = admin.post("/flows/", json={"name": f"acl-{RUN}-{name}"})
            r.raise_for_status()
            created["flows"].append(r.json()["id"])
            return r.json()["id"]

        def deployment(flow_id: str, tags: list[str]) -> str:
            r = admin.post("/deployments/", json={"name": "dep", "flow_id": flow_id, "tags": tags})
            r.raise_for_status()
            return r.json()["id"]

        flow_a, flow_b, flow_untagged = flow("a"), flow("b"), flow("untagged")
        dep_a, dep_b = deployment(flow_a, [TAG_A, "team"]), deployment(flow_b, [TAG_B])
        dep_untagged = deployment(flow_untagged, [])
        run_a = admin.post(f"/deployments/{dep_a}/create_flow_run", json={}).json()["id"]
        run_b = admin.post(f"/deployments/{dep_b}/create_flow_run", json={}).json()["id"]
        now = datetime.now(timezone.utc).isoformat()
        admin.post(
            "/logs/",
            json=[
                {"name": "t", "level": 20, "message": "a", "timestamp": now, "flow_run_id": run_a},
                {"name": "t", "level": 20, "message": "b", "timestamp": now, "flow_run_id": run_b},
            ],
        ).raise_for_status()
        mine = {"deployments": {"id": {"any_": [dep_a, dep_b, dep_untagged]}}}
        runs = {"flow_runs": {"id": {"any_": [run_a, run_b]}}}

        # --------------------------------------------------------------- reads --
        check(user_a.get("/me").json()["acl"] == {"unrestricted": False, "tags": [TAG_A]}, "/me returns the ACL")
        check(ids(user_a.post("/deployments/filter", json=mine)) == {dep_a}, "A lists only its deployment")
        check(ids(user_b.post("/deployments/filter", json=mine)) == {dep_b}, "B lists only its deployment")
        check(
            ids(user_all.post("/deployments/filter", json=mine)) == {dep_a, dep_b, dep_untagged},
            "unrestricted lists every deployment, untagged included",
        )
        check(ids(user_none.post("/deployments/filter", json=mine)) == set(), "role without ACL sees nothing")
        bypass = {"deployments": {"operator": "or_", "id": {"any_": [dep_a, dep_b, dep_untagged]}, "tags": {"any_": ["team"]}}}
        check(ids(user_a.post("/deployments/filter", json=bypass)) == {dep_a}, "operator or_ cannot bypass the ACL")
        check(user_a.post("/deployments/count", json=mine).json() == 1, "deployment count is filtered")
        check(user_a.get(f"/deployments/{dep_b}").status_code == 404, "A reads B's deployment by id -> 404")
        check(user_a.get(f"/deployments/{dep_a}").status_code == 200, "A reads its deployment by id")
        check(ids(user_a.post("/flow_runs/filter", json=runs)) == {run_a}, "A lists only its flow runs")
        check(user_a.post("/flow_runs/count", json=runs).json() == 1, "flow run count is filtered")
        page = user_a.post("/flow_runs/paginate", json={**runs, "limit": 10, "page": 1}).json()
        check(page["count"] == 1 and {r["id"] for r in page["results"]} == {run_a}, "flow run pagination is filtered")
        check(user_a.get(f"/flow_runs/{run_b}").status_code == 404, "A reads B's flow run by id -> 404")
        flows_filter = {"flows": {"id": {"any_": [flow_a, flow_b, flow_untagged]}}}
        check(ids(user_a.post("/flows/filter", json=flows_filter)) == {flow_a}, "A lists only flows of its deployments")
        check(user_a.get(f"/flows/{flow_untagged}").status_code == 404, "orphan/untagged flow hidden from A")
        logs = user_a.post("/logs/filter", json={"logs": {"flow_run_id": {"any_": [run_a, run_b]}}}).json()
        check({log["flow_run_id"] for log in logs} == {run_a}, "A reads only the logs of its runs")

        def task_run(flow_run_id: str) -> str:
            r = admin.post(
                "/task_runs/", json={"flow_run_id": flow_run_id, "task_key": "k", "dynamic_key": RUN, "name": "t"}
            )
            r.raise_for_status()
            return r.json()["id"]

        def artifact(flow_run_id: str, key: str) -> str:
            r = admin.post(
                "/artifacts/", json={"key": key, "type": "markdown", "data": "x", "flow_run_id": flow_run_id}
            )
            r.raise_for_status()
            created["artifacts"].append(r.json()["id"])
            return r.json()["id"]

        task_a, task_b = task_run(run_a), task_run(run_b)
        art_a, art_b = artifact(run_a, f"acl-{RUN}-a"), artifact(run_b, f"acl-{RUN}-b")
        tasks = {"task_runs": {"id": {"any_": [task_a, task_b]}}}
        check(ids(user_a.post("/task_runs/filter", json=tasks)) == {task_a}, "A lists only task runs of its runs")
        check(sum(user_a.post("/ui/task_runs/count", json=tasks).json().values()) == 1, "UI task run count is filtered")
        check(user_a.get(f"/task_runs/{task_b}").status_code == 404, "A reads B's task run by id -> 404")
        arts = {"artifacts": {"id": {"any_": [art_a, art_b]}}}
        check(ids(user_a.post("/artifacts/filter", json=arts)) == {art_a}, "A lists only artifacts of its runs")
        latest = {"artifacts": {"key": {"any_": [f"acl-{RUN}-a", f"acl-{RUN}-b"]}}}
        keys = {a["key"] for a in user_a.post("/artifacts/latest/filter", json=latest).json()}
        check(keys == {f"acl-{RUN}-a"}, "A lists only latest artifacts of its runs")
        check(user_a.get(f"/artifacts/{art_b}").status_code == 404, "A reads B's artifact by id -> 404")
        check(user_a.get("/flow_run_states/", params={"flow_run_id": run_b}).json() == [], "A reads no state of B's run")
        check(user_a.get(f"/flow_runs/{run_b}/graph-v2").status_code == 404, "A reads B's run graph -> 404")

        # -------------------------------------------------------------- writes --
        check(user_a.patch(f"/deployments/{dep_b}", json={"description": "x"}).status_code == 404, "A updates B's deployment -> 404")
        check(
            user_a.patch(f"/deployments/{dep_a}", json={"tags": ["team"]}).status_code == 403,
            "A removes the ACL tag of its deployment -> 403",
        )
        check(
            user_a.post("/deployments/", json={"name": "dep", "flow_id": flow_b, "tags": [TAG_A]}).status_code == 404,
            "A upserts over B's deployment -> 404",
        )
        new_flow = user_a.post("/flows/", json={"name": f"acl-{RUN}-new"})
        check(new_flow.status_code in (200, 201), "A creates a new flow (POST /flows/ exception)")
        if new_flow.status_code in (200, 201):
            created["flows"].append(new_flow.json()["id"])
            r = user_a.post("/deployments/", json={"name": "dep", "flow_id": new_flow.json()["id"], "tags": [TAG_B]})
            check(r.status_code == 403, "A creates a deployment with B's tag -> 403")
            r = user_a.post("/deployments/", json={"name": "dep", "flow_id": new_flow.json()["id"], "tags": []})
            check(r.status_code == 403, "A creates a deployment without ACL tag -> 403")
            r = user_a.post("/deployments/", json={"name": "dep", "flow_id": new_flow.json()["id"], "tags": [TAG_A]})
            check(r.status_code in (200, 201), "A creates a deployment with its own tag")
            adhoc = user_a.post("/flow_runs/", json={"flow_id": new_flow.json()["id"], "name": f"acl-{RUN}-adhoc"})
            check(adhoc.status_code in (200, 201) and TAG_A in adhoc.json()["tags"], "ad-hoc run of A gets its tag")
        check(
            user_a.post(f"/deployments/{dep_a}/create_flow_run", json={"tags": [TAG_B]}).status_code == 403,
            "A runs its deployment adding B's tag -> 403",
        )
        check(user_a.post(f"/deployments/{dep_a}/create_flow_run", json={}).status_code in (200, 201), "A runs its deployment")
        check(user_a.post(f"/deployments/{dep_b}/create_flow_run", json={}).status_code == 404, "A runs B's deployment -> 404")
        check(user_a.post("/events/filter", json={}).status_code == 403, "events reserved to unrestricted roles")
        check(user_all.post("/events/filter", json={}).status_code == 200, "unrestricted reads events")
    finally:
        for artifact_id in created["artifacts"]:
            admin.delete(f"/artifacts/{artifact_id}")
        for flow_id in created["flows"]:  # deleting a flow deletes its deployments and runs
            admin.delete(f"/flows/{flow_id}")
        for account_id in created["accounts"]:
            admin.delete(f"/accounts/{account_id}")
        for role_id in created["roles"]:
            admin.delete(f"/roles/{role_id}")

    failed = [label for ok, label in results if not ok]
    print(f"\n{len(results) - len(failed)}/{len(results)} checks passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(app())
