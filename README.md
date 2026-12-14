# Intelligent Document Assistant

A retrieval-augmented generation (RAG) app for asking questions about PDF documents.

> **Status:** early scaffold. The dependencies are set up, but PDF ingestion, querying and the UI are not implemented yet.

## Stack

| Part | Tool |
| --- | --- |
| UI | Streamlit |
| API | FastAPI, served by Uvicorn |
| Workflow orchestration | Inngest |
| PDF reading and chunking | LlamaIndex |
| Vector store | Qdrant |
| Embeddings and answer generation | Google Gemini |

## How it will work

1. **Ingest:** upload a PDF. The app splits its text into chunks, embeds them and stores them in Qdrant.
2. **Ask:** enter a question. The app retrieves the most relevant chunks and has Gemini answer from them.

Streamlit will trigger both workflows by sending events to Inngest, which runs them as functions hosted by FastAPI.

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

The application entry points have not been written yet, so there is nothing to launch. Once they exist, local development will also need Qdrant (requires Docker):

```bash
docker run -p 6333:6333 -v "$(pwd)/qdrant_storage:/qdrant/storage" qdrant/qdrant
```

and the Inngest dev server (requires Node.js), pointed at the FastAPI app:

```bash
npx inngest-cli@latest dev -u http://127.0.0.1:8000/api/inngest
```
