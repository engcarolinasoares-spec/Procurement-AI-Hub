"""Initialize the procurement knowledge base."""

from src.config.settings import DOCUMENTS_DIR, VECTOR_STORE_DIR
from src.rag.documents import load_documents
from src.rag.chunking import split_into_chunks
from src.rag.vector_store import create_vector_store


def initialize_knowledge_base():
    """Load, chunk and index documents when the collection is empty."""

    documents = load_documents(DOCUMENTS_DIR)

    if not documents:
        raise ValueError(
            "No Markdown documents found in the knowledge base."
        )

    chunks = split_into_chunks(documents)

    collection = create_vector_store(
        chunks,
        VECTOR_STORE_DIR,
    )

    print(
        f"Knowledge base ready. "
        f"Stored chunks: {collection.count()}"
    )

    return collection
