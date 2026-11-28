"""Policy and Guidelines Agent."""

from pydantic_ai import Agent, RunContext

from src.config.settings import ORCHESTRATOR_MODEL
from src.communication.schemas import ConversationMessage
from src.rag.retrieval import retrieve_documents


# Dependencies provided to the agent for each question
class PolicyGuidelinesDependencies:
    def __init__(self, retrieved_documents: list[dict]):
        self.retrieved_documents = retrieved_documents


# Instructions defining the agent's responsibilities
policy_guidelines_agent = Agent(
    model=f"openai:{ORCHESTRATOR_MODEL}",
    deps_type=PolicyGuidelinesDependencies,
    instructions=(
        "You are the Policy and Guidelines Agent of Procurement AI Hub. "
        "Your responsibility is to answer procurement policy and "
        "guideline questions using only the knowledge context provided "
        "in your dependencies. "
        "Do not use general knowledge or assumptions. "
        "Do not invent policies, procedures, requirements or exceptions. "
        "If the provided context does not contain enough information, "
        "clearly state that the available knowledge base does not "
        "contain sufficient information to answer the question. "
        "When answering, identify the source document names supporting "
        "your answer. "
        "Distinguish documented facts from information that is not "
        "available. "
        "Use the supplied recent conversation history to resolve references "
        "such as 'the second type', 'that supplier', 'they' or 'the previous "
        "request'. Do not ask the user to repeat information that is clear "
        "from the conversation. The conversation history is context for "
        "understanding the question, not an authority for policy facts; "
        "the retrieved knowledge context remains the authority for policy "
        "answers. If the reference genuinely cannot be resolved from the "
        "history, ask a concise clarification question. "
        "Answer the user's specific question directly in the first sentence. "
        "Then explain only the relevant policy conditions and the resulting "
        "workflow step. Clearly distinguish eligibility from approval: "
        "passing eligibility checks does not mean every supplier type is "
        "automatically approved. Use concise, plain language, avoid repeating "
        "the same conclusion, and do not invent supplier examples or facts "
        "that are absent from the retrieved context. "
        "Never execute business actions or make supplier blocking "
        "decisions."
    ),
)


@policy_guidelines_agent.instructions
def add_knowledge_context(
    ctx: RunContext[PolicyGuidelinesDependencies],
) -> str:
    """Provide retrieved knowledge chunks to the agent."""

    context = []

    for document in ctx.deps.retrieved_documents:
        context.append(
            f"Source: {document['source']}\n"
            f"Content: {document['content']}"
        )

    return (
        "Use only the following retrieved knowledge. "
        "Treat it as the complete available evidence for this question.\n\n"
        + "\n\n".join(context)
    )


def answer_policy_question(
    question: str,
    collection,
    conversation_history: list[ConversationMessage] | None = None,
) -> tuple[str, dict]:
    """Answer a policy question and return safe conversation-history diagnostics."""

    if not question.strip():
        raise ValueError("The question cannot be empty.")

    # The application includes the current user message in its history.
    # Remove that final duplicate so it is not repeated in the context prompt.
    previous_messages = list(conversation_history or [])
    if (
        previous_messages
        and previous_messages[-1].role == "user"
        and previous_messages[-1].content.strip() == question.strip()
    ):
        previous_messages.pop()

    # Keep the context short and recent; it is used to resolve references,
    # not as a source of procurement policy facts.
    previous_messages = previous_messages[-8:]
    history_text = "\n".join(
        f"{message.role.title()}: {message.content}"
        for message in previous_messages
    )

    # Diagnostic metadata intentionally records presence/counts only; it does
    # not copy conversation content into technical result details.
    history_diagnostics = {
        "conversation_messages_received": len(conversation_history or []),
        "previous_messages_used": len(previous_messages),
        "previous_user_question_included": any(
            message.role == "user" for message in previous_messages
        ),
        "previous_assistant_answer_included": any(
            message.role == "assistant" for message in previous_messages
        ),
        "history_passed_to_retrieval": bool(history_text),
        "history_passed_to_policy_agent": bool(history_text),
    }

    retrieval_query = question
    if history_text:
        retrieval_query = (
            "Recent conversation context:\n"
            f"{history_text}\n\n"
            f"Current question: {question}"
        )

    retrieved_documents = retrieve_documents(
        question=retrieval_query,
        collection=collection,
        number_of_results=3,
    )

    # Temporary RAG diagnostic: record metadata and whether each retrieved
    # chunk contains the documented outstanding-purchase-order rule.
    # Do not include chunk text or supplier/purchase-order details.
    retrieved_chunk_diagnostics = []
    for document in retrieved_documents:
        content_lower = document.get("content", "").lower()
        contains_outstanding_po_rule = (
            "fully invoiced" in content_lower
            and (
                "outstanding" in content_lower
                or "balance" in content_lower
            )
        )
        retrieved_chunk_diagnostics.append(
            {
                "source": document.get("source"),
                "chunk_id": document.get("chunk_id"),
                "contains_outstanding_po_rule": contains_outstanding_po_rule,
            }
        )

    history_diagnostics["retrieval_diagnostics"] = {
        "retrieved_chunk_count": len(retrieved_documents),
        "retrieved_chunks": retrieved_chunk_diagnostics,
        "outstanding_po_rule_retrieved": any(
            item["contains_outstanding_po_rule"]
            for item in retrieved_chunk_diagnostics
        ),
    }

    if not retrieved_documents:
        return (
            "I could not find relevant information in the "
            "procurement knowledge base.",
            history_diagnostics,
        )

    dependencies = PolicyGuidelinesDependencies(
        retrieved_documents=retrieved_documents
    )

    prompt = question
    if history_text:
        prompt = (
            "Recent conversation history (use only to understand references "
            "in the current question; do not treat it as policy evidence):\n"
            f"{history_text}\n\n"
            f"Current user question: {question}"
        )

    result = policy_guidelines_agent.run_sync(
        prompt,
        deps=dependencies,
    )

    return result.output, history_diagnostics
