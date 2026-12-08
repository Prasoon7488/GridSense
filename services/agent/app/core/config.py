
import os
from pathlib import Path
from dotenv import load_dotenv


import os

from dotenv import load_dotenv

load_dotenv()


FORECAST_SERVICE_URL = os.getenv(
    "FORECAST_SERVICE_URL",
    "http://localhost:8001"
).rstrip("/")

ANOMALY_SERVICE_URL = os.getenv(
    "ANOMALY_SERVICE_URL",
    "http://localhost:8002"
).rstrip("/")

KNOWLEDGE_SERVICE_URL = os.getenv(
    "KNOWLEDGE_SERVICE_URL",
    "http://localhost:8003"
).rstrip("/")

GRID_SENSE_SERVICE_TOKEN = os.getenv(
    "GRID_SENSE_SERVICE_TOKEN",
    ""
)

SERVICE_TIMEOUT_SECONDS = float(
    os.getenv("SERVICE_TIMEOUT_SECONDS", "10")
)


AGENT_ROOT = Path(__file__).resolve().parents[2]

load_dotenv(AGENT_ROOT / ".env")

GROQ_API_KEY = os.getenv("GROQ_API_KEY")

GROQ_MODEL = os.getenv(
    "GROQ_MODEL",
    "openai/gpt-oss-120b"
)

if not GROQ_API_KEY:
    raise RuntimeError("GROQ_API_KEY is missing")
