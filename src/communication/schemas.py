"""Pydantic schemas for communication between project components."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


# ---------------------------------------------------------
# Authenticated user
# ---------------------------------------------------------

class UserContext(BaseModel):
    """Identity and role established by the application login."""

    model_config = ConfigDict(frozen=True)

    user_id: str = Field(min_length=1)
    user_role: Literal["Requestor", "Service Team"]


# ---------------------------------------------------------
# Supplier investigation
# ---------------------------------------------------------

class InvestigationRequest(BaseModel):
    """Information required to investigate a supplier."""

    supplier_id: str
    request_id: str


class InvestigationResult(BaseModel):
    """Structured findings returned by the Supplier Status Agent."""

    supplier_id: str
    request_id: str
    supplier_found: bool
    supplier_data: dict | None = None
    supplier_data_valid: bool
    data_issues: list[str] = Field(default_factory=list)
    purchase_orders: list[dict] = Field(default_factory=list)
    investigation_status: str
    findings: str


# ---------------------------------------------------------
# Conversation
# ---------------------------------------------------------

ConversationRole = Literal["user", "assistant"]

OrchestratorIntent = Literal[
    "POLICY_QUESTION",
    "SUPPLIER_INVESTIGATION",
    "SUPPLIER_BLOCKING",
    "REQUEST_STATUS",
    "GREETING",
    "OUT_OF_SCOPE",
    "UNKNOWN",
]

ConversationPhase = Literal[
    "IDLE",
    "AWAITING_SUPPLIER_SELECTION",
    "AWAITING_SUPPLIER_CONFIRMATION",
    "PROCESSING",
]

ConversationAction = Literal[
    "NONE",
    "SELECT_SUPPLIER",
    "CONFIRM_SUPPLIER",
]


class ConversationMessage(BaseModel):
    """One message retained in the active conversation."""

    role: ConversationRole
    content: str = Field(min_length=1)


class ConversationState(BaseModel):
    """Track the current interaction independently of chat history."""

    phase: ConversationPhase = "IDLE"

    active_intent: OrchestratorIntent | None = None

    pending_intents: list[OrchestratorIntent] = Field(
        default_factory=list
    )

    pending_supplier_id: str | None = None

    last_supplier_id: str | None = None

    last_request_id: str | None = None


class SupplierOption(BaseModel):
    """Supplier information displayed in the chat dropdown."""

    supplier_id: str
    supplier_name: str


# ---------------------------------------------------------
# Orchestrator communication
# ---------------------------------------------------------

class OrchestratorRequest(BaseModel):
    """Input received by the Orchestrator from the application."""

    user_context: UserContext

    message: str = Field(min_length=1)

    supplier_id: str | None = None

    supplier_confirmed: bool = False

    request_id: str | None = None

    conversation_state: ConversationState = Field(
        default_factory=ConversationState
    )

    conversation_history: list[ConversationMessage] = Field(
        default_factory=list
    )


class IntentClassification(BaseModel):
    """Intent classification for one user message."""

    intent: OrchestratorIntent

    additional_intents: list[OrchestratorIntent] = Field(
        default_factory=list
    )

    clarification_required: bool = False

    clarification_question: str | None = None


class OrchestratorResponse(BaseModel):
    """Structured response returned by the Orchestrator."""

    intent: OrchestratorIntent

    message: str

    clarification_required: bool = False

    request_id: str | None = None

    specialist_result: dict | None = None

    conversation_state: ConversationState | None = None

    next_action: ConversationAction = "NONE"

    supplier_options: list[SupplierOption] = Field(
        default_factory=list
    )

    selected_supplier_id: str | None = None
