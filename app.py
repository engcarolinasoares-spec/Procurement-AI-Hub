"""Streamlit interface for Procurement AI Hub."""

import streamlit as st

from src.communication.schemas import (
    ConversationMessage,
    ConversationState,
    OrchestratorRequest,
    UserContext,
)
from src.config.settings import DATA_DIR
from src.data.excel_reader import ExcelReader
from src.agents.orchestrator import handle_request, _call_mcp_tool
from src.mcp.tools.blocking_tools import record_approval_decision


# ---------------------------------------------------------
# Configuration
# ---------------------------------------------------------

PROJECT_TITLE = "Procurement AI Hub"
PROJECT_SUBTITLE = "Multi-Agent Procurement Management Platform"

USERS_FILENAME = "users.xlsx"
USER_COLUMNS = ["user_id", "display_name", "role", "is_active"]

REQUESTOR_PAGES = ["Procurement Assistant", "My Requests"]
SERVICE_TEAM_PAGES = ["Blocking Requests"]


# ---------------------------------------------------------
# Data access
# ---------------------------------------------------------

def normalize_role(role: str) -> str:
    """Convert Excel role values into the application's canonical format."""

    normalized_role = role.strip().upper().replace("_", " ")

    role_mapping = {
        "REQUESTOR": "Requestor",
        "SERVICE TEAM": "Service Team",
    }

    if normalized_role not in role_mapping:
        raise ValueError(f"Unsupported user role in users.xlsx: {role!r}")

    return role_mapping[normalized_role]


def load_active_users() -> list[dict]:
    """Load active users from the users workbook."""

    reader = ExcelReader(DATA_DIR)
    users = reader.read(USERS_FILENAME, USER_COLUMNS)

    return [user for user in users if user["is_active"] is True]


# ---------------------------------------------------------
# Session management
# ---------------------------------------------------------

def initialize_session_state() -> None:
    """Initialize the application session."""

    defaults = {
        "user_context": None,
        "display_name": None,
        "navigation_selection": "Procurement Assistant",
        "chat_history": [],
        "conversation_state": ConversationState(),
        "service_team_flash": None,
    }

    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


def reset_conversation() -> None:
    """Clear chat history and Orchestrator conversation state."""

    st.session_state.chat_history = []
    st.session_state.conversation_state = ConversationState()


def login(user: dict) -> None:
    """Create the application identity for the selected user."""

    user_role = normalize_role(user["role"])

    st.session_state.user_context = UserContext(
        user_id=user["user_id"],
        user_role=user_role,
    )

    st.session_state.display_name = user["display_name"]

    if user_role == "Requestor":
        st.session_state.navigation_selection = "Procurement Assistant"
    else:
        st.session_state.navigation_selection = "Blocking Requests"

    reset_conversation()


def logout() -> None:
    """End the current simulated login session."""

    st.session_state.user_context = None
    st.session_state.display_name = None

    reset_conversation()

    st.session_state.navigation_selection = "Procurement Assistant"

    st.rerun()


# ---------------------------------------------------------
# Login page
# ---------------------------------------------------------

def display_login_page() -> None:
    """Display the simulated login screen."""

    st.title(PROJECT_TITLE)
    st.caption(PROJECT_SUBTITLE)
    st.divider()

    st.subheader("Welcome")
    st.write("Select your user profile to access the Procurement AI Hub.")

    try:
        users = load_active_users()
    except (FileNotFoundError, ValueError) as error:
        st.error(f"Unable to load user records: {error}")
        st.stop()

    if not users:
        st.warning("No active users were found in users.xlsx.")
        st.stop()

    selected_user = st.selectbox(
        "Select your user",
        options=users,
        format_func=lambda user: (
            f"{user['display_name']} — {normalize_role(user['role'])}"
        ),
    )

    if st.button("Log in", type="primary", use_container_width=True):
        try:
            login(selected_user)
            st.rerun()
        except ValueError as error:
            st.error(str(error))


# ---------------------------------------------------------
# Sidebar navigation
# ---------------------------------------------------------

def display_sidebar(user: UserContext) -> str:
    """Display user information and role-specific navigation."""

    with st.sidebar:
        st.title("Procurement AI Hub")
        st.caption(PROJECT_SUBTITLE)
        st.divider()

        st.write("**Logged in as**")
        st.write(st.session_state.display_name)

        st.write("**Role**")
        st.write(user.user_role)

        st.caption(f"User ID: {user.user_id}")
        st.divider()

        available_pages = (
            REQUESTOR_PAGES
            if user.user_role == "Requestor"
            else SERVICE_TEAM_PAGES
        )

        st.subheader("Navigation")

        selected_page = st.radio(
            "Select a page",
            options=available_pages,
            key="navigation_selection",
            label_visibility="collapsed",
        )

        st.divider()

        st.button(
            "Log out",
            use_container_width=True,
            on_click=logout,
        )

    return selected_page


# ---------------------------------------------------------
# Page header
# ---------------------------------------------------------

def display_page_header(page_title: str) -> None:
    """Display the platform title and current page."""

    st.title(PROJECT_TITLE)
    st.caption(PROJECT_SUBTITLE)
    st.subheader(page_title)


# ---------------------------------------------------------
# Chat and Orchestrator communication
# ---------------------------------------------------------

def _append_orchestrator_response(response) -> None:
    """Save an Orchestrator response and its interactive actions."""

    st.session_state.chat_history.append(
        {
            "role": "assistant",
            "content": response.message,
            "supplier_options": [
                option.model_dump()
                for option in response.supplier_options
            ],
            "next_action": response.next_action,
            "selected_supplier_id": response.selected_supplier_id,
            "intent": response.intent,
            "specialist_result": response.specialist_result,
            "conversation_state": (
                response.conversation_state.model_dump()
                if response.conversation_state is not None
                else st.session_state.conversation_state.model_dump()
            ),
        }
    )

    if response.conversation_state is not None:
        st.session_state.conversation_state = response.conversation_state


def _send_orchestrator_turn(
    user: UserContext,
    message: str,
    *,
    supplier_id: str | None = None,
    supplier_confirmed: bool = False,
    conversation_state: ConversationState | None = None,
) -> None:
    """Send a user turn or explicit UI action to the Orchestrator."""

    # A fresh text message supersedes any old interactive controls in the
    # transcript. Explicit supplier-selection/confirmation callbacks retain
    # their own action and are not treated as fresh chat messages.
    if supplier_id is None and not supplier_confirmed:
        for entry in st.session_state.chat_history:
            if entry.get("role") == "assistant" and entry.get("next_action") in {
                "SELECT_SUPPLIER",
                "CONFIRM_SUPPLIER",
            }:
                entry["next_action"] = "NONE"

    st.session_state.chat_history.append(
        {
            "role": "user",
            "content": message,
        }
    )

    conversation_history = [
        ConversationMessage(
            role=entry["role"],
            content=entry["content"],
        )
        for entry in st.session_state.chat_history
        if entry["role"] in {"user", "assistant"} and entry.get("content")
    ]

    orchestrator_request = OrchestratorRequest(
        user_context=user,
        message=message,
        supplier_id=supplier_id,
        supplier_confirmed=supplier_confirmed,
        conversation_state=(
            conversation_state or st.session_state.conversation_state
        ),
        conversation_history=conversation_history,
    )

    try:
        response = handle_request(orchestrator_request)
        _append_orchestrator_response(response)
    except Exception as error:
        st.session_state.chat_history.append(
            {
                "role": "assistant",
                "content": (
                    "I could not process your message because an "
                    "application error occurred. Please try again."
                ),
                "error": str(error),
            }
        )


def submit_chat_message(user: UserContext, message: str) -> None:
    """Send a normal chat message to the Orchestrator."""

    _send_orchestrator_turn(user, message)


def submit_supplier_selection(
    user: UserContext,
    assistant_entry: dict,
    supplier_id: str,
) -> None:
    """Send the supplier selected in the chat to the Orchestrator."""

    assistant_entry["next_action"] = "NONE"
    state = ConversationState.model_validate(
        assistant_entry["conversation_state"]
    )

    _send_orchestrator_turn(
        user,
        f"I selected supplier {supplier_id}.",
        supplier_id=supplier_id,
        conversation_state=state,
    )


def confirm_supplier_blocking(
    user: UserContext,
    assistant_entry: dict,
) -> None:
    """Send an explicit UI confirmation for supplier blocking."""

    supplier_id = assistant_entry.get("selected_supplier_id")
    if not supplier_id:
        st.error("No supplier is available to confirm.")
        return

    assistant_entry["next_action"] = "NONE"
    state = ConversationState.model_validate(
        assistant_entry["conversation_state"]
    )

    _send_orchestrator_turn(
        user,
        "I confirm that I want to submit the supplier blocking request.",
        supplier_id=supplier_id,
        supplier_confirmed=True,
        conversation_state=state,
    )


def display_chat_history(user: UserContext) -> None:
    """Display messages and render Orchestrator-requested UI actions."""

    for index, entry in enumerate(st.session_state.chat_history):
        with st.chat_message(entry["role"]):
            st.write(entry["content"])

            if entry.get("error"):
                with st.expander("View technical error"):
                    st.code(entry["error"])

            if entry.get("specialist_result"):
                with st.expander("View technical result details"):
                    st.json(entry["specialist_result"])

            if (
                entry["role"] == "assistant"
                and entry.get("next_action") == "SELECT_SUPPLIER"
                and entry.get("supplier_options")
            ):
                supplier_options = entry["supplier_options"]
                selected_supplier = st.selectbox(
                    "Select a supplier",
                    options=supplier_options,
                    format_func=lambda option: (
                        f"{option['supplier_name']} ({option['supplier_id']})"
                    ),
                    key=f"supplier_selection_{index}",
                )

                if st.button(
                    "Continue with selected supplier",
                    type="primary",
                    key=f"submit_supplier_selection_{index}",
                ):
                    with st.spinner("Sending your selection to the Orchestrator..."):
                        submit_supplier_selection(
                            user,
                            entry,
                            selected_supplier["supplier_id"],
                        )
                    st.rerun()

            if (
                entry["role"] == "assistant"
                and entry.get("next_action") == "CONFIRM_SUPPLIER"
                and entry.get("selected_supplier_id")
            ):
                st.warning(
                    "Please review the supplier selected above. "
                    "Confirm only if you want to proceed with the blocking request."
                )

                if st.button(
                    "Confirm supplier blocking request",
                    type="primary",
                    key=f"confirm_supplier_blocking_{index}",
                ):
                    with st.spinner("Sending your confirmation to the Orchestrator..."):
                        confirm_supplier_blocking(user, entry)
                    st.rerun()


def display_procurement_assistant(user: UserContext) -> None:
    """Display the conversational interface connected to the Orchestrator."""

    display_page_header("Procurement Assistant")

    st.write(
        "Welcome to the Procurement AI Hub assistant. "
        "You can ask procurement policy questions, investigate suppliers, "
        "or request supplier blocking."
    )

    st.caption(
        "Your conversation remains available while you navigate "
        "the application. It is cleared when you log out."
    )

    st.divider()

    display_chat_history(user)

    message = st.chat_input(
        "Ask the Procurement AI Hub a question..."
    )

    if message:
        with st.spinner("The Orchestrator is processing your message..."):
            submit_chat_message(user, message)

        st.rerun()


# ---------------------------------------------------------
# Requestor pages
# ---------------------------------------------------------

def _get_request_flow(
    request: dict,
    history: list[dict],
) -> tuple[list[dict], str | None]:
    """Translate persisted blocking status and audit events into UI steps."""

    status = request.get("status", "UNKNOWN")
    event_types = {
        event.get("event_type")
        for event in history
    }

    submitted = {"label": "Blocking requested", "state": "complete"}

    if status == "DENIED":
        return (
            [
                submitted,
                {"label": "Blocking auto declined", "state": "final"},
            ],
            None,
        )

    if status == "REJECTED" or "SERVICE_TEAM_REJECTED" in event_types:
        return (
            [
                submitted,
                {"label": "Rejected by Service Team", "state": "final"},
            ],
            None,
        )

    if status == "NEEDS_ATTENTION":
        return (
            [
                submitted,
                {"label": "Needs attention", "state": "current"},
            ],
            "The request requires Service Team attention.",
        )

    if status == "ALREADY_BLOCKED":
        return (
            [
                submitted,
                {"label": "Supplier already blocked", "state": "final"},
            ],
            None,
        )

    if "SERVICE_TEAM_APPROVED" in event_types:
        execution_completed = (
            status == "COMPLETED"
            and "SUPPLIER_BLOCKED" in event_types
        )
        final_state = "complete" if execution_completed else "current"

        return (
            [
                submitted,
                {"label": "Approved by Service Team", "state": "complete"},
                {
                    "label": "Blocking manually approved",
                    "state": final_state,
                },
            ],
            None if execution_completed else (
                "Service Team approval is recorded; blocking execution "
                "has not yet been confirmed."
            ),
        )

    if (
        "AUTOMATIC_APPROVAL_RECORDED" in event_types
        or status == "AUTO_APPROVED"
    ):
        execution_completed = (
            status == "COMPLETED"
            and "SUPPLIER_BLOCKED" in event_types
        )
        return (
            [
                submitted,
                {
                    "label": "Blocking auto approved",
                    "state": "complete" if execution_completed else "current",
                },
            ],
            None if execution_completed else (
                "Automatic approval is recorded; blocking execution "
                "has not yet been confirmed."
            ),
        )

    if status == "PENDING_SERVICE_REVIEW":
        return (
            [
                submitted,
                {
                    "label": "Waiting Service Team approval",
                    "state": "current",
                },
            ],
            None,
        )

    if status in {"RECEIVED", "VALIDATING"}:
        return (
            [{"label": "Blocking request", "state": "current"}],
            f"Current request status: {status.replace('_', ' ').title()}.",
        )

    if status == "COMPLETED":
        return (
            [
                submitted,
                {"label": "Completed", "state": "current"},
            ],
            "The request is completed, but its approval path could not "
            "be identified from the available audit history.",
        )

    return (
        [
            submitted,
            {"label": status.replace('_', ' ').title(), "state": "current"},
        ],
        "The request has an outcome that is not covered by the "
        "standard process-flow paths.",
    )


def _display_request_flow(steps: list[dict]) -> None:
    """Render the request's process steps as connected boxes."""

    column_widths = [
        2 if index % 2 == 0 else 0.35
        for index in range(len(steps) * 2 - 1)
    ]
    columns = st.columns(column_widths)

    for index, step in enumerate(steps):
        with columns[index * 2]:
            with st.container(border=True):
                state = step["state"]
                if state == "complete":
                    st.markdown(f"🟢 **{step['label']}**")
                    st.caption("Completed")
                elif state == "final":
                    st.markdown(f"🔴 **{step['label']}**")
                    st.caption("Final outcome")
                else:
                    st.markdown(f"🟡 **{step['label']}**")
                    st.caption("Current step")

        if index < len(steps) - 1:
            with columns[index * 2 + 1]:
                st.markdown("<div style='text-align:center; padding-top:22px;'>→</div>", unsafe_allow_html=True)


def display_my_requests(user: UserContext) -> None:
    """Display the logged-in Requestor's blocking requests and process flows."""

    display_page_header("My Requests")
    st.write(
        "Here you can follow the progress and outcome of your "
        "supplier blocking requests."
    )

    try:
        requests = _call_mcp_tool(
            "get_blocking_requests",
            {
                "user_id": user.user_id,
                "user_role": user.user_role,
            },
        )
    except Exception as error:
        st.error("The blocking requests could not be retrieved.")
        with st.expander("View technical error"):
            st.code(str(error))
        return

    if not requests:
        st.info("You have not submitted any supplier blocking requests yet.")
        return

    requests = sorted(
        requests,
        key=lambda item: item.get("submitted_at", ""),
        reverse=True,
    )

    st.caption(f"{len(requests)} blocking request(s) found.")

    for request in requests:
        request_id = request["request_id"]
        supplier_id = request["supplier_id"]
        status = request.get("status", "UNKNOWN")

        with st.container(border=True):
            st.markdown(f"### Request {request_id}")

            metadata_columns = st.columns(3)
            metadata_columns[0].write("**Supplier ID**")
            metadata_columns[0].write(supplier_id)
            metadata_columns[1].write("**Submitted**")
            metadata_columns[1].write(request.get("submitted_at", "Unavailable"))
            metadata_columns[2].write("**Current status**")
            metadata_columns[2].write(status.replace("_", " ").title())

            try:
                history = _call_mcp_tool(
                    "get_request_history",
                    {
                        "request_id": request_id,
                        "user_id": user.user_id,
                        "user_role": user.user_role,
                    },
                )
                steps, note = _get_request_flow(request, history)
                _display_request_flow(steps)

                if note:
                    st.caption(note)

                relevant_events = [
                    event for event in history
                    if event.get("event_type") in {
                        "VALIDATION_DENIED",
                        "SERVICE_TEAM_REJECTED",
                        "VALIDATION_REQUIRES_ATTENTION",
                    }
                ]
                if relevant_events:
                    latest_event = sorted(
                        relevant_events,
                        key=lambda event: event.get("event_at", ""),
                    )[-1]
                    if latest_event.get("details"):
                        st.caption(f"Reason: {latest_event['details']}")

            except Exception as error:
                st.warning(
                    "The request was retrieved, but its audit history "
                    "could not be loaded. The process flow may be incomplete."
                )
                with st.expander("View technical error"):
                    st.code(str(error))


# ---------------------------------------------------------
# Service Team pages
# ---------------------------------------------------------

def _execute_service_team_approval(
    request_id: str,
    user: UserContext,
) -> dict:
    """Execute a previously approved TYPE_2 request through the MCP tool."""

    return _call_mcp_tool(
        "execute_supplier_blocking",
        {
            "request_id": request_id,
            "user_id": user.user_id,
            "user_role": user.user_role,
        },
    )


def _set_service_team_flash(
    message: str,
    message_type: str = "info",
) -> None:
    """Save a one-time message to display after the page reruns."""

    st.session_state["service_team_flash"] = {
        "message": message,
        "message_type": message_type,
    }


def display_blocking_requests(user: UserContext) -> None:
    """Display and manage requests requiring Service Team attention."""

    display_page_header("Blocking Requests")
    st.write(
        "Review TYPE_2 supplier blocking requests, approve or reject them, "
        "and inspect requests that require additional attention."
    )

    flash = st.session_state.pop("service_team_flash", None)
    if flash:
        message_type = flash.get("message_type", "info")
        message = flash.get("message", "")
        if message_type == "success":
            st.success(message)
        elif message_type == "warning":
            st.warning(message)
        elif message_type == "error":
            st.error(message)
        else:
            st.info(message)

    try:
        requests = _call_mcp_tool(
            "get_blocking_requests",
            {
                "user_id": user.user_id,
                "user_role": user.user_role,
            },
        )
    except Exception as error:
        st.error("Blocking requests could not be retrieved.")
        with st.expander("View technical error"):
            st.code(str(error))
        return

    review_statuses = {"PENDING_SERVICE_REVIEW", "NEEDS_ATTENTION"}
    review_requests = [
        request for request in requests
        if request.get("status") in review_statuses
    ]
    review_requests.sort(
        key=lambda item: item.get("submitted_at", ""),
        reverse=True,
    )

    pending_count = sum(
        request.get("status") == "PENDING_SERVICE_REVIEW"
        for request in review_requests
    )
    attention_count = sum(
        request.get("status") == "NEEDS_ATTENTION"
        for request in review_requests
    )

    metric_columns = st.columns(2)
    metric_columns[0].metric("Pending approval", pending_count)
    metric_columns[1].metric("Needs attention", attention_count)

    st.divider()

    if not review_requests:
        st.success("There are no blocking requests requiring review.")
        return

    for request in review_requests:
        request_id = request["request_id"]
        supplier_id = request["supplier_id"]
        status = request.get("status", "UNKNOWN")

        try:
            supplier = _call_mcp_tool(
                "get_supplier",
                {"supplier_id": supplier_id},
            )
        except Exception:
            supplier = None

        try:
            history = _call_mcp_tool(
                "get_request_history",
                {
                    "request_id": request_id,
                    "user_id": user.user_id,
                    "user_role": user.user_role,
                },
            )
        except Exception as error:
            history = []
            history_error = str(error)
        else:
            history_error = None

        event_types = {
            event.get("event_type")
            for event in history
        }
        previously_approved = "SERVICE_TEAM_APPROVED" in event_types

        supplier_name = (
            supplier.get("supplier_name", "Unavailable")
            if isinstance(supplier, dict)
            else "Unavailable"
        )
        supplier_type = (
            supplier.get("supplier_type", "Unavailable")
            if isinstance(supplier, dict)
            else "Unavailable"
        )
        supplier_status = (
            supplier.get("status", "Unavailable")
            if isinstance(supplier, dict)
            else "Unavailable"
        )

        with st.container(border=True):
            st.markdown(f"### Request {request_id}")

            columns = st.columns(4)
            columns[0].write("**Supplier**")
            columns[0].write(f"{supplier_name} ({supplier_id})")
            columns[1].write("**Supplier type**")
            columns[1].write(supplier_type)
            columns[2].write("**Requestor**")
            columns[2].write(request.get("requestor_id", "Unavailable"))
            columns[3].write("**Submitted**")
            columns[3].write(request.get("submitted_at", "Unavailable"))

            st.write(f"**Supplier status:** {supplier_status}")
            st.write(f"**Request status:** {status.replace('_', ' ').title()}")

            if history_error:
                st.warning("Request history could not be loaded.")
                with st.expander("View technical error"):
                    st.code(history_error)

            if status == "NEEDS_ATTENTION":
                st.warning(
                    "This request requires attention. It is view-only in "
                    "the Service Team interface; it cannot be approved or "
                    "rejected from this page."
                )
                continue

            if previously_approved:
                st.info(
                    "A Service Team approval has already been recorded. "
                    "The blocking execution has not yet been confirmed."
                )
                if st.button(
                    "Retry blocking execution",
                    type="primary",
                    key=f"retry_execution_{request_id}",
                ):
                    try:
                        with st.spinner("Revalidating and executing supplier blocking..."):
                            result = _execute_service_team_approval(
                                request_id,
                                user,
                            )
                        if (
                            isinstance(result, dict)
                            and result.get("status") == "COMPLETED"
                            and result.get("executed") is True
                        ):
                            _set_service_team_flash(
                                f"Supplier {supplier_id} was successfully blocked.",
                                "success",
                            )
                        else:
                            message = (
                                result.get("message", "Execution was not confirmed.")
                                if isinstance(result, dict)
                                else "Execution was not confirmed."
                            )
                            _set_service_team_flash(
                                f"Approval remains recorded, but blocking was not completed: {message}",
                                "warning",
                            )
                    except Exception as error:
                        _set_service_team_flash(
                            "Approval remains recorded, but blocking execution "
                            "could not be confirmed. You can retry after checking "
                            f"the issue. Details: {error}",
                            "warning",
                        )
                    st.rerun()
                continue

            st.caption(
                "Review the request before making a decision. Approval will "
                "trigger the existing controlled blocking execution."
            )

            action_columns = st.columns(2)

            with action_columns[0]:
                if st.button(
                    "Approve and block supplier",
                    type="primary",
                    key=f"approve_request_{request_id}",
                    use_container_width=True,
                ):
                    try:
                        with st.spinner("Recording approval and executing blocking..."):
                            record_approval_decision(
                                request_id=request_id,
                                user_context=user,
                                decision="APPROVED",
                            )
                    except Exception as error:
                        _set_service_team_flash(
                            f"The approval could not be recorded: {error}",
                            "error",
                        )
                        st.rerun()

                    try:
                        result = _execute_service_team_approval(
                            request_id,
                            user,
                        )
                        if (
                            isinstance(result, dict)
                            and result.get("status") == "COMPLETED"
                            and result.get("executed") is True
                        ):
                            _set_service_team_flash(
                                f"Request {request_id} was approved and supplier "
                                f"{supplier_id} was successfully blocked.",
                                "success",
                            )
                        else:
                            message = (
                                result.get("message", "Execution was not confirmed.")
                                if isinstance(result, dict)
                                else "Execution was not confirmed."
                            )
                            _set_service_team_flash(
                                "The approval was recorded, but supplier blocking "
                                f"was not completed: {message}",
                                "warning",
                            )
                    except Exception as error:
                        _set_service_team_flash(
                            "The approval was recorded, but blocking execution "
                            "could not be confirmed. The request remains available "
                            f"for an execution retry. Details: {error}",
                            "warning",
                        )
                    st.rerun()

            with action_columns[1]:
                rejection_reason = st.text_area(
                    "Rejection reason (mandatory)",
                    key=f"rejection_reason_{request_id}",
                    height=100,
                    placeholder="Explain why this blocking request is rejected...",
                )
                if st.button(
                    "Reject request",
                    key=f"reject_request_{request_id}",
                    use_container_width=True,
                ):
                    if not rejection_reason.strip():
                        st.error("Please provide a rejection reason.")
                    else:
                        try:
                            record_approval_decision(
                                request_id=request_id,
                                user_context=user,
                                decision="REJECTED",
                                rejection_reason=rejection_reason,
                            )
                            _set_service_team_flash(
                                f"Request {request_id} was rejected. "
                                "The supplier remains unchanged.",
                                "success",
                            )
                        except Exception as error:
                            _set_service_team_flash(
                                f"The rejection could not be recorded: {error}",
                                "error",
                            )
                        st.rerun()


    historical_requests = [
        request for request in requests
        if request.get("status") not in review_statuses
    ]
    historical_requests.sort(
        key=lambda item: item.get("submitted_at", ""),
        reverse=True,
    )

    with st.expander(
        f"View previous blocking requests ({len(historical_requests)})"
    ):
        if not historical_requests:
            st.info("There are no previous blocking requests.")
        else:
            for historical_request in historical_requests:
                st.write(
                    f"**{historical_request.get('request_id', 'Unknown request')}** "
                    f"— Supplier: {historical_request.get('supplier_id', 'Unknown')} "
                    f"— Status: {historical_request.get('status', 'UNKNOWN').replace('_', ' ').title()} "
                    f"— Requestor: {historical_request.get('requestor_id', 'Unknown')}"
                )


# ---------------------------------------------------------
# Page routing
# ---------------------------------------------------------

def display_selected_page(
    user: UserContext,
    selected_page: str,
) -> None:
    """Display the page selected in the sidebar."""

    if user.user_role == "Requestor":
        page_handlers = {
            "Procurement Assistant": lambda: display_procurement_assistant(user),
            "My Requests": lambda: display_my_requests(user),
        }
    else:
        page_handlers = {
            "Blocking Requests": lambda: display_blocking_requests(user),
        }

    handler = page_handlers.get(selected_page)

    if handler is not None:
        handler()
    else:
        st.error("The selected page is not available for this role.")


# ---------------------------------------------------------
# Main application
# ---------------------------------------------------------

def main() -> None:
    """Run the Streamlit application."""

    st.set_page_config(
        page_title=PROJECT_TITLE,
        page_icon="📦",
        layout="wide",
    )

    initialize_session_state()

    user = st.session_state.user_context

    if user is None:
        display_login_page()
        return

    selected_page = display_sidebar(user)
    display_selected_page(user, selected_page)


if __name__ == "__main__":
    main()
