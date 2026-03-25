"""Config for airaware_chat. Compatible with Chatbot .env (FOUNDRY_* fallback)."""

import logging
import os
from functools import lru_cache

from dotenv import load_dotenv

_script_dir = __import__("pathlib").Path(__file__).resolve().parent
_root_env = _script_dir.parent.parent / ".env"
if _root_env.exists():
    load_dotenv(_root_env)
else:
    load_dotenv()

AZURE_OPENAI_ENDPOINT = os.getenv("AZURE_OPENAI_ENDPOINT") or os.getenv("FOUNDRY_EMBEDDINGS_ENDPOINT", "")
AZURE_OPENAI_API_KEY = os.getenv("AZURE_OPENAI_API_KEY") or os.getenv("AZURE_OPENAI_KEY") or os.getenv("FOUNDRY_EMBEDDINGS_KEY", "")
AZURE_OPENAI_API_VERSION = os.getenv("AZURE_OPENAI_API_VERSION", "2024-12-01-preview")
DEPLOYMENT = os.getenv("DEPLOY") or os.getenv("AZURE_OPENAI_DEPLOYMENT", "gpt-4o")

API_BASE_URL = os.getenv("API_BASE_URL", "http://localhost:8000")

logging.basicConfig(level=logging.INFO, format="%(name)s | %(message)s")
logging.getLogger("azure").setLevel(logging.WARNING)
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)


@lru_cache(maxsize=1)
def get_openai_client():
    from openai import AzureOpenAI
    if not all([AZURE_OPENAI_ENDPOINT, AZURE_OPENAI_API_KEY]):
        missing = [n for n, v in {"AZURE_OPENAI_ENDPOINT": AZURE_OPENAI_ENDPOINT, "AZURE_OPENAI_API_KEY": AZURE_OPENAI_API_KEY}.items() if not v]
        raise RuntimeError(f"missing azure openai credentials: {', '.join(missing)}")
    return AzureOpenAI(
        azure_endpoint=AZURE_OPENAI_ENDPOINT.rstrip("/"),
        api_key=AZURE_OPENAI_API_KEY,
        api_version=AZURE_OPENAI_API_VERSION,
    )
