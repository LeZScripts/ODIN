import sys

from groq import APIStatusError

from app.agents.common import EmptyResponse, ask
from app.agents.reviewer import SplitReview


def brief(text, limit):
    if len(text) <= limit:
        return text
    return text[:limit // 2] + " … " + text[-limit // 2:]


def synthesize(model, query, results, verdict):
    if not isinstance(verdict, SplitReview):
        return ask(model, "Write a cohesive Markdown answer to the original request. "
                   "Keep relevant code. Cite supporting evidence inline with exact supplied <https://...> URLs. Never invent sources, number citations or add a bibliography. "
                   "Respect the review and make unresolved limitations explicit.",
                   request=query, results=results, review=verdict)

    notes = {r.task.id: " ".join(verdict.findings[r.task.id]) for r in results}
    for budget in (4800, 1800):
        summaries = [dict(id=r.task.id, agent=r.task.agent,
                          finding=brief(notes[r.task.id], budget // len(results)))
                     for r in results]
        try:
            answer = ask(model, "Answer the original request in Markdown using the reviewed "
                         "findings. Preserve recommendations and exact source URLs inline. Never use placeholder numbers or add a bibliography. Never invent "
                         "sources. The complete coding output will be attached automatically "
                         "when present. Do not repeat implementation or setup instructions.",
                         request=query, summaries=summaries, feedback=brief(verdict.feedback, 650))
            break
        except APIStatusError as error:
            if error.status_code != 413 or budget == 1800:
                raise
            print("Retrying writer with shorter summaries.", file=sys.stderr)
    for result in results:
        if result.task.agent == "coding":
            answer += f"\n\n## Implementation (task {result.task.id})\n\n{result.output}"
    return answer


def write(model, query, results, verdict):
    try:
        try:
            answer = synthesize(model, query, results, verdict)
        except EmptyResponse:
            print("Empty writer response. Retrying once.", file=sys.stderr)
            answer = synthesize(model, query, results, verdict)
    except APIStatusError as error:
        if error.status_code != 413:
            raise
        print("Writer exceeded request limit. Returning reviewed sections.", file=sys.stderr)
        answer = "## Task outputs (writer unavailable)\n\n" + "\n\n".join(
            f"### {r.task.id}. {r.task.agent.title()}\n\n{r.output}" for r in results)
    return finish(answer, results, verdict)


def draft(results, verdict, stage, status=None):
    answer = f"## Partial draft — {stage} stopped"
    if status is not None:
        answer += f" (Groq HTTP {status})"
    if verdict is not None and not verdict.approved:
        answer += "\n\n**Review flagged issues. See the findings below before using these outputs.**"
    if verdict is None:
        answer += "\n\nReview incomplete. Check these outputs before using them."
    for result in results:
        answer += f"\n\n### {result.task.id}. {result.task.agent.title()}\n\n{result.output}"
    return finish(answer, results, verdict)


def finish(answer, results, verdict):
    if verdict is not None and not verdict.approved:
        answer += f"\n\n**Unresolved review findings**\n\n{verdict.feedback}"
    urls = dict.fromkeys(str(s.url) for r in results for s in r.sources)
    if urls:
        answer += "\n\n### Search results consulted\n" + "\n".join(f"- <{url}>" for url in urls)
    return answer
