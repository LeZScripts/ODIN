from datetime import date

from app.agents.common import ask
from app.schemas.models import Plan


def plan(model, query: str) -> Plan:
    if not query.strip():
        raise ValueError("Enter a non-empty request")
    return ask(model, """Plan the fewest necessary tasks (1 to 8).
Use the supplied current_date for relative dates. Do not invent date ranges.
Use research for factual web lookup, analysis for reasoning, comparison or advice,
coding for implementation. Simple requests need one task. Make research tasks
standalone search queries under 400 characters without private data.
List prerequisites first. Use unique integer IDs starting at 1. For depends_on
list the earlier task IDs whose outputs this task needs, otherwise [].
For a researched recommendation with code, research first, then compare the
findings, then code the recommended option. Review and writing happen separately.
Call the Plan tool.""", Plan, request=query, current_date=date.today().isoformat())
