import os
from pathlib import Path

import yaml
from pymongo import MongoClient
from langchain_google_vertexai import VertexAIEmbeddings


BASE_DIR = Path(__file__).resolve().parent.parent
ENV_PATH = BASE_DIR / "function" / ".env.yaml"
print(f"Loading configuration from: {ENV_PATH}")

cfg = yaml.safe_load(ENV_PATH.read_text()) if ENV_PATH.exists() else {}

MONGODB_URI = os.getenv("MONGODB_URI", cfg.get("MONGODB_URI"))
MONGODB_DB = os.getenv("MONGODB_DB", cfg.get("MONGODB_DB"))
MONGODB_COLLECTION = os.getenv("MONGODB_COLLECTION", cfg.get("MONGODB_COLLECTION"))
VECTOR_INDEX_NAME = os.getenv("VECTOR_INDEX_NAME", cfg.get("VECTOR_INDEX_NAME")) 

embeddings = VertexAIEmbeddings(model_name="text-embedding-005")

def retrieve_chunks(question: str, top_k: int = 3):
    query_vector = embeddings.embed_query(question)

    client = MongoClient(MONGODB_URI)
    collection = client[MONGODB_DB][MONGODB_COLLECTION]

    pipeline = [
        {
            "$vectorSearch": {
                "index": VECTOR_INDEX_NAME,
                "path": "embedding",
                "queryVector": query_vector,
                "numCandidates": 50,
                "limit": top_k,
            }
        },
        {
            "$project": {
                "_id": 0,
                "text": 1,
                "source_file": 1,
                "primary_page": 1,
                "page_numbers": 1,
                "chunk_index": 1,
                "score": {"$meta": "vectorSearchScore"},
            }
        },
    ]

    return list(collection.aggregate(pipeline))


if __name__ == "__main__":
    while True:
        question = input("Question: ").strip()
        if question.lower() in {"exit", "quit"}:
            break

        results = retrieve_chunks(question)

        print("\nTop results:\n")
        for i, doc in enumerate(results, start=1):
            print(f"Result {i}")
            print(f"Source file  : {doc.get('source_file')}")
            print(f"Primary page : {doc.get('primary_page')}")
            print(f"Pages        : {doc.get('page_numbers')}")
            print(f"Chunk index  : {doc.get('chunk_index')}")
            print(f"Score        : {doc.get('score')}")
            print(f"Text preview : {doc.get('text', '')[:500]}")
            print("-" * 60)