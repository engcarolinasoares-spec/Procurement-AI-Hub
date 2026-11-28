"""Retrieve relevant procurement knowledge from ChromaDB."""

from openai import OpenAI

from src.config.settings import OPENAI_API_KEY
from src.rag.vector_store import EMBEDDING_MODEL


def retrieve_documents(
    question: str,
    collection,
    number_of_results: int = 3,
) -> list[dict]:
    """Retrieve the most relevant document chunks for a question."""

    if not question.strip():
        raise ValueError("The question cannot be empty.")

    if number_of_results < 1:
        raise ValueError("number_of_results must be at least 1.")

    if collection.count() == 0:
        return []

    openai_client = OpenAI(api_key=OPENAI_API_KEY)

    response = openai_client.embeddings.create(
        model=EMBEDDING_MODEL,
        input=question,
    )

    question_embedding = response.data[0].embedding

    results = collection.query(
        query_embeddings=[question_embedding],
        n_results=min(number_of_results, collection.count()),
    )

    retrieved_documents = []

    for index, content in enumerate(results["documents"][0]):
        retrieved_documents.append({
            "content": content,
            "source": results["metadatas"][0][index]["source"],
            "chunk_id": results["metadatas"][0][index]["chunk_id"],
        })

    return retrieved_documents
