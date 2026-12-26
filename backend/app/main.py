"""Run ODIN's LangGraph workflow."""
import argparse
import sys

from groq import APIConnectionError, APIStatusError, NotFoundError

from app.agents.analyst import analyze
from app.agents.coder import code
from app.agents.planner import plan
from app.agents.researcher import research
from app.agents.reviewer import review
from app.agents.writer import draft, write
from app.config import get_model
from app.graph.workflow import build_workflow

WORKERS = {"research": research, "analysis": analyze, "coding": code}


def run(model, query, plan_only=False, *, progress=None):
    if plan_only:
        return plan(model, query).model_dump_json(indent=2)

    snapshot = None

    def report(state, stage, current=None):
        nonlocal snapshot
        snapshot = (state, stage)
        if progress:
            verdict = state.get("review")
            progress(stage=stage, current=current, tasks=state["plan"].model_dump()["tasks"],
                     results=[r.model_dump(mode="json") for r in state["results"].values()],
                     review=dict(verdict.model_dump(), revision_count=state["retry_count"])
                     if verdict else None)

    workflow = build_workflow(model, plan=plan, workers=WORKERS, review=review,
                              write=write, report=report)
    try:
        return workflow.invoke({"query": query})["answer"]
    except APIStatusError as error:
        if progress is None and snapshot and error.status_code in (413, 429):
            state, stage = snapshot
            if state["results"]:
                print(draft(list(state["results"].values()), state.get("review"),
                            stage, error.status_code), flush=True)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("query")
    parser.add_argument("--plan-only", action="store_true")
    args = parser.parse_args()
    try:
        print(run(get_model(), args.query, args.plan_only))
    except NotFoundError:
        parser.exit(1, "ODIN: Groq returned 404. Check GROQ_MODEL in backend/.env and any shell override. Choose a model available to your Groq account.\n")
    except APIStatusError as error:
        status = error.status_code
        hint = {
            400: "Check model settings and tool-call format.",
            401: "Check GROQ_API_KEY in backend/.env.",
            403: "Check model permissions for this Groq project.",
            413: "Request too large. Ask for a shorter comparison or split code generation into a separate request.",
            422: "Groq could not process this request. Check the tool schema.",
            429: "Rate limit reached. Check your Groq project limits before retrying.",
        }.get(status, "Retry later." if status >= 500 else "Check the Groq endpoint and model.")
        wait = error.response.headers.get("retry-after", "")
        if status == 429 and wait.isdecimal():
            hint += f" Retry after {wait} seconds."
        parser.exit(1, f"ODIN: Groq HTTP {status}. {hint}\n")
    except APIConnectionError:
        parser.exit(1, "ODIN: Could not connect to Groq. Check network connectivity and GROQ_BASE_URL.\n")
    except Exception as error:
        # Avoid exposing provider response bodies, credentials or model inputs.
        if type(error) in (ValueError, RuntimeError):
            message = str(error)
        else:
            message = f"{type(error).__name__}. Check provider settings, connectivity or structured output."
        parser.exit(1, f"ODIN: {message}\n")


if __name__ == "__main__":
    main()
