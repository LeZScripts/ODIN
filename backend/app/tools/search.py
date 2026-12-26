import os

import httpx
from pydantic import ValidationError

from app.schemas.models import Source


def search(query: str) -> list[Source]:
    key = os.getenv("TAVILY_API_KEY", "").strip()
    if not key:
        raise ValueError("Research requires TAVILY_API_KEY in backend/.env")
    with httpx.Client(timeout=20) as client:
        response = client.post(
            "https://api.tavily.com/search",
            headers={"Authorization": f"Bearer {key}"},
            json={"query": query[:400], "max_results": 4, "search_depth": "basic"},
        )
        response.raise_for_status()
    sources = []
    for item in response.json().get("results", [])[:4]:
        try:
            source = Source.model_validate(item)
        except ValidationError:
            continue
        source.content = source.content[:1500]
        sources.append(source)
    if not sources:
        raise RuntimeError("Tavily returned no usable sources")
    return sources
