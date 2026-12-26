from app.agents.common import solve
from app.tools.search import search


def research(model, query, task, dependencies, revision=None):
    sources = search(task.task)
    return solve(model, "In at most 200 words, summarize only evidence from search results. Cite each factual "
                       "claim with its exact source URL. Flag insufficient or conflicting evidence.",
                       query, task, dependencies, sources, revision=revision)
