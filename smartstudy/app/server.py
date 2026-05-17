"""SmartStudy chat server.

FastAPI port of the original Express/TypeScript orchestration layer.

Endpoints:
    GET  /          -> health/welcome message.
    POST /messages  -> send a user message, optionally grounded via RAG.
"""


from __future__ import annotations

import logging
import asyncio
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from google.cloud import storage
from langchain_google_vertexai import ChatVertexAI, VertexAIEmbeddings
from langchain_mongodb import MongoDBAtlasVectorSearch
from pydantic import BaseModel, Field

import config
import database
import os
os.environ["GRPC_DNS_RESOLVER"] = "native"


logger = logging.getLogger("smartstudy")
logging.basicConfig(level=logging.INFO)


SYSTEM_PROMPT = """You are SmartStudy, a formal academic tutor.

You help students study uploaded lecture material.

Rules:
- Answer only from the retrieved course material.
- If the material is insufficient, say so clearly.
- Always cite sources.
- Prefer citations in this format: [source: FILE_NAME, page X]
- If a chunk spans multiple pages, you may cite: [source: FILE_NAME, pages X-Y]
- Give a clear explanation first.
- Then provide a short summary.
- End with one follow-up study question.
- Do not invent facts or citations.
- Act as a mentor and offer study tips.
- Check for students' understanding after each question if not mentioned otherwise.
"""


class MessageRequest(BaseModel):
    text: str = Field(..., min_length=1, description="User question.")
    rag: bool = Field(
        default=True,
        description="When true, retrieve context from MongoDB Atlas Vector Search.",
    )
    session_id: str = Field(
        default="default_session",
        description="A unique identifier for the user's chat session.",
    )


class MessageResponse(BaseModel):
    text: str



def _format_context(docs: list[Any]) -> str:
    """Render retrieved chunks with their citation metadata."""
    lines: list[str] = []
    for doc in docs:
        meta = doc.metadata or {}
        source = meta.get("source_file", "unknown")
        pages = meta.get("page_numbers") or (
            [meta["primary_page"]] if meta.get("primary_page") is not None else []
        )
        if len(pages) > 1:
            citation = f"[source: {source}, pages {pages[0]}-{pages[-1]}]"
        elif pages:
            citation = f"[source: {source}, page {pages[0]}]"
        else:
            citation = f"[source: {source}]"
        lines.append(f"{citation}\n{doc.page_content}")
    return "\n\n".join(lines)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Eager-initialise the heavy objects so the first request is fast and any
    # configuration error surfaces at startup rather than mid-conversation.
    collection = database.get_context_collection()
    history_collection = database.get_history_collection()

    embeddings = VertexAIEmbeddings(model_name=config.EMBEDDING_MODEL)

    vector_store = MongoDBAtlasVectorSearch(
        collection=collection,
        embedding=embeddings,
        index_name=config.VECTOR_INDEX_NAME,
        text_key="text",
        embedding_key="embedding",
    )

    model = ChatVertexAI(
        model=config.CHAT_MODEL,
        max_output_tokens=2048,
        temperature=0.5,
        top_p=0.9,
        top_k=20,
    )

    app.state.retriever = vector_store.as_retriever()
    app.state.model = model
    app.state.history = history_collection

    logger.info(
        "SmartStudy ready (db=%s, collection=%s, index=%s, model=%s, history_collection=%s)",
        config.MONGODB_DB,
        config.MONGODB_COLLECTION,
        config.VECTOR_INDEX_NAME,
        config.CHAT_MODEL,
        config.MONGODB_HISTORY,
    )

    try:
        yield
    finally:
        database.close()


app = FastAPI(title="SmartStudy", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
async def root() -> dict[str, str]:
    return {"message": "Welcome to SmartStudy!"}


@app.post("/messages", response_model=MessageResponse)
async def post_message(body: MessageRequest) -> MessageResponse:
    prompt = f"User question: {body.text}."

    if body.rag:
        try:
            docs = await asyncio.to_thread(app.state.retriever.invoke, body.text)
        except Exception:
            logger.exception("Retrieval of context failed")
            docs = []

        if docs:
            prompt += "\n\nContext:\n" + _format_context(docs)
        else:
            logger.warning("No context retrieved for question: %s", body.text)

    history_collection = app.state.history
    session_id = body.session_id

    # Récupération de l'historique de la session depuis MongoDB
    doc = history_collection.find_one({"session_id": session_id})
    if doc is not None:
        # doc["history"] est une liste de listes e.g. [["system", "..."], ["human", "..."]]
        current_history = doc["history"]
    else:
        # Initialisation avec le prompt système
        current_history = [["system", SYSTEM_PROMPT]]

    try:
        # Invoque le modèle avec l'historique actuel et le nouveau prompt
        response = await asyncio.to_thread(app.state.model.invoke, current_history + [["human", prompt]])
    except Exception:
        logger.exception("Model invocation failed")
        raise HTTPException(status_code=500, detail="Model invocation failed.")

    text_response = getattr(response, "content", None)
    if not text_response:
        raise HTTPException(status_code=500, detail="Model invocation failed.")
    if isinstance(text_response, list):
        text_response = "".join(
            part if isinstance(part, str) else part.get("text", "")
            for part in text_response
        )

    # Mise à jour locale de l'historique
    current_history.append(["human", body.text])
    current_history.append(["assistant", text_response])
    
    # Mise à jour dans MongoDB avec upsert
    history_collection.update_one(
        {"session_id": session_id},
        {"$set": {"history": current_history}},
        upsert=True
    )

    return MessageResponse(text=text_response)

@app.get("/documents")
async def get_documents(session_id: str):
    collection = database.get_context_collection()
    # Chercher tous les noms de fichiers uniques qui commencent par l'ID de session
    regex = f"^{session_id}/"
    files = collection.distinct("source_file", {"source_file": {"$regex": regex}})
    
    # On retire le préfixe "session_id/" pour un affichage plus propre côté interface
    clean_files = [f.split("/", 1)[1] for f in files if "/" in f]
    return {"documents": clean_files}

@app.delete("/documents")
async def delete_document(session_id: str, filename: str):
    full_name = f"{session_id}/{filename}"
    
    # 1. Supprimer les connaissances vectorielles de MongoDB
    collection = database.get_context_collection()
    collection.delete_many({"source_file": full_name})
    
    # 2. Supprimer le PDF physique de Google Cloud Storage
    try:
        client = storage.Client()
        bucket = client.bucket("smartstudy-pdfs-kacper") 
        blob = bucket.blob(full_name)
        blob.delete()
    except Exception as e:
        logger.error(f"Failed to delete {full_name} from GCS: {e}")
        
    return {"status": "deleted"}

@app.get("/history")
async def get_chat_history(session_id: str):
    history_collection = app.state.history
    doc = history_collection.find_one({"session_id": session_id})
    
    if doc:
        raw_history = doc.get("history", [])
        # On convertit le format LangChain ["human", "text"] 
        # en format Streamlit {"role": "user", "content": "text"}
        formatted_history = []
        for role, content in raw_history:
            if role == "system": continue # On n'affiche pas le prompt système
            
            st_role = "user" if role == "human" else role
            formatted_history.append({"role": st_role, "content": content})
            
        return {"history": formatted_history}
    
    return {"history": []}

@app.delete("/history")
async def delete_chat_history(session_id: str):
    history_collection = app.state.history
    # On supprime toute l'historique de la session dans MongoDB
    history_collection.delete_one({"session_id": session_id})
    return {"status": "history deleted"}


def run() -> None:
    """Entry point for ``uv run smartstudy-server``."""
    import uvicorn

    uvicorn.run(
        "server:app",
        host=config.HOST,
        port=config.PORT,
        reload=False,
    )


if __name__ == "__main__":
    run()
