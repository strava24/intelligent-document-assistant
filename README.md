# Intelligent Document Assistant

A retrieval-augmented generation (RAG) app for asking questions about PDF documents.

> **Status:** in progress. The ingestion and query workflows run as Inngest functions, triggered by events. There is no UI yet.

## Stack

| Part | Tool |
| --- | --- |
| UI | Streamlit |
| API | FastAPI, served by Uvicorn |
| Workflow orchestration | Inngest |
| PDF reading and chunking | LlamaIndex |
| Vector store | Qdrant |
| Embeddings and answer generation | Google Gemini |

## What exists

| File (in `src/intelligent_document_assistant/`) | Contents |
| --- | --- |
| `api.py` | FastAPI app and two Inngest functions, `RAG: Ingest PDF` and `RAG: Query PDF` |
| `data_loader.py` | Reads a PDF, splits it into chunks (size 1000, overlap 200) and embeds text with `gemini-embedding-001` (3072 dimensions) |
| `vector_db.py` | `QdrantStorage`: creates the `docs` collection (cosine distance), upserts points and searches |
| `custom_types.py` | Pydantic models for passing data between workflow steps |

## How it works

1. **Ingest:** send the path of a PDF. The app splits its text into chunks, embeds them and stores them in Qdrant.
2. **Ask:** send a question. The app retrieves the most relevant chunks and has `gemini-3.8-flash` answer from them.

Inngest runs both workflows as functions hosted by FastAPI. For now you send the events from the Inngest dev server; Streamlit will send them once the UI exists.

## Setup

You need Python 3.13 and [uv](https://docs.astral.sh/uv/).

```bash
uv sync
```

Create a `.env` file in the project root with your [Gemini API key](https://aistudio.google.com/apikey):

```
GEMINI_API_KEY=your-key-here
```

## Running

Run everything from the project root. You need Docker running, and each long-running command below goes in its own terminal.

### 1. Qdrant (vector store)

```bash
docker run -d \
  --name qdrant \
  -p 6333:6333 \
  -p 6334:6334 \
  -v "$(pwd)/qdrant_storage:/qdrant/storage" \
  qdrant/qdrant
```

Port 6333 is the REST API and dashboard (http://127.0.0.1:6333/dashboard), and 6334 is gRPC. Data is kept in `./qdrant_storage` (gitignored), so run the command from the project root. Manage the container with `docker stop qdrant`, `docker start qdrant` and `docker logs -f qdrant`.

### 2. FastAPI server

```bash
INNGEST_DEV=1 uv run uvicorn intelligent_document_assistant.api:app --reload
```

It listens on http://127.0.0.1:8000 and exposes the Inngest endpoint at `/api/inngest`. `INNGEST_DEV=1` makes the Inngest SDK talk to the local dev server instead of Inngest Cloud. Add `--port <n>` to change the port, and update the dev server's `-u` URL to match.

### 3. Inngest dev server

Start it after the FastAPI server so the first sync succeeds (it retries if the app isn't up yet). See below for what the flags do.

```bash
docker run -d --name inngest-dev -p 8288:8288 -p 8289:8289 \
  inngest/inngest:latest inngest dev \
  -u http://host.docker.internal:8000/api/inngest --no-discovery
```

### 4. Check that it works

Open http://127.0.0.1:8288. Under Apps you should see `intelligent-document-assistant` with the functions `RAG: Ingest PDF` and `RAG: Query PDF`. To trigger them, go to Events, choose Send event and open the resulting run.

First ingest a PDF. `pdf_path` is a path on the machine running FastAPI; `source_id` is optional and defaults to the path.

```json
{"name": "rag/ingest_pdf", "data": {"pdf_path": "/absolute/path/to/file.pdf"}}
```

Then ask about it. `top_k` is optional and defaults to 5.

```json
{"name": "rag/query_pdf_ai", "data": {"question": "What is this document about?", "top_k": 5}}
```

The query run's output has `answer`, `sources` and `num_contexts`. The Streamlit UI is not written yet.

### Stopping

Press Ctrl+C in the uvicorn terminal, and stop the containers with `docker stop qdrant inngest-dev`.

### Inngest dev server details

The dev server receives events, calls your functions over HTTP and shows every run in a UI. Run it in Docker:

```bash
docker run -d \
  --name inngest-dev \
  -p 8288:8288 \
  -p 8289:8289 \
  inngest/inngest:latest \
  inngest dev \
  -u http://host.docker.internal:8000/api/inngest \
  --no-discovery
```

- `-u` is where the dev server finds your functions. Inside the container `127.0.0.1` is the container itself, so it uses `host.docker.internal` to reach the FastAPI app on your machine. The app must be listening on port 8000.
- `--no-discovery` stops it from scanning common local ports for other apps, so it syncs only with the `-u` URL.
- The UI is at http://127.0.0.1:8288. Port 8289 is the dev server's connect gateway.
- Start the FastAPI app with `INNGEST_DEV=1` so the SDK talks to the dev server instead of Inngest Cloud.

Day to day:

```bash
docker stop inngest-dev     # stop
docker start inngest-dev    # start again
docker logs -f inngest-dev  # follow logs
docker rm -f inngest-dev    # remove, for example to change the flags
```

Alternatively, without Docker (requires Node.js), use `npx inngest-cli@latest dev -u http://127.0.0.1:8000/api/inngest`.

### Troubleshooting

- **`no choices returned in openai api response`** on the `llm-answer` step: harmless. Dev server v1.56.0 parses Gemini replies as OpenAI replies when recording model and token details. The function still gets Gemini's response.
- **`function_config_invalid: no functions found`** in the FastAPI logs: the dev server synced but nothing is registered. Pass every function to `inngest.fast_api.serve(app, inngest_client, [your_function, ...])`. Decorating a function with `@inngest_client.create_function` does not register it.
- **The dev server keeps retrying and the UI shows no app:** the FastAPI app isn't running on port 8000, or the `-u` path doesn't match where `serve` mounts it (`/api/inngest` by default).
