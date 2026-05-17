"""Application configuration.

Values are read from, in order of precedence:
1. Environment variables (populated via a local ``.env`` if present).
2. ``smartstudy/function/.env.yaml`` (same file used by the Cloud Function,
   so the chat server and the ingestion pipeline always point at the same
   MongoDB database/collection/vector index).
"""

from __future__ import annotations

import os
from pathlib import Path

import yaml
from dotenv import load_dotenv

load_dotenv()

_BASE_DIR = Path(__file__).resolve().parent.parent
_FUNCTION_ENV = _BASE_DIR / "function" / ".env.yaml"

_yaml_cfg: dict[str, str] = {}
if _FUNCTION_ENV.exists():
    try:
        _yaml_cfg = yaml.safe_load(_FUNCTION_ENV.read_text()) or {}
    except yaml.YAMLError as exc:
        raise RuntimeError(f"Failed to parse {_FUNCTION_ENV}: {exc}") from exc


def _get(key: str, default: str | None = None) -> str | None:
    return os.getenv(key, _yaml_cfg.get(key, default))


MONGODB_URI: str | None = _get("MONGODB_URI")
MONGODB_DB: str = _get("MONGODB_DB", "smartstudy") or "smartstudy"
MONGODB_COLLECTION: str = _get("MONGODB_COLLECTION", "context") or "context"
VECTOR_INDEX_NAME: str = _get("VECTOR_INDEX_NAME", "vector_index") or "vector_index"
MONGODB_HISTORY: str = _get("MONGODB_HISTORY", "history") or "history"

PORT: int = int(_get("PORT", "8080") or "8080")
HOST: str = _get("HOST", "0.0.0.0") or "0.0.0.0"

EMBEDDING_MODEL: str = _get("EMBEDDING_MODEL", "text-embedding-005") or "text-embedding-005"
CHAT_MODEL: str = _get("CHAT_MODEL", "gemini-2.5-flash") or "gemini-2.5-flash"


def require_mongodb_uri() -> str:
    if not MONGODB_URI:
        raise RuntimeError(
            "MONGODB_URI is not configured. Set it in the environment or in "
            f"{_FUNCTION_ENV}."
        )
    return MONGODB_URI
