import os
from pathlib import Path

from dotenv import load_dotenv


# Project root directory
PROJECT_ROOT = Path(__file__).resolve().parents[2]

# Load environment variables from the project root
load_dotenv(PROJECT_ROOT / ".env")


def get_required_env(variable_name: str) -> str:
    """Return a required environment variable or raise an error."""
    value = os.getenv(variable_name)

    if not value:
        raise ValueError(
            f"Missing required environment variable: {variable_name}"
        )

    return value


# OpenAI configuration
OPENAI_API_KEY = get_required_env("OPENAI_API_KEY")

# Agent model configuration
ORCHESTRATOR_MODEL = os.getenv(
    "ORCHESTRATOR_MODEL", "gpt-4.1-mini"
)

SUPPLIER_STATUS_MODEL = os.getenv(
    "SUPPLIER_STATUS_MODEL", "gpt-4.1-mini"
)

SUPPLIER_BLOCKING_MODEL = os.getenv(
    "SUPPLIER_BLOCKING_MODEL", "gpt-4.1-mini"
)

# Project directories
DATA_DIR = PROJECT_ROOT / "data"
KNOWLEDGE_BASE_DIR = PROJECT_ROOT / "knowledge_base"
DOCUMENTS_DIR = KNOWLEDGE_BASE_DIR / "documents"
VECTOR_STORE_DIR = KNOWLEDGE_BASE_DIR / "vector_store"

# Validate agent model configuration
AGENT_MODELS = {
    "orchestrator": ORCHESTRATOR_MODEL,
    "supplier_status": SUPPLIER_STATUS_MODEL,
    "supplier_blocking": SUPPLIER_BLOCKING_MODEL,
}

for agent_name, model_name in AGENT_MODELS.items():
    if not model_name.strip():
        raise ValueError(
            f"Model configuration for {agent_name} cannot be empty."
        )

# Validate project directories
for directory in (
    DATA_DIR,
    DOCUMENTS_DIR,
    VECTOR_STORE_DIR,
):
    directory.mkdir(parents=True, exist_ok=True)