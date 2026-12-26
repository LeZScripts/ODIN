from app.agents.common import solve


def analyze(model, query, task, dependencies, revision=None):
    return solve(model, "Analyze the requirements and available findings. Explain tradeoffs, "
                       "state assumptions and give a justified conclusion. Preserve exact source URLs inline with claims. Never use placeholder numbers. "
                       "Keep comparisons within 350 words unless asked for more. Leave implementation, "
                       "setup files and code examples to the coding agent.",
                       query, task, dependencies, revision=revision)
