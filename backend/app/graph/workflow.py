"""Route ready tasks to dedicated specialist nodes, then review and write."""
import sys

from langgraph.graph import END, START, StateGraph

from app.graph.router import after_review, revise, route, supervisor
from app.graph.state import OdinState


def build_workflow(model, *, plan, workers, review, write, report):
    def planner(state: OdinState):
        return {"plan": plan(model, state["query"]), "results": {},
                "retry_count": 0, "pending_revisions": set()}

    def specialist_node(agent):
        def execute(state: OdinState):
            task = state["current_task"]
            results = state["results"]
            print(f"[{task.id}] {agent} — {task.task}", file=sys.stderr)
            report(state, agent, task.id)
            deps = [results[key] for key in task.depends_on]
            pending = state["pending_revisions"]
            args = (model, state["query"], task, deps)
            if task.id in pending:
                verdict = state["review"]
                revision = {
                    "round": state["retry_count"],
                    "feedback": verdict.feedback,
                    "flagged_tasks": verdict.revise_ids,
                    "previous_output": results[task.id].output,
                }
                result = workers[agent](*args, revision)
            else:
                result = workers[agent](*args)
            return {"results": {**results, task.id: result},
                    "pending_revisions": pending - {task.id}}

        return execute

    def reviewer(state: OdinState):
        report(state, "review")
        print("Reviewing completed tasks…", file=sys.stderr)
        verdict = review(model, state["query"], state["plan"], list(state["results"].values()))
        print("Review:", verdict.model_dump_json(), file=sys.stderr)
        return {"review": verdict}

    def writer(state: OdinState):
        report(state, "writer")
        print("Writing final answer…", file=sys.stderr)
        answer = write(model, state["query"], list(state["results"].values()), state["review"])
        return {"answer": answer}

    graph = StateGraph(OdinState)
    graph.add_node("planner", planner)
    graph.add_node("supervisor", supervisor)
    for agent in workers:
        graph.add_node(agent, specialist_node(agent))
        graph.add_edge(agent, "supervisor")
    graph.add_node("reviewer", reviewer)
    graph.add_node("writer", writer)
    graph.add_edge(START, "planner")
    graph.add_edge("planner", "supervisor")
    graph.add_conditional_edges("supervisor", route, [*workers, "reviewer"])
    graph.add_node("revise", revise)
    graph.add_conditional_edges("reviewer", after_review, ["revise", "writer"])
    graph.add_edge("revise", "supervisor")
    graph.add_edge("writer", END)
    # Three passes of up to eight supervisor/worker pairs plus review nodes.
    return graph.compile().with_config(recursion_limit=64)
