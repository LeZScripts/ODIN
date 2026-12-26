"""Local, single-process ODIN API."""
from contextlib import asynccontextmanager
from functools import partial

import logging

import httpx
from fastapi import BackgroundTasks, FastAPI, HTTPException, Query
from groq import APIConnectionError, APIStatusError
from pydantic import Field

from app.config import get_model
from app.database import History, now
from app.main import run
from app.schemas.models import Schema
from app.agents.writer import draft
from app.agents.common import EmptyResponse
from app.schemas.models import Result, Review


class Request(Schema):
    query: str = Field(min_length=1, max_length=4000)


history = History()


@asynccontextmanager
async def lifespan(app):
    history.start()
    yield
    history.engine.dispose()


app = FastAPI(title="ODIN", lifespan=lifespan)


@app.get("/")
@app.get("/health")
def health():
    history.recent(1, 0)
    return {"service": "ODIN", "status": "ok", "docs": "/docs"}


def saved_draft(row, status=None):
    return draft([Result.model_validate(r) for r in row["results"]],
                 Review.model_validate({k: row["review"][k] for k in Review.model_fields}) if row["review"] else None,
                 row["stage"], status)


def execute(key, query):
    save = partial(history.save, key)
    try:
        answer = run(get_model(), query, progress=save)
    except Exception as exc:
        message = "Agent failed. Check provider settings and structured output."
        row = history.get(key)
        logging.getLogger(__name__).warning("Run %s stopped at %s (%s)",
                                           key, row["stage"], type(exc).__name__)
        answer = None
        if isinstance(exc, EmptyResponse):
            message = "The model returned no text after a retry." if row["stage"] == "writer" else "The model returned no response."
        elif isinstance(exc, APIStatusError):
            message = f"Groq HTTP {exc.status_code}. Check model access and usage limits."

        elif isinstance(exc, APIConnectionError):
            message = "Could not connect to Groq."
        elif isinstance(exc, httpx.HTTPError):
            message = "Search failed. Check your Tavily account and connection."
        elif str(exc) in ("Set GROQ_API_KEY in backend/.env",
                          "Research requires TAVILY_API_KEY in backend/.env",
                          "Tavily returned no usable sources"):
            message = str(exc)
        elif row["stage"] == "writer":
            message = "Could not generate the final response."
        status = exc.status_code if isinstance(exc, APIStatusError) else None
        if row["results"] and (row["stage"] == "writer" or status in (413, 429)):
            answer = saved_draft(row, status)
        save(status="failed", error=message, answer=answer, finished_at=now())
    else:
        save(status="completed", stage="done", answer=answer, finished_at=now())


@app.post("/run", status_code=202)
def submit(body: Request, background: BackgroundTasks):
    row = history.create(body.query)
    background.add_task(execute, row["id"], body.query)
    return row


@app.get("/runs")
def recent(limit: int = Query(30, ge=1, le=100), offset: int = Query(0, ge=0)):
    return [dict(row) for row in history.recent(limit, offset)]


@app.get("/runs/{key}")
def detail(key: int):
    row = history.get(key)
    if row is None:
        raise HTTPException(404, "Run not found")
    data = dict(row)
    # Recover older failed runs without editing history or calling the provider.
    if (data["status"] == "failed" and data["stage"] == "writer"
            and data["results"] and not data["answer"]):
        data["answer"] = saved_draft(data)
        if data["error"] == "Agent failed. Check provider settings and structured output.":
            data["error"] = "Final response unavailable. Recovered saved agent outputs."
    return data
