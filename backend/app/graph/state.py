"""Per-run data shared by ODIN's LangGraph nodes."""
from typing import NotRequired, TypedDict

from app.schemas.models import Plan, Result, Review, Task


class OdinState(TypedDict):
    query: str
    plan: NotRequired[Plan]
    current_task: NotRequired[Task | None]
    results: NotRequired[dict[int, Result]]
    review: NotRequired[Review]
    retry_count: NotRequired[int]
    pending_revisions: NotRequired[set[int]]
    answer: NotRequired[str]
