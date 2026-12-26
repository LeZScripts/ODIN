import os
from pathlib import Path

from dotenv import load_dotenv
from langchain_groq import ChatGroq


def get_model():
    load_dotenv(Path(__file__).resolve().parents[1] / ".env")
    key = os.getenv("GROQ_API_KEY", "").strip()
    if not key:
        raise ValueError("Set GROQ_API_KEY in backend/.env")
    return ChatGroq(
        api_key=key,
        model=os.getenv("GROQ_MODEL") or "openai/gpt-oss-120b",
        temperature=0, timeout=45, max_retries=0,
    )
