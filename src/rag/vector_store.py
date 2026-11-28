"""Create and access the procurement knowledge vector store."""

import chromadb
from openai import OpenAI

from src.config.settings import OPENAI_API_KEY


COLLECTION_NAME = "procurement_knowledge"
EMBEDDING_MODEL = "text-embedding-3-small"


def get_vector_store(vector_store_directory):
    """Connect to the persistent ChromaDB collection."""

    client = chromadb.PersistentClient(
        path=str(vector_store_directory)
    )

    collection = client.get_or_create_collection(
        name=COLLECTION_NAME,
        metadata={"hnsw:space": "cosine"},
    )

    return collection


def create_vector_store(chunks, vector_store_directory):
    """Index document chunks if the collection is empty."""

    collection = get_vector_store(vector_store_directory)

    if collection.count() > 0:
        print("Knowledge base already indexed.")
        return collection

    if not chunks:
        raise ValueError("No document chunks were provided.")

    openai_client = OpenAI(api_key=OPENAI_API_KEY)

    for chunk in chunks:
        response = openai_client.embeddings.create(
            model=EMBEDDING_MODEL,
            input=chunk["content"],
        )

        embedding = response.data[0].embedding

        collection.add(
            ids=[f"{chunk['source']}_{chunk['chunk_id']}"],
            embeddings=[embedding],
            documents=[chunk["content"]],
            metadatas=[{
                "source": chunk["source"],
                "chunk_id": chunk["chunk_id"],
            }],
        )

    print(f"Indexed {collection.count()} document chunks.")

    return collection
