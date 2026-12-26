import json
import os
import unittest
from unittest.mock import patch

import httpx
from pydantic import ValidationError

from app.config import get_model
from offline_providers import OfflineProviders
from app.main import run
from app.schemas.models import Plan, Review
from app.tools.search import search

TASKS = [
    dict(id=1, agent="research", task="FastAPI and Django", depends_on=[]),
    dict(id=2, agent="analysis", task="Compare", depends_on=[1]),
    dict(id=3, agent="coding", task="Build API", depends_on=[2]),
]


class Schemas(unittest.TestCase):
    def test_invalid_plans(self):
        for tasks in ([], TASKS[::-1], TASKS * 2, [TASKS[1]],
                      [dict(TASKS[0], agent="writer")], [dict(TASKS[0], task=" ")]):
            with self.subTest(tasks=tasks), self.assertRaises(ValidationError):
                Plan(tasks=tasks)

    def test_review_consistency(self):
        for approved, targets in [(True, [1]), (False, [])]:
            with self.assertRaises(ValidationError):
                Review(approved=approved, feedback="Check", revise_ids=targets)

    @patch.dict(os.environ, GROQ_API_KEY="")
    def test_missing_groq(self):
        with self.assertRaisesRegex(ValueError, "GROQ_API_KEY"):
            get_model()


class Agents(OfflineProviders, unittest.TestCase):
    def test_large_run_preserves_every_section_and_code(self):
        analysis = "Comparison\n" * 1040 + "Recommendation: FastAPI"
        code = "print('ok')\n" * 750 + "# end"
        good = dict(approved=True, feedback="OK", finding="FastAPI")
        issue = dict(approved=False, feedback="Missing citation", finding="Check source")
        self.answers = [dict(tasks=TASKS), "Evidence", analysis, code,
                        good, issue, good, good, good,
                        analysis, code, good, good, good, good, good, "Summary"]
        answer = run(get_model(), "Compare and implement")
        checks = self.calls[4:9]
        self.assertEqual("".join(c["output"] for c in checks), "Evidence" + analysis + code)
        self.assertEqual(answer.count(code), 1)
        self.assertIn("Task 2 — Missing citation", self.calls[9]["revision"]["feedback"])
        self.assertEqual(self.calls[10]["dependencies"][0]["output"], analysis)
        self.assertNotIn("Unresolved review findings", answer)
        self.assertIn("summaries", self.calls[-1])
        self.assertNotIn("print('ok')", json.dumps(self.calls[-1]))

    def test_split_after_repeated_413_and_smaller_writer(self):
        good = dict(approved=True, feedback="OK", finding="Finding " * 200)
        self.answers = [dict(tasks=TASKS[:2]), "Research", "Conclusion" * 150,
                        413, 413, good, 413, good, good, 413, "Summary"]
        answer = run(get_model(), "Compare")
        self.assertIn("Summary", answer)
        self.assertLess(len(json.dumps(self.calls[-1])), len(json.dumps(self.calls[-2])))
        self.assertEqual(self.calls[7]["output"] + self.calls[8]["output"], "Conclusion" * 150)

    def test_writer_size_fallback_is_labeled(self):
        self.answers = [dict(tasks=TASKS[:1]), "Research",
                        dict(approved=True, feedback="OK", revise_ids=[]), 413, 413]
        answer = run(get_model(), "Research")
        self.assertIn("writer unavailable", answer)
        self.assertIn("Research", answer)

    @patch("app.agents.common.time.sleep")
    def test_full_review_and_writer_under_limits(self, sleep):
        analysis = "Comparison " * 450 + "Recommendation: FastAPI"
        self.answers = [dict(tasks=TASKS), "Research", analysis, "Code", 413,
                        dict(approved=True, feedback="OK", revise_ids=[]),
                        413, 429, "Complete answer"]
        answer = run(get_model(), "Compare frameworks and implement")
        self.assertIn("Complete answer", answer)
        sleep.assert_called_once_with(4)
        self.assertEqual(self.calls[-1], self.calls[-2])
        for body in self.calls[4:]:
            self.assertEqual(body["results"][1]["output"], analysis)
            self.assertEqual(body["results"][2]["output"], "Code")
        self.assertEqual(len(self.calls), 9)

    @patch("app.agents.common.time.sleep")
    def test_persistent_rate_limit_prints_draft(self, sleep):
        import io
        from groq import APIStatusError
        self.answers = [dict(tasks=TASKS[:1]), "Completed work",
                        dict(approved=False, feedback="Check citations", revise_ids=[1]),
                        429, 429, 429, 429]
        with patch("sys.stdout", new_callable=io.StringIO) as output, self.assertRaises(APIStatusError):
            run(get_model(), "Research")
        self.assertEqual(sleep.call_count, 3)
        for item in ["Partial draft", "research", "Completed work", "Check citations", "https://example.org/docs"]:
            self.assertIn(item, output.getvalue())

    def test_review_too_large_does_not_change_analysis(self):
        import io
        from groq import APIStatusError
        self.answers = [dict(tasks=TASKS[:2]), "Research", "Full conclusion", 413, 413, 413]
        with patch("sys.stdout", new_callable=io.StringIO) as output, self.assertRaises(APIStatusError):
            run(get_model(), "Compare")
        self.assertIn("Review incomplete", output.getvalue())
        self.assertIn("Full conclusion", output.getvalue())

    def test_analysis_recovers_from_413(self):
        from datetime import date
        self.sources *= 4
        self.sources[0]["content"] = "z" * 1500
        self.answers = [dict(tasks=TASKS[:2]), "Findings " * 500, 413, "Comparison",
                        dict(approved=True, feedback="OK", revise_ids=[]), "Final"]
        answer = run(get_model(), "Compare")
        self.assertEqual(self.calls[0]["current_date"], date.today().isoformat())
        before, after = self.calls[2:4]
        self.assertNotIn("zzz", json.dumps(before))
        self.assertLess(len(json.dumps(after)), len(json.dumps(before)))
        self.assertEqual(self.calls[4]["results"][0]["sources"][0]["content"], "z" * 450)
        self.assertIn("https://example.org/docs", answer)

    def test_unrecoverable_413(self):
        import io
        from app.main import main
        self.answers = [413]
        with patch("sys.argv", ["odin", "test"]), patch("sys.stderr", new_callable=io.StringIO) as stderr, self.assertRaises(SystemExit):
            main()
        self.assertIn("Groq HTTP 413", stderr.getvalue())
        self.assertNotIn("sensitive", stderr.getvalue())
        self.assertEqual(len(self.calls), 1)

    def test_all_agents(self):
        self.answers = [dict(tasks=TASKS), "Findings", "Recommendation", "Implementation",
                        dict(approved=False, feedback="Missing tests", revise_ids=[3]),
                        "Implementation with tests", dict(approved=True, feedback="OK", revise_ids=[]),
                        "Draft"]
        answer = run(get_model(), "Compare frameworks and build an API")
        self.assertEqual(len(self.calls), 8)
        self.assertEqual(self.calls[1]["evidence"][0]["content"], "Evidence")
        self.assertEqual(self.calls[2]["dependencies"][0]["output"], "Findings")
        self.assertEqual(self.calls[3]["dependencies"][0]["output"], "Recommendation")
        self.assertEqual(self.calls[5]["revision"]["previous_output"], "Implementation")
        self.assertEqual(self.calls[5]["revision"]["feedback"], "Missing tests")
        self.assertEqual(self.calls[7]["results"][2]["output"], "Implementation with tests")
        self.assertNotIn("Unresolved review findings", answer)
        self.assertIn("https://example.org/docs", answer)

    def test_revision_limit_discloses_latest_issues(self):
        issue = dict(approved=False, feedback="Need tests", revise_ids=[3])
        self.answers = [dict(tasks=[dict(TASKS[2], depends_on=[])]), "First", issue,
                        "Second", issue, "Third", dict(issue, feedback="Missing edge case"), "Draft"]
        answer = run(get_model(), "Build")
        self.assertEqual(self.calls[5]["revision"]["previous_output"], "Second")
        self.assertEqual(self.calls[5]["revision"]["round"], 2)
        self.assertEqual(self.calls[-1]["results"][0]["output"], "Third")
        self.assertIn("Unresolved review findings", answer)
        self.assertIn("Missing edge case", answer)

    def test_coding_only(self):
        os.environ["TAVILY_API_KEY"] = ""
        self.answers = [dict(tasks=[dict(TASKS[2], depends_on=[])]), "Code",
                        dict(approved=True, feedback="OK", revise_ids=[]), "Final"]
        self.assertEqual(run(get_model(), "Write code"), "Final")
        self.assertEqual(len(self.calls), 4)

    def test_plan_only(self):
        self.answers = [dict(tasks=TASKS)]
        self.assertEqual(json.loads(run(get_model(), "Plan", True))["tasks"], TASKS)

    def test_unknown_review_target(self):
        self.answers = [dict(tasks=TASKS[:1]), "Notes",
                        dict(approved=False, feedback="Fix", revise_ids=[9])]
        with self.assertRaisesRegex(ValueError, "unknown tasks"):
            run(get_model(), "Research")

    def test_bad_search_results(self):
        self.sources = [{"url": "ftp://example.org"}]
        with self.assertRaisesRegex(RuntimeError, "no usable"):
            search(TASKS[0]["task"])

    def test_missing_tavily(self):
        os.environ["TAVILY_API_KEY"] = ""
        with self.assertRaisesRegex(ValueError, "TAVILY_API_KEY"):
            search("test")


class ProviderTests(unittest.TestCase):
    @patch.dict(os.environ, GROQ_MODEL="", GROQ_API_KEY="test")
    def test_default_model(self):
        self.assertEqual(get_model().model_name, "openai/gpt-oss-120b")

    def test_model_not_found(self):
        import io
        from groq import NotFoundError
        from app.main import main
        response = httpx.Response(404, request=httpx.Request("POST", "https://api.groq.com"))
        error = NotFoundError("sensitive body", response=response, body=None)
        with patch("sys.argv", ["odin", "test"]), patch("app.main.get_model", side_effect=error), \
                patch("sys.stderr", new_callable=io.StringIO) as stderr, self.assertRaises(SystemExit):
            main()
        self.assertIn("GROQ_MODEL", stderr.getvalue())
        self.assertNotIn("sensitive body", stderr.getvalue())
