import tempfile
import unittest
from unittest.mock import patch

import httpx

from app import api
from app.database import History
from app.schemas.models import Plan, Review, Result


class ApiTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db = History(folder.name + "/test.db")
        self.enterContext(patch.object(api, "history", self.db))
        self.enterContext(patch.object(api, "get_model", return_value=object()))
        await self.enterAsyncContext(api.lifespan(api.app))
        self.client = await self.enterAsyncContext(httpx.AsyncClient(
            transport=httpx.ASGITransport(app=api.app), base_url="http://test"))

    async def test_health(self):
        for path in ("/", "/health"):
            response = await self.client.get(path)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()["status"], "ok")
        self.assertEqual((await self.client.get("/runs")).json(), [])

    async def test_history(self):
        plan = Plan(tasks=[dict(id=1, agent="analysis", task="Compare")])
        result = Result(task=plan.tasks[0], output="Notes")
        review = Review(approved=False, feedback="Missing data", revise_ids=[1])
        def analyze(*args):
            self.assertEqual(self.db.get(1)["current"], 1)
            return result
        with patch("app.main.plan", return_value=plan), \
                patch.dict("app.main.WORKERS", analysis=analyze), \
                patch("app.main.review", return_value=review), \
                patch("app.main.write", return_value="Final"):
            response = (await self.client.post("/run", json={"query": " Compare "}))
        self.assertEqual(response.status_code, 202)
        self.db.engine.dispose()
        self.db.start()
        row = (await self.client.get("/runs/1")).json()
        self.assertEqual(row["answer"], "Final")
        self.assertEqual(row["results"][0]["output"], "Notes")
        self.assertEqual(row["review"]["revise_ids"], [1])
        self.assertEqual(row["review"]["revision_count"], 2)
        self.assertTrue(row["finished_at"])
        self.assertEqual((await self.client.get("/runs")).json()[0]["status"], "completed")

    async def test_failure(self):
        with patch.object(api, "run", side_effect=RuntimeError("secret")):
            (await self.client.post("/run", json={"query": "Test"}))
        row = (await self.client.get("/runs/1")).json()
        self.assertEqual(row["status"], "failed")
        self.assertNotIn("secret", row["error"])
        self.assertEqual((await self.client.post("/run", json={"query":" "})).status_code, 422)
        self.assertEqual((await self.client.get("/runs/99")).status_code, 404)

    async def test_restart(self):
        key = self.db.create("Stopped")["id"]
        self.db.start()
        self.assertEqual(self.db.get(key)["status"], "failed")

    async def test_writer_recovery(self):
        api.get_model.return_value = lambda prompt: ""
        plan = Plan(tasks=[dict(id=1, agent="analysis", task="Compare")])
        result = Result(task=plan.tasks[0], output="Saved analysis")
        review = Review(approved=False, feedback="Check citations", revise_ids=[1])
        with patch("app.main.plan", return_value=plan), \
                patch.dict("app.main.WORKERS", analysis=lambda *args: result), \
                patch("app.main.review", return_value=review), \
                patch("app.agents.common.invoke", side_effect=[" ", ""]) as invoke:
            await self.client.post("/run", json={"query": "Compare"})
        self.assertEqual(invoke.call_count, 2)
        row = self.db.get(1)
        self.assertEqual(row["status"], "failed")
        self.assertIn("after a retry", row["error"])
        self.assertIn("Saved analysis", row["answer"])
        self.db.save(1, answer=None)
        recovered = (await self.client.get("/runs/1")).json()
        self.assertIn("Check citations", recovered["answer"])
        self.assertIsNone(self.db.get(1)["answer"])
