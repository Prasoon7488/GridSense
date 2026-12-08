import os
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv
from groq import Groq

ENV_FILE = Path(__file__).resolve().parents[2] / ".env"
load_dotenv(ENV_FILE)
GROQ_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")


class MissingGroqKey(RuntimeError):
    pass


@lru_cache(maxsize=1)
def get_groq_client():
    load_dotenv(ENV_FILE)
    key = os.getenv("GROQ_API_KEY", "").strip()
    if not key:
        raise MissingGroqKey("Set GROQ_API_KEY in services/knowledge/.env on the server.")
    return Groq(api_key=key, timeout=90.0, max_retries=2)
