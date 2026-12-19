import logging
from fastapi import FastAPI
import inngest
import inngest.fast_api
from inngest.experimental.ai import gemini
from dotenv import load_dotenv
import os
import uuid
import datetime

from intelligent_document_assistant.data_loader import load_and_chunk_pdf, embed_texts, embed_query
from intelligent_document_assistant.vector_db import QdrantStorage
from intelligent_document_assistant.custom_types import *

load_dotenv()

inngest_client = inngest.Inngest(
    app_id="intelligent-document-assistant",
    logger=logging.getLogger("uvicorn"),
    is_production=False,
    serializer=inngest.PydanticSerializer() # pydantic for type safety
)

@inngest_client.create_function(
    fn_id="RAG: Ingest PDF",
    trigger=inngest.TriggerEvent(event="rag/ingest_pdf")
)
async def rag_ingest_pdf(ctx: inngest.Context) -> dict:
    def _load(ctx: inngest.Context) -> ChunkAndSrc:
        pdf_path = ctx.event.data["pdf_path"]
        source_id = ctx.event.data.get("source_id", pdf_path)
        chunks = load_and_chunk_pdf(pdf_path)
        return ChunkAndSrc(chunks=chunks, source_id=source_id)

    def _upsert(chunks_and_src: ChunkAndSrc) -> UpsertResult:
        chunks = chunks_and_src.chunks
        source_id = chunks_and_src.source_id
        vecs = embed_texts(chunks)
        ids = [str(uuid.uuid5(uuid.NAMESPACE_URL, f"{source_id}:{i}")) for i in range(len(chunks))]
        payloads = [{"source": source_id, "text": chunks[i]} for i in range(len(chunks))]
        QdrantStorage().upsert(ids, vecs, payloads)
        return UpsertResult(ingested=len(chunks))

    # step 01
    chunks_and_src = await ctx.step.run("loand-and-chunk", lambda: _load(ctx), output_type=ChunkAndSrc) # await to run the steps sequentially

    # step 02
    ingested = await ctx.step.run("embed-and-upsert", lambda: _upsert(chunks_and_src), output_type=UpsertResult)

    return ingested.model_dump()

@inngest_client.create_function(
    fn_id="RAG: Query PDF",
    trigger=inngest.TriggerEvent(event="rag/query_pdf_ai")
)
async def rag_query_pdf_ai (ctx: inngest.Context):
    def search(question: str, top_k: int=5) -> SearchResult:
        query_vector = embed_query(question)
        store = QdrantStorage()
        found = store.search(query_vector, top_k)

        return SearchResult(contexts=found["contexts"], sources=found["sources"])

    question = ctx.event.data["question"]
    top_k = int(ctx.event.data.get("top_k", 5))

    # step 01
    found = await ctx.step.run("embed-and-search", lambda: search(question, top_k), output_type=SearchResult)

    context_block = "\n\n".join(f"- {c}" for c in found.contexts)
    user_content = (
        "Use the following context to answer the question.\n\n"
        f"Context:\n{context_block}\n\n"
        f"Question: {question}\n"
        "Answer concisely using the context above."
    )

    print(user_content) # TODO: remove this

    adapter = gemini.Adapter(
        auth_key=os.getenv("GEMINI_API_KEY"),
        model="gemini-3.8-flash"
    )

    # step 02: the Inngest server makes the model call, so it is retried and traced like any other step
    response = await ctx.step.ai.infer(
        "llm-answer",
        adapter=adapter,
        body={
            "systemInstruction": {
                "parts": [{"text": "You answer questions using only the provided context. If the context does not contain the answer, say you don't know."}]
            },
            "contents": [{"role": "user", "parts": [{"text": user_content}]}],
            "generationConfig": {"temperature": 0.2, "maxOutputTokens": 1024}
        }
    )

    parts = response["candidates"][0]["content"]["parts"]
    answer = "".join(p.get("text", "") for p in parts).strip()

    return QueryResult(answer=answer, sources=found.sources, num_contexts=len(found.contexts)).model_dump()


app = FastAPI() # initialize fast api

inngest.fast_api.serve(app, inngest_client, [rag_ingest_pdf, rag_query_pdf_ai])