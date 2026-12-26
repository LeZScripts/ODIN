"""Deterministic scheduling for the planner's validated task list."""
from app.graph.state import OdinState


def supervisor(state: OdinState):
    completed = state["results"].keys() - state.get("pending_revisions", set())
    pending = [task for task in state["plan"].tasks if task.id not in completed]
    for task in pending:
        if all(dep in completed for dep in task.depends_on):
            return {"current_task": task}
    if pending:
        raise RuntimeError("No remaining task has all its dependencies completed.")
    return {"current_task": None}


def route(state: OdinState) -> str:
    task = state["current_task"]
    return task.agent if task is not None else "reviewer"


MAX_REVISIONS = 2


def after_review(state: OdinState) -> str:
    if state["review"].approved or state["retry_count"] >= MAX_REVISIONS:
        return "writer"
    return "revise"


def revise(state: OdinState):
    # Refresh downstream outputs too, since they used the rejected work.
    pending = set(state["review"].revise_ids)
    if not pending <= state["results"].keys():
        raise ValueError("Review refers to unknown tasks")
    for task in state["plan"].tasks:
        if pending.intersection(task.depends_on):
            pending.add(task.id)
    return {"pending_revisions": pending, "retry_count": state["retry_count"] + 1}
