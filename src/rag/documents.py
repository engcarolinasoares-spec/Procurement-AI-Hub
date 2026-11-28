"""Load Markdown documents from the procurement knowledge base."""

from pathlib import Path


def load_documents(documents_directory: Path) -> list[dict]:
    """Load all Markdown documents from a directory."""

    documents_directory = Path(documents_directory)

    if not documents_directory.exists():
        raise FileNotFoundError(
            f"Documents directory not found: {documents_directory}"
        )

    documents = []

    for file_path in sorted(documents_directory.rglob("*.md")):
        content = file_path.read_text(encoding="utf-8").strip()

        if content:
            documents.append({
                "source": file_path.name,
                "content": content,
            })

    return documents
