from dotenv import load_dotenv
from llama_index.core.node_parser import SentenceSplitter
from llama_index.embeddings.google_genai import GoogleGenAIEmbedding
from llama_index.readers.file import PDFReader

load_dotenv()

EMBED_MODEL = "gemini-embedding-001"
EMBED_DIM = 3072  # must match the Qdrant collection's vector size

# reads GOOGLE_API_KEY (or GEMINI_API_KEY) from the environment
embed_model = GoogleGenAIEmbedding(model_name=EMBED_MODEL)

splitter = SentenceSplitter(chunk_size=1000, chunk_overlap=200)

def load_and_chunk_pdf(path: str) -> list[str]:
    docs = PDFReader().load_data(file=path)
    texts = [d.text for d in docs if getattr(d, "text", None)]
    chunks = []
    for t in texts:
        chunks.extend(splitter.split_text(t))
    return chunks


def embed_texts(texts: list[str]) -> list[list[float]]:
    """Embed document chunks, in batches, for storing in the vector database."""
    return embed_model.get_text_embedding_batch(texts)


def embed_query(question: str) -> list[float]:
    """Embed a question for searching the stored chunks."""
    return embed_model.get_query_embedding(question)
