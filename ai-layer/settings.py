"""Shared by standalone scripts and FastAPI. Real environment has priority."""

import os
from pathlib import Path
from dotenv import dotenv_values

root = Path(__file__).resolve().parents[1]
for file in (root / "backend" / ".env", root / "ai-layer" / ".env"):
    for key, value in dotenv_values(file).items():
        if value and not os.getenv(key):
            os.environ[key] = value


def required(name):
    value = os.getenv(name, "").strip()
    if not value:
        raise ValueError(f"Missing {name}. Check backend/.env or ai-layer/.env")
    return value


def gemini():
    from google import genai
    from google.genai import types

    retry_options = types.HttpRetryOptions(
        attempts=1,
        initial_delay=0.0,
        max_delay=0.0,
        exp_base=1,
    )
    return genai.Client(
        api_key=required("GEMINI_API_KEY"),
        http_options=types.HttpOptions(
            api_version=os.getenv("GOOGLE_GENAI_API_VERSION") or "v1beta",
            timeout=30000,
            retry_options=retry_options,
        ),
    )
