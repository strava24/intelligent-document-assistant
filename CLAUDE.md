# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project state

A RAG application for asking questions about PDF documents. It is partly built. In `src/intelligent_document_assistant/`:

- `api.py`: FastAPI app and the Inngest functions `rag_ingest_pdf` (event `rag/ingest_pdf`) and `rag_query_pdf_ai` (event `rag/query_pdf_ai`), which searches Qdrant and generates the answer with Gemini.
- `data_loader.py`: PDF reading, chunking (`SentenceSplitter`, 1000/200) and Gemini embeddings.
- `vector_db.py`: `QdrantStorage` (collection `docs`, cosine, upsert and search).
- `custom_types.py`: Pydantic models for step results.

There is no Streamlit UI yet (`ui.py` does not exist). `__init__.py` is still the placeholder `main()`.

Import sibling modules by package path (`from intelligent_document_assistant.data_loader import ...`); top-level imports break the `uvicorn` command.

## Commands

Python 3.13, managed with uv.

```bash
uv sync                  # install from uv.lock
uv add <package>         # add a dependency (updates pyproject.toml and uv.lock)
uv build                 # build the package
```

`requirements.txt` is a hand-kept, unpinned copy of the dependencies in `pyproject.toml`. When adding or removing a dependency, update it too.

No linter or test runner is configured. If adding them, use `uv add --dev ruff pytest`, then:

```bash
uv run ruff check .
uv run ruff format .
uv run pytest
uv run pytest tests/test_file.py::test_name   # single test
```

### Running the app

Local development needs these processes, each in its own terminal. The Streamlit command will work once `ui.py` exists.

```bash
docker run -d --name qdrant -p 6333:6333 -p 6334:6334 -v "$(pwd)/qdrant_storage:/qdrant/storage" qdrant/qdrant
```

```bash
INNGEST_DEV=1 uv run uvicorn intelligent_document_assistant.api:app --reload
```

```bash
docker run -d --name inngest-dev -p 8288:8288 -p 8289:8289 inngest/inngest:latest \
  inngest dev -u http://host.docker.internal:8000/api/inngest --no-discovery
```

```bash
uv run streamlit run src/intelligent_document_assistant/ui.py
```

The Inngest dev server UI is at http://127.0.0.1:8288 and shows each function run and its steps. The dev server runs in Docker, so it reaches the app through `host.docker.internal`, not `127.0.0.1`. A function must be passed to `inngest.fast_api.serve(...)` to be registered; otherwise the sync fails with `function_config_invalid: no functions found`.

## Architecture

The intended design; see Project state for what is built. Streamlit is not built yet.

- **Streamlit** is the UI for uploading PDFs and asking questions. It triggers work by sending Inngest events rather than doing parsing or LLM calls itself.
- **FastAPI** hosts the Inngest functions, exposed through `inngest.fast_api.serve` at `/api/inngest`.
- **Inngest** orchestrates two workflows:
  - Ingestion: parse the PDF, chunk it, embed the chunks, upsert them into Qdrant.
  - Query: embed the question, search Qdrant, generate an answer with Gemini from the retrieved chunks.
- **LlamaIndex** (`llama-index-core`, `llama-index-readers-file`) handles PDF reading and chunking.
- **Qdrant** is the vector store.
- **Gemini** provides embeddings (`gemini-embedding-001`, 3072 dimensions) and answer generation (`gemini-3.8-flash`).

Things that span these pieces:

- The answer is generated with `ctx.step.ai.infer` and Inngest's Gemini adapter, imported as `from inngest.experimental.ai import gemini` (`ai.gemini` raises `AttributeError`). The body is Gemini's REST format: `temperature` and `maxOutputTokens` go in `generationConfig`, and roles in `contents` are only `user` or `model`.
- Dev server v1.56.0 shows `no choices returned in openai api response` on Gemini AI steps. It is harmless: only the dashboard's model and token details are affected.
- Each expensive or failure-prone operation belongs in its own `step.run`, so a retry resumes there instead of re-parsing or re-embedding. Step return values must be serializable.
- Ingestion and query must use the same embedding model, and the Qdrant collection's vector size must match its output dimension. Changing either means re-ingesting.
- Use deterministic point IDs (for example, derived from source file and chunk index) so retries and re-uploads overwrite instead of duplicating.
- Streamlit gets no direct return value from an event. It has to poll for the run's output.

## Configuration

Secrets go in `.env` (gitignored), loaded with `python-dotenv`.

Access Gemini through `llama-index-llms-google-genai` and `llama-index-embeddings-google-genai`, which are built on the `google-genai` SDK. Don't add the deprecated `google-generativeai`.
