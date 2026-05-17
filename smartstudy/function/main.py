import os
import tempfile
from typing import Any, List, Dict

import functions_framework
from google.cloud import storage
from pymongo import MongoClient
from pypdf import PdfReader
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_google_vertexai import VertexAIEmbeddings


def extract_pages_from_pdf(file_path: str) -> List[Dict[str, Any]]:
    reader = PdfReader(file_path)
    pages = []

    for page_num, page in enumerate(reader.pages, start=1):
        text = page.extract_text() or ""
        pages.append({
            "page_number": page_num,
            "text": text
        })

    return pages


def chunk_pages(pages: List[Dict[str, Any]], chunk_size=1000, chunk_overlap=200):
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
    )

    full_text = ""
    page_char_positions = []

    for page in pages:
        page_start = len(full_text)
        page_text = page["text"]
        full_text += page_text + "\n\n"
        page_char_positions.append({
            "page_number": page["page_number"],
            "start": page_start,
            "end" : len(full_text) - 2
        })

    if not full_text.strip():
        return []


    chunks = splitter.split_text(full_text)

    docs = []
    current_pos = 0

    for chunk_idx, chunk in enumerate(chunks):
        chunk_start = full_text.find(chunk, current_pos)
        if chunk_start == -1:
            chunk_start = current_pos
        chunk_end = chunk_start + len(chunk)

        pages_spanned = []
        for page_info in page_char_positions:
            if not(chunk_end <= page_info["start"] or chunk_start >= page_info["end"]):
                pages_spanned.append(page_info["page_number"])

        docs.append({
            "text": chunk,
            "page_numbers": pages_spanned,
            "primary_page": pages_spanned[0] if pages_spanned else None,
            "chunk_index": chunk_idx,
        })

        current_pos = chunk_start + 1

    return docs


def ingest_pdf(bucket_name: str, file_name: str):
    if not file_name.lower().endswith(".pdf"):
        print(f"Skipping non-PDF file: {file_name}")
        return

    storage_client = storage.Client()
    bucket = storage_client.bucket(bucket_name)
    blob = bucket.blob(file_name)

    temp_path = None

    try:
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as temp_file:
            blob.download_to_filename(temp_file.name)
            temp_path = temp_file.name

        print(f"Downloaded gs://{bucket_name}/{file_name} to {temp_path}")

        pages = extract_pages_from_pdf(temp_path)
        if not pages or not any (p["text"].strip() for p in pages):
            print("No extractable text found in PDF.")
            return

        chunks = chunk_pages(pages)
        print(f"Created {len(chunks)} chunks from {len(pages)} pages")

        if not chunks:
            print("No chunks were created.")
            return

        embeddings = VertexAIEmbeddings(model_name="text-embedding-005")
        chunk_texts = [chunk["text"] for chunk in chunks]
        vectors = embeddings.embed_documents(chunk_texts)

        mongo_uri = os.environ["MONGODB_URI"]
        mongo_db = os.environ["MONGODB_DB"]
        mongo_collection = os.environ["MONGODB_COLLECTION"]

        client = MongoClient(mongo_uri)
        collection = client[mongo_db][mongo_collection]

        docs = []
        for chunk, embedding in zip(chunks, vectors):
            docs.append({
                    "text": chunk["text"],
                    "embedding": embedding,
                    "source_file": file_name,
                    "chunk_index": chunk["chunk_index"],
                    "primary_page": chunk["primary_page"],
                    "page_numbers": chunk["page_numbers"]
            })

        if docs:
            collection.delete_many({"source_file": file_name})
            collection.insert_many(docs)
            print(f"Inserted {len(docs)} chunks into MongoDB")

    finally:
        if temp_path and os.path.exists(temp_path):
            os.remove(temp_path)


@functions_framework.cloud_event
def process_pdf(cloud_event: Any):
    data = cloud_event.data
    bucket_name = data["bucket"]
    file_name = data["name"]

    print(f"Received file: gs://{bucket_name}/{file_name}")
    ingest_pdf(bucket_name, file_name)