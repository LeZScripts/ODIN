import sys

from groq import APIStatusError
from pydantic import Field

from app.agents.common import ask, payload
from app.schemas.models import Review, Schema


class PartCheck(Schema):
    approved: bool
    feedback: str = Field(min_length=1, description="Brief concrete issues or OK")
    finding: str = Field(min_length=1, description="Key findings, decision and citations in 80 words or less")


class SplitReview(Review):
    findings: dict[int, list[str]] = Field(exclude=True)


def sections(text, limit):
    """Prefer line boundaries and keep every character, even on long lines."""
    while len(text) > limit:
        cut = text.rfind("\n", limit // 2, limit) + 1 or limit
        yield text[:cut]
        text = text[cut:]
    if text:
        yield text


def check_section(model, context, text, label):
    try:
        yield ask(model, """Assess this part of the assigned task against the original request,
its dependencies and the plan. Check facts, sources and code. For a multi-part
task evaluate only what is visible here. Do not reject missing surrounding text,
open code fences or partial lines at a section boundary. For a complete task
check completeness too. Summarize useful findings for the writer including
recommendations and exact supporting URLs. Call PartCheck.""",
                  PartCheck, **context, section=label, output=text)
    except APIStatusError as error:
        if error.status_code != 413 or len(text) <= 800:
            raise
        midpoint = len(text) // 2
        for suffix, piece in (("a", text[:midpoint]), ("b", text[midpoint:])):
            yield from check_section(model, context, piece, f"subsection {label}-{suffix}")


def split_review(model, query, plan, results):
    findings = {}
    issues = {}
    outline = [(t.id, t.agent, t.task[:180]) for t in plan.tasks]
    for result in results:
        task = result.task
        parts = list(sections(result.output, 7000))
        print(f"Reviewing task {task.id} ({len(parts)} section(s))", file=sys.stderr)
        context = dict(request=query, outline=outline, assignment=task,
                       dependencies_summary={i: " ".join(findings[i])[-600:] for i in task.depends_on},
                       evidence=[dict(url=str(s.url), content=s.content[:300]) for s in result.sources])
        findings[task.id] = []
        for index, piece in enumerate(parts, 1):
            label = "complete" if len(parts) == 1 else f"{index} of {len(parts)}"
            for check in check_section(model, context, piece, label):
                findings[task.id].append(check.finding)
                if not check.approved:
                    issues.setdefault(task.id, []).append(check.feedback)
    feedback = "\n".join(f"Task {i} — {' '.join(notes)}" for i, notes in issues.items())
    return SplitReview(approved=not issues, feedback=feedback or "All reviewed sections passed.",
                       revise_ids=list(issues), findings=findings)


def review(model, query, plan, results) -> Review:
    ids = {task.id for task in plan.tasks}
    if [r.task for r in results] != plan.tasks:
        raise ValueError("Results must cover the plan in order")
    data = dict(request=query, plan=plan, results=results)
    if len(payload(data).encode()) > 9500:
        return split_review(model, query, plan, results)
    try:
        verdict = ask(model, """Audit coverage of the original request, correctness,
source support for research claims, missing information and obvious code errors.
Reject material gaps. Provide concrete feedback per affected task ID.
If the plan missed work, assign it to the nearest existing task.
Call the Review tool. For approval set revise_ids to [].""", Review, **data)
    except APIStatusError as error:
        if error.status_code != 413:
            raise
        return split_review(model, query, plan, results)
    if not set(verdict.revise_ids) <= ids:
        raise ValueError("Review refers to unknown tasks")
    return verdict
