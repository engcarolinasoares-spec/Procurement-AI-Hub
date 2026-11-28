"""Split procurement documents into smaller text chunks."""


def split_into_chunks(
    documents: list[dict],
    max_words: int = 150,
    overlap_words: int = 30,
) -> list[dict]:
    """Split documents into overlapping word-based chunks."""

    if max_words <= 0:
        raise ValueError("max_words must be greater than zero.")

    if overlap_words < 0 or overlap_words >= max_words:
        raise ValueError(
            "overlap_words must be non-negative and smaller than max_words."
        )

    chunks = []

    for document in documents:
        words = document["content"].split()

        start = 0
        chunk_number = 1

        while start < len(words):
            end = start + max_words

            chunk_text = " ".join(words[start:end])

            chunks.append({
                "source": document["source"],
                "chunk_id": chunk_number,
                "content": chunk_text,
            })

            chunk_number += 1
            start += max_words - overlap_words

    return chunks
