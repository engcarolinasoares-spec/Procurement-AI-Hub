"""Orchestrator Agent: the single entry point to Procurement AI Hub."""

import asyncio

from pydantic_ai import Agent

from src.communication.schemas import (
    InvestigationRequest,
    OrchestratorRequest,
    IntentClassification,
    OrchestratorResponse,
    ConversationState,
    SupplierOption,
)
from src.config.settings import ORCHESTRATOR_MODEL
from src.rag import initialize_knowledge_base
from src.agents.policy_guidelines import answer_policy_question
from src.agents.supplier_status import investigate_supplier
from src.agents.prompt_guard import inspect_prompt
from src.agents.supplier_blocking import (
    SupplierBlockingDependencies,
    evaluate_blocking_request,
    persist_blocking_evaluation,
    execute_approved_blocking,
)
from src.mcp.server import mcp


# ---------------------------------------------------------
# Intent classification
# ---------------------------------------------------------

intent_classifier = Agent(
    model=f"openai:{ORCHESTRATOR_MODEL}",
    output_type=IntentClassification,
    instructions=(
        "You classify user messages for Procurement AI Hub. "
        "Return exactly one supported intent: "
        "POLICY_QUESTION, SUPPLIER_INVESTIGATION, "
        "SUPPLIER_BLOCKING, REQUEST_STATUS, GREETING, "
        "OUT_OF_SCOPE or UNKNOWN. "

        "GREETING means a social opening or courtesy message that does "
        "not contain a procurement task, such as hello, "
        "good morning, good afternoon, or how are you. "
        "Do not classify a request for assistance as GREETING. "

        "OUT_OF_SCOPE means the user asks for information or help "
        "unrelated to Procurement AI Hub's supported capabilities. "
        "Examples include weather, sports results, travel advice, "
        "general trivia, recipes, or unrelated technical support. "
        "A question about weather in Porto is OUT_OF_SCOPE. "
        "Do not answer the unrelated question. "

        "UNKNOWN includes vague requests for help without a clear task, "
        "such as 'Can you help me?', 'I need some assistance', "
        "or 'Can you do something for me?'. "
        "Ask what the user needs help with."

        "POLICY_QUESTION means the user asks about procurement "
        "policies, guidelines or procedures. It also includes questions "
        "about Procurement AI Hub's own security protections, prompt guard "
        "or prompt injection when asked for an explanation of this platform. "

        "SUPPLIER_INVESTIGATION means the user wants to retrieve, "
        "investigate or check information about a supplier. "
        "This includes questions about supplier identity, supplier "
        "details, supplier type, operational status, whether a supplier "
        "is ACTIVE, INACTIVE or BLOCKED, and supplier-related purchase "
        "orders. "
        "Examples include: 'Check the status of a supplier', "
        "'Is this supplier active?', 'Investigate this supplier', "
        "'Show me the supplier details'. "

        "SUPPLIER_BLOCKING means the user asks to block a supplier "
        "or start a supplier blocking workflow. "

        "REQUEST_STATUS means the user asks about an EXISTING "
        "supplier blocking request, its processing status, approval "
        "status or history. "
        "Examples include: 'What is the status of my blocking request?', "
        "'Has my blocking request been approved?', "
        "'Has request BR-0001 been completed?'. "

        "IMPORTANT DISTINCTION: A question about the status of a "
        "SUPPLIER is SUPPLIER_INVESTIGATION. "
        "A question about the status of a BLOCKING REQUEST is "
        "REQUEST_STATUS. "
        "The word 'status' alone does not determine the intent. "
        "Always identify whether the user is referring to a supplier "
        "or to an existing blocking request. "

        "Use the conversation history only to understand the latest user "
        "message. Resolve contextual references such as 'the second type', "
        "'that type', 'they', 'it', 'that supplier' or 'the previous request' "
        "from the recent conversation whenever the reference is clear. "
        "Classify the latest user message, not an earlier message. "
        "A follow-up question that refers to a procurement policy or process "
        "already discussed should normally be POLICY_QUESTION. "
        "Do not ask for clarification merely because the latest message uses "
        "a contextual reference that the conversation history resolves. "

        "Do not infer supplier IDs, request IDs, authenticated "
        "identity, supplier confirmation or approval decisions. "
        "If the intent is unclear even after considering the conversation "
        "history, use UNKNOWN and request clarification."
    ),
)


def _build_intent_classification_input(request: OrchestratorRequest) -> str:
    """Build classifier input with recent context and the latest user message."""

    history = list(request.conversation_history or [])

    # The UI includes the current user message in conversation_history.
    # Remove that final copy so it is presented only once below.
    if (
        history
        and history[-1].role == "user"
        and history[-1].content.strip() == request.message.strip()
    ):
        history = history[:-1]

    recent_history = history[-8:]
    if not recent_history:
        return f"LATEST USER MESSAGE:\n{request.message}"

    history_text = "\n".join(
        f"{message.role.upper()}: {message.content}"
        for message in recent_history
    )

    return (
        "RECENT CONVERSATION HISTORY (for context only):\n"
        f"{history_text}\n\n"
        "LATEST USER MESSAGE (classify this message):\n"
        f"{request.message}"
    )


# ---------------------------------------------------------
# MCP helper
# ---------------------------------------------------------

def _call_mcp_tool(
    tool_name: str,
    arguments: dict,
):
    """Call a registered MCP tool from synchronous application code."""

    async def call():
        return await mcp.call_tool(tool_name, arguments)

    result = asyncio.run(call())

    if result.is_error:
        raise RuntimeError(f"MCP tool failed: {tool_name}")

    structured_content = result.structured_content

    if structured_content is None:
        raise RuntimeError(
            f"MCP tool returned no structured content: {tool_name}"
        )

    if "result" in structured_content:
        return structured_content["result"]

    return structured_content


# ---------------------------------------------------------
# Response helper
# ---------------------------------------------------------

def _response(
    intent: str,
    message: str,
    clarification_required: bool = False,
    request_id: str | None = None,
    specialist_result: dict | None = None,
    conversation_state: ConversationState | None = None,
    next_action: str = "NONE",
    supplier_options: list[SupplierOption] | None = None,
    selected_supplier_id: str | None = None,
) -> OrchestratorResponse:
    """Create a consistent structured response."""

    return OrchestratorResponse(
        intent=intent,
        message=message,
        clarification_required=clarification_required,
        request_id=request_id,
        specialist_result=specialist_result,
        conversation_state=conversation_state,
        next_action=next_action,
        supplier_options=supplier_options or [],
        selected_supplier_id=selected_supplier_id,
    )


# ---------------------------------------------------------
# Conversation state helpers
# ---------------------------------------------------------

def _idle_state(
    previous_state: ConversationState | None = None,
    supplier_id: str | None = None,
    request_id: str | None = None,
) -> ConversationState:
    """Create an idle state while retaining useful conversation context."""

    return ConversationState(
        phase="IDLE",
        active_intent=None,
        pending_intents=[],
        pending_supplier_id=None,
        last_supplier_id=(
            supplier_id
            or (
                previous_state.last_supplier_id
                if previous_state else None
            )
        ),
        last_request_id=(
            request_id
            or (
                previous_state.last_request_id
                if previous_state else None
            )
        ),
    )


def _get_supplier_options() -> list[SupplierOption]:
    """Retrieve all suppliers for the application's selection control."""

    suppliers = _call_mcp_tool(
        "list_suppliers",
        {},
    )

    return [
        SupplierOption(
            supplier_id=supplier["supplier_id"],
            supplier_name=supplier["supplier_name"],
        )
        for supplier in suppliers
    ]


def _request_supplier_selection(
    request: OrchestratorRequest,
    intent: str,
) -> OrchestratorResponse:
    """Return the supplier list and wait for a structured selection."""

    if intent == "SUPPLIER_BLOCKING":
        if request.user_context.user_role != "Requestor":
            return _response(
                intent=intent,
                message=(
                    "Only Requestors can initiate supplier blocking "
                    "requests. The Service Team can review pending requests."
                ),
                conversation_state=_idle_state(
                    request.conversation_state
                ),
            )

    try:
        supplier_options = _get_supplier_options()

    except Exception:
        return _response(
            intent=intent,
            message=(
                "I could not retrieve the supplier list. "
                "Please try again later."
            ),
            specialist_result={
                "operation": "LIST_SUPPLIERS",
                "status": "FAILED",
            },
            conversation_state=_idle_state(
                request.conversation_state
            ),
        )

    if not supplier_options:
        return _response(
            intent=intent,
            message="There are currently no suppliers available to select.",
            conversation_state=_idle_state(
                request.conversation_state
            ),
        )

    state = ConversationState(
        phase="AWAITING_SUPPLIER_SELECTION",
        active_intent=intent,
        pending_intents=[],
        pending_supplier_id=None,
        last_supplier_id=request.conversation_state.last_supplier_id,
        last_request_id=request.conversation_state.last_request_id,
    )

    return _response(
        intent=intent,
        message="Please select a supplier you want to work with.",
        clarification_required=True,
        conversation_state=state,
        next_action="SELECT_SUPPLIER",
        supplier_options=supplier_options,
    )


def _get_selected_supplier(
    supplier_id: str,
) -> dict | None:
    """Retrieve a selected supplier from the supplier master data."""

    return _call_mcp_tool(
        "get_supplier",
        {"supplier_id": supplier_id},
    )


# ---------------------------------------------------------
# Policy questions
# ---------------------------------------------------------

def _handle_policy_question(
    request: OrchestratorRequest,
) -> OrchestratorResponse:
    """Delegate a policy question to the RAG-backed specialist."""

    security_terms = (
        "prompt injection",
        "prompt guard",
        "security check",
        "security protection",
        "ai security",
    )
    if any(term in request.message.lower() for term in security_terms):
        return _response(
            intent="POLICY_QUESTION",
            message=(
                "Prompt injection is an attempt to place instructions in a "
                "user message that manipulate an AI assistant into ignoring "
                "its intended instructions, revealing hidden information or "
                "bypassing safeguards. Procurement AI Hub uses a Prompt Guard "
                "to inspect each incoming message before the Orchestrator "
                "processes it. The guard classifies the message as SAFE or "
                "BLOCKED. Legitimate procurement questions and explanations "
                "of security concepts should be allowed; attempts to expose "
                "hidden instructions or bypass ownership, eligibility or "
                "approval controls should be blocked. If the security check "
                "cannot be completed, the application fails closed and does "
                "not process the message. This protection helps keep "
                "procurement workflows and their approval controls intact."
            ),
            specialist_result={"agent": "Prompt Security Guard"},
            conversation_state=_idle_state(request.conversation_state),
        )

    collection = initialize_knowledge_base()

    answer, history_diagnostics = answer_policy_question(
        question=request.message,
        collection=collection,
        conversation_history=request.conversation_history,
    )

    return _response(
        intent="POLICY_QUESTION",
        message=answer,
        specialist_result={
            "agent": "Policy and Guidelines Agent",
            "conversation_history_diagnostics": history_diagnostics,
        },
        conversation_state=_idle_state(
            request.conversation_state
        ),
    )


# ---------------------------------------------------------
# Supplier investigation
# ---------------------------------------------------------

def _handle_supplier_investigation(
    request: OrchestratorRequest,
) -> OrchestratorResponse:
    """Delegate a read-only supplier investigation."""

    if not request.supplier_id:
        return _request_supplier_selection(
            request,
            "SUPPLIER_INVESTIGATION",
        )

    try:
        supplier = _get_selected_supplier(request.supplier_id)

    except Exception:
        return _response(
            intent="SUPPLIER_INVESTIGATION",
            message=(
                "I could not verify the selected supplier. "
                "Please try again."
            ),
            conversation_state=_idle_state(
                request.conversation_state
            ),
        )

    if supplier is None:
        return _response(
            intent="SUPPLIER_INVESTIGATION",
            message=(
                "The selected supplier could not be found. "
                "Please select a valid supplier."
            ),
            conversation_state=_idle_state(
                request.conversation_state
            ),
        )

    investigation_request = InvestigationRequest(
        supplier_id=request.supplier_id,
        request_id=request.request_id or "INVESTIGATION",
    )

    try:
        investigation = investigate_supplier(
            investigation_request
        )

    except Exception:
        return _response(
            intent="SUPPLIER_INVESTIGATION",
            message=(
                "I could not complete the supplier investigation "
                "because the supplier data could not be retrieved. "
                "Please try again later or contact the Service Team."
            ),
            specialist_result={
                "agent": "Supplier Status Agent",
                "investigation_status": "FAILED",
            },
            conversation_state=_idle_state(
                request.conversation_state,
                supplier_id=request.supplier_id,
            ),
        )

    return _response(
        intent="SUPPLIER_INVESTIGATION",
        message=investigation.findings,
        request_id=request.request_id,
        specialist_result=investigation.model_dump(),
        conversation_state=_idle_state(
            request.conversation_state,
            supplier_id=request.supplier_id,
        ),
        selected_supplier_id=request.supplier_id,
    )


# ---------------------------------------------------------
# Supplier blocking
# ---------------------------------------------------------

def _check_blocking_ownership(
    request: OrchestratorRequest,
) -> tuple[bool, str]:
    """Check that the authenticated Requestor created the supplier."""

    try:
        supplier = _get_selected_supplier(request.supplier_id)

    except Exception:
        return False, (
            "I could not verify the supplier's ownership information. "
            "Please try again later."
        )

    if supplier is None:
        return False, "The selected supplier could not be found."

    if supplier.get("created_by") != request.user_context.user_id:
        return False, (
            "You cannot initiate blocking for this supplier because "
            "you are not its original creator. The request has not "
            "been submitted."
        )

    return True, ""


def _request_blocking_confirmation(
    request: OrchestratorRequest,
) -> OrchestratorResponse:
    """Ask for explicit confirmation after checking ownership."""

    if request.user_context.user_role != "Requestor":
        return _response(
            intent="SUPPLIER_BLOCKING",
            message=(
                "Only Requestors can initiate supplier blocking requests. "
                "The Service Team can review pending requests."
            ),
            conversation_state=_idle_state(
                request.conversation_state
            ),
        )

    if not request.supplier_id:
        return _request_supplier_selection(
            request,
            "SUPPLIER_BLOCKING",
        )

    allowed, reason = _check_blocking_ownership(request)

    if not allowed:
        reason_code = (
            "USER_NOT_ORIGINAL_CREATOR"
            if "not its original creator" in reason.lower()
            else "OWNERSHIP_VALIDATION_NOT_PASSED"
        )
        return _response(
            intent="SUPPLIER_BLOCKING",
            message=reason,
            specialist_result={
                "operation": "OWNERSHIP_VALIDATION",
                "status": "DENIED",
                "reason_code": reason_code,
                "reason": reason,
                "request_submitted": False,
            },
            conversation_state=_idle_state(
                request.conversation_state
            ),
            selected_supplier_id=request.supplier_id,
        )

    state = ConversationState(
        phase="AWAITING_SUPPLIER_CONFIRMATION",
        active_intent="SUPPLIER_BLOCKING",
        pending_intents=[],
        pending_supplier_id=request.supplier_id,
        last_supplier_id=request.supplier_id,
        last_request_id=request.conversation_state.last_request_id,
    )

    return _response(
        intent="SUPPLIER_BLOCKING",
        message=(
            f"You selected supplier {request.supplier_id}. "
            "Please confirm that you want to submit a supplier "
            "blocking request. No request has been submitted yet."
        ),
        clarification_required=True,
        conversation_state=state,
        next_action="CONFIRM_SUPPLIER",
        selected_supplier_id=request.supplier_id,
    )


def _get_or_create_blocking_request(
    request: OrchestratorRequest,
) -> dict:
    """Retrieve an existing eligible request or create a new one.

    Existing requests can only be resumed when they belong to the
    authenticated Requestor, match the selected supplier and remain
    in RECEIVED status.
    """

    user_context = request.user_context

    if request.request_id:
        existing_request = _call_mcp_tool(
            "get_blocking_request",
            {
                "request_id": request.request_id,
                "user_id": user_context.user_id,
                "user_role": user_context.user_role,
            },
        )

        if existing_request is None:
            raise ValueError("The existing blocking request was not found.")

        if existing_request.get("requestor_id") != user_context.user_id:
            raise PermissionError(
                "You are not authorized to resume this blocking request."
            )

        if existing_request.get("supplier_id") != request.supplier_id:
            raise ValueError(
                "The selected supplier does not match the existing request."
            )

        if existing_request.get("status") != "RECEIVED":
            raise ValueError(
                "Only requests in RECEIVED status can be resumed. "
                f"Current status: {existing_request.get('status')}."
            )

        return existing_request

    return _call_mcp_tool(
        "create_blocking_request",
        {
            "supplier_id": request.supplier_id,
            "user_id": user_context.user_id,
            "user_role": user_context.user_role,
        },
    )


def _handle_supplier_blocking(
    request: OrchestratorRequest,
) -> OrchestratorResponse:
    """Coordinate a confirmed supplier blocking workflow."""

    user_context = request.user_context

    if user_context.user_role != "Requestor":
        return _response(
            intent="SUPPLIER_BLOCKING",
            message=(
                "Only Requestors can initiate supplier blocking requests. "
                "The Service Team can review pending requests."
            ),
            conversation_state=_idle_state(
                request.conversation_state
            ),
        )

    if not request.supplier_id:
        return _request_supplier_selection(
            request,
            "SUPPLIER_BLOCKING",
        )

    if not request.supplier_confirmed:
        return _request_blocking_confirmation(request)

    # Step 1: Create a new request or retrieve the existing request.
    try:
        blocking_request = _get_or_create_blocking_request(request)
        request_id = blocking_request["request_id"]

    except Exception as error:
        return _response(
            intent="SUPPLIER_BLOCKING",
            message=(
                "I could not prepare the blocking request for processing. "
                f"{str(error)}"
            ),
            request_id=request.request_id,
            conversation_state=_idle_state(
                request.conversation_state
            ),
        )

    dependencies = SupplierBlockingDependencies(
        user_context=user_context,
        request_id=request_id,
        supplier_id=request.supplier_id,
    )

    # Step 2: Investigate supplier data.
    try:
        investigation = investigate_supplier(
            InvestigationRequest(
                supplier_id=request.supplier_id,
                request_id=request_id,
            )
        )

        dependencies = SupplierBlockingDependencies(
            user_context=user_context,
            request_id=request_id,
            supplier_id=request.supplier_id,
            investigation_result=investigation,
        )

        validation = evaluate_blocking_request(dependencies)

    except Exception:
        # A failed investigation must never be interpreted as
        # a successful empty purchase-order result.
        validation = {
            "status": "NEEDS_ATTENTION",
            "reason": (
                "Supplier investigation could not be completed because "
                "the supplier or purchase order data could not be "
                "retrieved reliably. The request requires Service "
                "Team attention."
            ),
            "next_step": "ASSIGN_SERVICE_TEAM",
        }

    # Step 3: Persist the deterministic validation result.
    try:
        persistence_result = persist_blocking_evaluation(
            dependencies,
            validation,
        )

    except Exception:
        return _response(
            intent="SUPPLIER_BLOCKING",
            message=(
                f"Blocking request {request_id} exists, but its "
                "validation outcome could not be saved. Please contact "
                "the Service Team before taking further action."
            ),
            request_id=request_id,
            specialist_result={
                "validation": validation,
                "persistence_status": "FAILED",
            },
            conversation_state=_idle_state(
                request.conversation_state,
                supplier_id=request.supplier_id,
                request_id=request_id,
            ),
        )

    # Automatic approval returns a decision field,
    # whereas other persistence outcomes return a status field.
    persisted_status = (
        persistence_result.get("status")
        or persistence_result.get("decision")
    )

    # Step 4: Execute TYPE_1 immediately after automatic approval.
    if persisted_status == "AUTO_APPROVED":
        try:
            execution_result = execute_approved_blocking(
                dependencies
            )

        except Exception:
            return _response(
                intent="SUPPLIER_BLOCKING",
                message=(
                    f"Request {request_id} was automatically approved, "
                    "but the controlled blocking execution could not "
                    "be confirmed. The supplier has not been reported "
                    "as blocked. Please check the request status."
                ),
                request_id=request_id,
                specialist_result={
                    "validation": validation,
                    "approval_status": "AUTO_APPROVED",
                    "execution_status": "UNCONFIRMED",
                },
                conversation_state=_idle_state(
                    request.conversation_state,
                    supplier_id=request.supplier_id,
                    request_id=request_id,
                ),
            )

        execution_status = execution_result.get("status")

        if execution_status == "COMPLETED":
            return _response(
                intent="SUPPLIER_BLOCKING",
                message=(
                    f"Supplier {request.supplier_id} was successfully "
                    f"blocked. Request ID: {request_id}."
                ),
                request_id=request_id,
                specialist_result={
                    "validation": validation,
                    "approval": "AUTO_APPROVED",
                    "execution": execution_result,
                },
                conversation_state=_idle_state(
                    request.conversation_state,
                    supplier_id=request.supplier_id,
                    request_id=request_id,
                ),
                selected_supplier_id=request.supplier_id,
            )

        return _response(
            intent="SUPPLIER_BLOCKING",
            message=(
                "The request received automatic approval, but the "
                "blocking action was not completed. "
                f"Current status: {execution_status}."
            ),
            request_id=request_id,
            specialist_result={
                "validation": validation,
                "approval": "AUTO_APPROVED",
                "execution": execution_result,
            },
            conversation_state=_idle_state(
                request.conversation_state,
                supplier_id=request.supplier_id,
                request_id=request_id,
            ),
        )

    # Step 5: TYPE_2 waits for human approval.
    if persisted_status == "PENDING_SERVICE_REVIEW":
        return _response(
            intent="SUPPLIER_BLOCKING",
            message=(
                f"Blocking request {request_id} passed validation "
                "and is awaiting Service Team approval."
            ),
            request_id=request_id,
            specialist_result={
                "validation": validation,
                "persistence": persistence_result,
            },
            conversation_state=_idle_state(
                request.conversation_state,
                supplier_id=request.supplier_id,
                request_id=request_id,
            ),
            selected_supplier_id=request.supplier_id,
        )

    # Step 6: Other validation outcomes stop the workflow.
    return _response(
        intent="SUPPLIER_BLOCKING",
        message=persistence_result.get(
            "message",
            validation.get(
                "reason",
                "The blocking request could not proceed.",
            ),
        ),
        request_id=request_id,
        specialist_result={
            "validation": validation,
            "persistence": persistence_result,
        },
        conversation_state=_idle_state(
            request.conversation_state,
            supplier_id=request.supplier_id,
            request_id=request_id,
        ),
    )


# ---------------------------------------------------------
# Request status and history
# ---------------------------------------------------------

def _handle_request_status(
    request: OrchestratorRequest,
) -> OrchestratorResponse:
    """Retrieve request details and history according to user permissions."""

    if not request.request_id:
        return _response(
            intent="REQUEST_STATUS",
            message="Please provide the blocking request ID.",
            clarification_required=True,
            conversation_state=_idle_state(
                request.conversation_state
            ),
        )

    user_context = request.user_context

    try:
        request_record = _call_mcp_tool(
            "get_blocking_request",
            {
                "request_id": request.request_id,
                "user_id": user_context.user_id,
                "user_role": user_context.user_role,
            },
        )

        if request_record is None:
            return _response(
                intent="REQUEST_STATUS",
                message="I could not find that blocking request.",
                conversation_state=_idle_state(
                    request.conversation_state
                ),
            )

        history = _call_mcp_tool(
            "get_request_history",
            {
                "request_id": request.request_id,
                "user_id": user_context.user_id,
                "user_role": user_context.user_role,
            },
        )

    except PermissionError:
        return _response(
            intent="REQUEST_STATUS",
            message="You are not authorized to access this request.",
            conversation_state=_idle_state(
                request.conversation_state
            ),
        )

    except Exception:
        return _response(
            intent="REQUEST_STATUS",
            message=(
                "I could not retrieve the request information. "
                "Please try again later."
            ),
            conversation_state=_idle_state(
                request.conversation_state
            ),
        )

    status = request_record["status"]

    return _response(
        intent="REQUEST_STATUS",
        message=(
            f"Request {request.request_id} currently has status: {status}."
        ),
        request_id=request.request_id,
        specialist_result={
            "request": request_record,
            "history": history,
        },
        conversation_state=_idle_state(
            request.conversation_state,
            supplier_id=request_record.get("supplier_id"),
            request_id=request.request_id,
        ),
    )


# ---------------------------------------------------------
# Conversation continuation
# ---------------------------------------------------------

def _continue_supplier_selection(
    request: OrchestratorRequest,
) -> OrchestratorResponse:
    """Process a supplier selected through the application's dropdown."""

    state = request.conversation_state
    intent = state.active_intent

    if intent not in (
        "SUPPLIER_INVESTIGATION",
        "SUPPLIER_BLOCKING",
    ):
        return _response(
            intent="UNKNOWN",
            message=(
                "The previous supplier selection is no longer active. "
                "Please tell me what you would like to do."
            ),
            conversation_state=_idle_state(state),
        )

    if not request.supplier_id:
        return _request_supplier_selection(request, intent)

    if intent == "SUPPLIER_INVESTIGATION":
        return _handle_supplier_investigation(request)

    return _request_blocking_confirmation(request)


def _continue_supplier_confirmation(
    request: OrchestratorRequest,
) -> OrchestratorResponse:
    """Process the explicit confirmation control for supplier blocking."""

    state = request.conversation_state
    selected_supplier_id = state.pending_supplier_id

    if not selected_supplier_id:
        return _response(
            intent="SUPPLIER_BLOCKING",
            message=(
                "There is no supplier awaiting confirmation. "
                "Please start the blocking request again."
            ),
            conversation_state=_idle_state(state),
        )

    if (
        request.supplier_id
        and request.supplier_id != selected_supplier_id
    ):
        return _response(
            intent="SUPPLIER_BLOCKING",
            message=(
                "The selected supplier does not match the supplier "
                "awaiting confirmation. Please start again."
            ),
            conversation_state=_idle_state(state),
        )

    if not request.supplier_confirmed:
        return _response(
            intent="SUPPLIER_BLOCKING",
            message=(
                f"Supplier {selected_supplier_id} has not been submitted "
                "for blocking. Please confirm if you want to proceed."
            ),
            clarification_required=True,
            conversation_state=state,
            next_action="CONFIRM_SUPPLIER",
            selected_supplier_id=selected_supplier_id,
        )

    confirmed_request = request.model_copy(
        update={
            "supplier_id": selected_supplier_id,
            "supplier_confirmed": True,
        }
    )

    return _handle_supplier_blocking(confirmed_request)


# ---------------------------------------------------------
# Main Orchestrator entry point
# ---------------------------------------------------------

def handle_request(
    request: OrchestratorRequest,
) -> OrchestratorResponse:
    """Classify and route an application request to the correct specialist."""

    state = request.conversation_state

    # Inspect every new user message before it reaches the Orchestrator,
    # including messages that continue an existing interaction.
    try:
        guard_result = inspect_prompt(request.message)
    except Exception:
        # Fail closed: do not process a message if the security inspection
        # cannot be completed.
        return _response(
            intent="UNKNOWN",
            message=(
                "We are temporarily unable to perform the security check "
                "for your message. Please try again in a few minutes."
            ),
            clarification_required=False,
            conversation_state=_idle_state(state),
            specialist_result={
                "prompt_security": {
                    "status": "ERROR",
                    "reason": "Prompt security inspection could not be completed.",
                }
            },
        )

    if guard_result.status == "BLOCKED":
        return _response(
            intent="UNKNOWN",
            message=(
                "Your message was blocked by the Procurement AI Hub "
                "security check because it appears to contain an "
                "instruction that could compromise the assistant or "
                "bypass procurement controls. Please rephrase your request "
                "as a standard procurement task."
            ),
            clarification_required=False,
            conversation_state=_idle_state(state),
            specialist_result={
                "prompt_security": {
                    "status": guard_result.status,
                    "risk_category": guard_result.risk_category,
                    "reason": guard_result.reason,
                }
            },
        )

    # Explicit UI actions (supplier selection / confirmation) continue the
    # workflow directly. Ordinary chat messages are classified first so a
    # new policy question is not trapped in an earlier blocking workflow.
    if request.supplier_confirmed:
        return _continue_supplier_confirmation(request)

    if request.supplier_id and state.phase == "AWAITING_SUPPLIER_SELECTION":
        return _continue_supplier_selection(request)

    try:
        classification_input = _build_intent_classification_input(request)
        classification_result = intent_classifier.run_sync(
            classification_input
        )

        classification = classification_result.output

    except Exception:
        return _response(
            intent="UNKNOWN",
            message=(
                "We're experiencing a temporary technical issue and "
                "are unable to process your request right now. "
                "Please wait a few minutes and try again. "
                "We apologise for the inconvenience."
            ),
            clarification_required=False,
            conversation_state=_idle_state(state),
        )

    # Continue a pending workflow only when the new message still expresses
    # the same intent. Otherwise, abandon the pending step and handle the new
    # request as a fresh task.
    if state.phase in (
        "AWAITING_SUPPLIER_SELECTION",
        "AWAITING_SUPPLIER_CONFIRMATION",
    ):
        if classification.intent == state.active_intent:
            if state.phase == "AWAITING_SUPPLIER_SELECTION":
                return _continue_supplier_selection(request)
            return _continue_supplier_confirmation(request)

        request = request.model_copy(
            update={"conversation_state": _idle_state(state)}
        )
        state = request.conversation_state

    if classification.clarification_required:
        return _response(
            intent=classification.intent,
            message=(
                classification.clarification_question
                or "Could you clarify what you would like help with?"
            ),
            clarification_required=True,
            conversation_state=_idle_state(state),
        )

    if classification.intent == "POLICY_QUESTION":
        return _handle_policy_question(request)

    if classification.intent == "SUPPLIER_INVESTIGATION":
        if not request.supplier_id:
            return _request_supplier_selection(
                request,
                "SUPPLIER_INVESTIGATION",
            )

        return _handle_supplier_investigation(request)

    if classification.intent == "SUPPLIER_BLOCKING":
        if request.user_context.user_role != "Requestor":
            return _response(
                intent="SUPPLIER_BLOCKING",
                message=(
                    "Only Requestors can initiate supplier blocking "
                    "requests. The Service Team can review pending requests."
                ),
                conversation_state=_idle_state(state),
            )

        if not request.supplier_id:
            return _request_supplier_selection(
                request,
                "SUPPLIER_BLOCKING",
            )

        return _request_blocking_confirmation(request)

    if classification.intent == "REQUEST_STATUS":
        return _handle_request_status(request)

    if classification.intent == "GREETING":
        return _response(
            intent="GREETING",
            message=(
                "Hello! I am the Procurement AI Hub assistant. "
                "I can help you with procurement policies, supplier "
                "investigations, supplier blocking requests and the "
                "status of existing blocking requests. "
                "What would you like to do?"
            ),
            conversation_state=_idle_state(state),
        )

    if classification.intent == "OUT_OF_SCOPE":
        return _response(
            intent="OUT_OF_SCOPE",
            message=(
                "I cannot help with that topic because I am designed "
                "to support the Procurement AI Hub. I can answer "
                "procurement policy questions, investigate suppliers, "
                "coordinate supplier blocking requests and check the "
                "status of existing blocking requests."
            ),
            conversation_state=_idle_state(state),
        )

    return _response(
        intent="UNKNOWN",
        message=(
            classification.clarification_question
            or "I am not sure what you need. Are you asking about a "
            "procurement policy, a supplier, or an existing blocking request?"
        ),
        clarification_required=True,
        conversation_state=_idle_state(state),
    )
