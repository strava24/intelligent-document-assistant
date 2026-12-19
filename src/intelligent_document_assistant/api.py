import logging
from fastapi import FastAPI
import inngest
import inngest.fast_api
from inngest.experimental import ai
from dotenv import load_dotenv
import os
import uuid
import datetime

from intelligent_document_assistant.data_loader import load_and_chunk_pdf, embed_texts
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


app = FastAPI() # initialize fast api

inngest.fast_api.serve(app, inngest_client, [rag_ingest_pdf])