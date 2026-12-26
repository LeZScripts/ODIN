from app.agents.common import solve


def code(model, query, task, dependencies, revision=None):
    return solve(model, "Implement the requested functionality using relevant prior decisions. "
                       "Include complete code in fenced blocks, setup and a minimal test. "
                       "Never claim code was executed.", query, task, dependencies, revision=revision)
