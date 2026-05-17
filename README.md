# INFO-H505-Project-SmartStudy-Cloud-Agent

SmartStudy is a cloud-native "Tutor" that ingests lecture PDFs uploaded to Google Cloud Storage and serves a context-aware chat backed by MongoDB Atlas Vector Search, Vertex AI embeddings, and Gemini 2.5 Flash.

## Repository layout

```
smartstudy/
├── function/          # GCS-triggered Cloud Function: PDF -> chunks -> embeddings -> MongoDB
│   ├── main.py
│   ├── requirements.txt
│   └── .env.yaml      # shared config (MONGODB_URI, MONGODB_DB, ...)
├── app/               # FastAPI chat server (RAG orchestration)
│   ├── config.py
│   ├── database.py
│   ├── server.py
│   ├── retrieve_test.py
│   └── pyproject.toml # managed by uv
├── deploy.sh
└── deploy_full.sh
```

The chat server reuses `function/.env.yaml` so ingestion and retrieval always point at the same database, collection, and vector index.

---

## 1. One-time setup

Install the Google Cloud CLI on your local machine, then:

```bash
gcloud auth login
gcloud config set project smartstudy-ca
```

If you want Vertex AI to work locally (chat server, `retrieve_test.py`, etc.):

```bash
gcloud auth application-default login
gcloud auth application-default set-quota-project smartstudy-ca
```

Install [`uv`](https://docs.astral.sh/uv/) (used for the Python chat server):

```bash
# Arch
sudo pacman -S uv
# or, cross-platform
curl -LsSf https://astral.sh/uv/install.sh | sh
```

---

## 2. Get the project code

```bash
git clone <repo-url>
cd INFO-H505-Project-SmartStudy-Cloud-Agent/smartstudy
```

---

## 3. Configure `.env.yaml`

Create `smartstudy/function/.env.yaml` (already provided in this repo — **do not share it**):

```yaml
MONGODB_URI: "<connection-link-to-cluster>"
MONGODB_DB: "smartstudy"
MONGODB_COLLECTION: "context"
MONGODB_COLLECTION_HISTORY: "history"
VECTOR_INDEX_NAME: "vector_index"
```

Both the Cloud Function and the chat server read from this file.

---

## 4. Deploy the ingestion Cloud Function

There are two deploy scripts: `deploy.sh` (normal case) and `deploy_full.sh` (run once per new bucket to grant Eventarc/Pub/Sub IAM bindings).

```bash
./deploy.sh
```

---

## 5. Test ingestion

Upload a PDF:

```bash
gcloud storage cp your-file.pdf gs://smartstudy-pdfs-kacper/
```

The bucket name is hard-coded in `deploy.sh` — change it there if you use a different bucket.

Check the function logs:

```bash
gcloud functions logs read process_pdf --region=europe-west1 --gen2 --limit=50
```

---

## 6. Test retrieval (MongoDB Vector Search)

From `smartstudy/app/`:

```bash
cd app
uv sync
uv run python retrieve_test.py
```

Then enter a question when prompted, for example:

> What is this document about?

If everything is wired correctly, you should see output like:

![Retrieve test output](images/retrieve_test.png)

---

## 7. Run the chat server (RAG orchestration) and the chat interface

The FastAPI server exposes the tutor chat over HTTP. It loads config from `../function/.env.yaml` automatically.

```bash
cd smartstudy/app
uv sync                                              # first time only
uv run uvicorn server:app --host 0.0.0.0 --port 8080
# or equivalently
uv run python server.py
```

Then, **in a separate terminal**, launch the Streamlit interface:

```bash
cd smartstudy/app
uv run streamlit run streamlit_app.py
```

### Endpoints

- `GET /` — welcome/health message.
- `POST /messages` — JSON body:

  ```json
  { "text": "Summarise chapter 1", "rag": true }
  ```

  Returns `{ "text": "..." }`. When `rag` is `true` (default), the server retrieves the top-k chunks from MongoDB Atlas Vector Search and injects them with citation metadata (`[source: FILE_NAME, page X]`) into the prompt before calling Gemini 2.5 Flash.

### Quick smoke test

```bash
curl -s http://localhost:8080/
curl -s -X POST http://localhost:8080/messages \
  -H 'content-type: application/json' \
  -d '{"text":"What is this document about?","rag":true}'
```

### Local environment overrides

If you want to override any value from `.env.yaml` without editing it, create `smartstudy/app/.env` (see `.env.example`) with entries like:

```
CHAT_MODEL=gemini-2.5-flash
PORT=8080
```

---

## Notes

- Run `./deploy.sh` whenever you change the Cloud Function code.
- Do not modify project configuration (bucket, function name, region) without coordinating.
- Do not deploy at the same time as someone else.
- The chat server keeps conversation history in memory only; persisting it to MongoDB is planned as the "Conversation Memory" advanced feature.
