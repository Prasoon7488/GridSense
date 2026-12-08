"""Mint a short-lived local demo credential from the server terminal."""
import argparse
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

import jwt
from dotenv import load_dotenv

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operator")
    name = parser.parse_args().operator.strip()
    load_dotenv(Path(__file__).resolve().parents[2] / ".env")
    secret = os.getenv("JWT_SECRET")
    if not secret or not name:
        parser.error("Set JWT_SECRET and supply a nonempty operator name.")
    print(jwt.encode({"sub":name,"role":"operator","aud":"gridsense-agent",
                      "exp":datetime.now(timezone.utc)+timedelta(hours=1)},secret,algorithm="HS256"))
