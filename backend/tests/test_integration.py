"""Exercise HTTP submission, real graph, SQLite and dashboard payloads together."""
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx

from app import api
from app.database import History
from offline_providers import OfflineProviders

PLAN = {"tasks": [
    {"id": 7, "agent": "research", "task": "FastAPI and Django"},
    {"id": 2, "agent": "analysis", "task": "Compare", "depends_on": [7]},
    {"id": 5, "agent": "coding", "task": "Build", "depends_on": [2]},
]}
REJECT = dict(approved=False, feedback="Explain the choice", revise_ids=[2])
APPROVE = dict(approved=True, feedback="OK", revise_ids=[])


class IntegrationTests(OfflineProviders, unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.db = History(Path(folder) / "history.db")
        self.enterContext(patch.object(api, "history", self.db))
        await self.enterAsyncContext(api.lifespan(api.app))
        self.client = await self.enterAsyncContext(httpx.AsyncClient(
            transport=httpx.ASGITransport(app=api.app), base_url="http://test"))

    async def submit(self, query):
        response = await self.client.post("/run", json={"query": query})
        self.assertEqual(response.status_code, 202)
        self.assertEqual(response.json()["status"], "running")
        self.assertEqual(self.answers, [])
        return response.json()["id"]

    async def test_review_history_and_recovery(self):
        self.answers = [PLAN, "Source notes", "Original choice", "Old code", REJECT,
                        "Revised choice", "Updated code", APPROVE,
                        "## Recommendation\nUse FastAPI <https://example.org/docs>"]
        first = await self.submit("Compare frameworks and build an API")
        self.assertEqual(self.calls[5]["revision"]["feedback"], REJECT["feedback"])
        self.assertEqual(self.calls[6]["dependencies"][0]["output"], "Revised choice")
        self.assertEqual(self.calls[8]["results"][2]["output"], "Updated code")

        self.answers = [PLAN, "Earlier evidence", "Initial comparison", "Example", REJECT, 413, 413]
        second = await self.submit("Check the comparison")
        self.db.engine.dispose()
        self.db.start()
        rows = (await self.client.get("/runs?limit=2")).json()
        self.assertEqual([r["id"] for r in rows], [second, first])
        done = (await self.client.get(f"/runs/{first}")).json()
        self.assertEqual(done["status"], "completed")
        self.assertEqual(done["review"], dict(APPROVE, revision_count=1))
        self.assertEqual([r["output"] for r in done["results"]],
                         ["Source notes", "Revised choice", "Updated code"])
        self.assertIn("https://example.org/docs", done["answer"])
        failed = (await self.client.get(f"/runs/{second}")).json()
        self.assertEqual(failed["status"], "failed")
        self.assertIn("Earlier evidence", failed["answer"])
        self.assertIn(REJECT["feedback"], failed["answer"])
        self.assertNotIn("sensitive", json.dumps(failed))
        if directory := os.getenv("ODIN_TEST_OUTPUT"):
            (Path(directory) / "runs.json").write_text(json.dumps([done, failed]))
