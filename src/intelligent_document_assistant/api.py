import logging
from fastapi import FastAPI
import inngest
import inngest.fast_api
from inngest.experimental import ai
from dotenv import load_dotenv
import os
import uuid
import datetime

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
    return {"ok": True}  # placeholder; real steps go here
app = FastAPI() # initialize fast api

inngest.fast_api.serve(app, inngest_client, [rag_ingest_pdf])