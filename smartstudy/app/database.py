"""MongoDB Atlas connection helpers.

A single :class:`MongoClient` is created lazily and reused for the lifetime
of the process, mirroring the behaviour of the original TypeScript server.
"""

from __future__ import annotations

from pymongo import MongoClient
from pymongo.collection import Collection

import config

_APP_NAME = "devrel.googlecloud.rag"

_client: MongoClient | None = None


def get_client() -> MongoClient:
    global _client
    if _client is None:
        _client = MongoClient(config.require_mongodb_uri(), appName=_APP_NAME)
    return _client


def get_context_collection() -> Collection:
    """Return the collection populated by the ingestion Cloud Function."""
    return get_client()[config.MONGODB_DB][config.MONGODB_COLLECTION]

def get_history_collection() -> Collection:
    """Return the collection populated by the user message."""
    return get_client()[config.MONGODB_DB][config.MONGODB_HISTORY]

def close() -> None:
    global _client
    if _client is not None:
        _client.close()
        _client = None
