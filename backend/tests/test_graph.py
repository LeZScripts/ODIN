import unittest
from unittest.mock import Mock

from app.graph.router import route, supervisor
from app.graph.workflow import build_workflow
from app.schemas.models import Plan, Result, Review


class WorkflowTests(unittest.TestCase):
    def test_shared_state_and_fresh_runs(self):
        plan = Plan(tasks=[
            dict(id=9, agent="analysis", task="Compare"),
            dict(id=3, agent="analysis", task="Estimate"),
            dict(id=7, agent="coding", task="Implement", depends_on=[9]),
        ])
        verdict = Review(approved=True, feedback="OK", revise_ids=[])
        report = Mock()

        def worker(model, query, task, deps):
            expected = [f"{query} 9"] if task.id == 7 else []
            self.assertEqual([item.output for item in deps], expected)
            return Result(task=task, output=f"{query} {task.id}")

        graph = build_workflow(
            object(), plan=Mock(return_value=plan),
            workers={"analysis": worker, "coding": worker},
            review=Mock(return_value=verdict), write=Mock(return_value="Done"),
            report=report,
        )
        for query in ("first", "second"):
            report.reset_mock()
            state = graph.invoke({"query": query})
            self.assertEqual(list(state["results"]), [9, 3, 7])
            self.assertEqual(state["review"], verdict)
            self.assertEqual(state["answer"], "Done")
            snapshots = [call.args[0] for call in report.call_args_list]
            self.assertEqual([len(s["results"]) for s in snapshots], [0, 1, 2, 3, 3])
            self.assertNotIn("review", snapshots[0])
            self.assertEqual(snapshots[-1]["review"], verdict)

    def test_supervisor_routes_maximum_plan_and_skips_unused_agent(self):
        agents = ["research", "research", "analysis", "research"] * 2
        plan = Plan(tasks=[
            dict(id=i, agent=agent, task=f"Task {i}", depends_on=[i-1] if i > 1 else [])
            for i, agent in enumerate(agents, 1)
        ])
        report = Mock()
        unused = Mock(side_effect=AssertionError("Unexpected coding task"))

        def worker(model, query, task, deps):
            return Result(task=task, output=task.task)

        graph = build_workflow(
            object(), plan=Mock(return_value=plan),
            workers={"research": worker, "analysis": worker, "coding": unused},
            review=Mock(return_value=Review(approved=True, feedback="OK", revise_ids=[])),
            write=Mock(return_value="Done"), report=report,
        )
        updates = list(graph.stream({"query": "Compare"}, stream_mode="updates"))
        expected = ["planner", "supervisor"]
        for agent in agents:
            expected.extend([agent, "supervisor"])
        self.assertEqual([next(iter(update)) for update in updates],
                         expected + ["reviewer", "writer"])
        self.assertIsNone(updates[-3]["supervisor"]["current_task"])
        self.assertEqual([call.args[1] for call in report.call_args_list],
                         agents + ["review", "writer"])
        unused.assert_not_called()

    def test_supervisor_checks_dependencies_and_skips_completed_tasks(self):
        plan = Plan(tasks=[
            dict(id=8, agent="analysis", task="Check"),
            dict(id=2, agent="coding", task="Build", depends_on=[8]),
            dict(id=5, agent="research", task="Find sources"),
        ])
        # Simulate a blocked task at the front of a partially restored plan.
        first, second, third = plan.tasks
        plan = plan.model_copy(update={"tasks": [second, third, first]})
        results = {}
        state = {"query": "Build", "plan": plan, "results": results}
        for task in (third, first, second):
            decision = supervisor(state)
            self.assertEqual(decision["current_task"], task)
            self.assertEqual(route(decision), task.agent)
            results[task.id] = Result(task=task, output="Done")
        self.assertEqual(route(supervisor(state)), "reviewer")

    def test_eight_tasks_two_full_revision_rounds(self):
        plan = Plan(tasks=[
            dict(id=i, agent="analysis", task=str(i), depends_on=[i-1] if i > 1 else [])
            for i in range(1, 9)
        ])
        calls = []

        def worker(model, query, task, deps, revision=None):
            number = revision["round"] if revision else 0
            calls.append((number, task.id))
            if deps:
                self.assertEqual(deps[0].output, f"{number}/{task.id-1}")
            return Result(task=task, output=f"{number}/{task.id}")

        rejected = Review(approved=False, feedback="Fix first", revise_ids=[1, 1])
        approved = Review(approved=True, feedback="OK", revise_ids=[])
        graph = build_workflow(
            object(), plan=Mock(return_value=plan), workers={"analysis": worker},
            review=Mock(side_effect=[rejected, rejected, approved]),
            write=Mock(return_value="Done"), report=Mock(),
        )
        state = graph.invoke({"query": "Compare"})
        self.assertEqual(calls, [(n, i) for n in range(3) for i in range(1, 9)])
        self.assertEqual(state["review"], approved)
        self.assertEqual(state["answer"], "Done")
