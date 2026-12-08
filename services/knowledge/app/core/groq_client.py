
import os

from pathlib import Path
from dotenv import load_dotenv
from groq import Groq


# -------------------------------------------------
# 1. Locate the Knowledge service directory
# -------------------------------------------------

KNOWLEDGE_DIR = Path(__file__).resolve().parents[2]

ENV_FILE = KNOWLEDGE_DIR / ".env"

load_dotenv(ENV_FILE)


# -------------------------------------------------
# 2. Read configuration
# -------------------------------------------------

GROQ_API_KEY = os.getenv("GROQ_API_KEY")

GROQ_MODEL = os.getenv(
    "GROQ_MODEL",
    "openai/gpt-oss-120b"
)


if not GROQ_API_KEY:
    raise RuntimeError(
        "GROQ_API_KEY is missing. "
        "Configure it in services/knowledge/.env"
    )


# -------------------------------------------------
# 3. Create one reusable client
# -------------------------------------------------

client = Groq(
    api_key=GROQ_API_KEY,
    timeout=90.0,
    max_retries=2
)


def get_groq_client():
    return client
