"""MCP and application tools for the Supplier Blocking workflow."""

from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from src.business.blocking_rules import validate_blocking_request
from src.communication.schemas import UserContext
from src.config.settings import DATA_DIR
from src.data.excel_reader import ExcelReader
from src.data.excel_writer import ExcelWriter


REQUEST_FILENAME = "blocking_requests.xlsx"
SUPPLIER_FILENAME = "suppliers.xlsx"
PO_FILENAME = "purchase_orders.xlsx"
APPROVAL_FILENAME = "approvals.xlsx"
AUDIT_FILENAME = "audit_log.xlsx"

REQUEST_COLUMNS = [
    "request_id",
    "supplier_id",
    "requestor_id",
    "submitted_at",
    "status",
    "updated_at",
]

SUPPLIER_COLUMNS = [
    "supplier_id",
    "supplier_name",
    "country",
    "supplier_type",
    "status",
    "created_by",
    "created_at",
]

PO_COLUMNS = [
    "po_id",
    "supplier_id",
    "total_amount",
    "invoiced_amount",
]

APPROVAL_COLUMNS = [
    "approval_id",
    "request_id",
    "approver_id",
    "decision",
    "decision_at",
    "rejection_reason",
]

AUDIT_COLUMNS = [
    "event_id",
    "request_id",
    "event_type",
    "actor_id",
    "event_at",
    "previous_status",
    "new_status",
    "details",
]

PROCESSABLE_STATUSES = {
    "RECEIVED",
    "VALIDATING",
}


def _get_data_access(
    data_directory: Path | None = None,
) -> tuple[ExcelReader, ExcelWriter]:
    """Create the Excel reader and writer."""

    if data_directory is None:
        data_directory = DATA_DIR

    return (
        ExcelReader(data_directory),
        ExcelWriter(data_directory),
    )


def _validate_user(user_id: str, user_role: str) -> None:
    """Validate identity information supplied by the application."""

    if not user_id or not user_id.strip():
        raise ValueError("User ID is required.")

    if user_role not in ("Requestor", "Service Team"):
        raise PermissionError("Invalid or unauthorized user role.")


def _get_request(
    reader: ExcelReader,
    request_id: str,
) -> dict[str, Any]:
    """Retrieve a blocking request or raise an error."""

    requests = reader.read(REQUEST_FILENAME, REQUEST_COLUMNS)

    request = next(
        (
            item for item in requests
            if item["request_id"] == request_id
        ),
        None,
    )

    if request is None:
        raise ValueError("Blocking request not found.")

    return request


def _get_supplier(
    reader: ExcelReader,
    supplier_id: str,
) -> dict[str, Any] | None:
    """Retrieve a supplier record."""

    suppliers = reader.read(SUPPLIER_FILENAME, SUPPLIER_COLUMNS)

    return next(
        (
            item for item in suppliers
            if item["supplier_id"] == supplier_id
        ),
        None,
    )


def _get_approvals(
    reader: ExcelReader,
    request_id: str,
) -> list[dict[str, Any]]:
    """Retrieve approval records for a request."""

    approvals = reader.read(
        APPROVAL_FILENAME,
        APPROVAL_COLUMNS,
    )

    return [
        approval for approval in approvals
        if approval["request_id"] == request_id
    ]


def _append_audit_event(
    writer: ExcelWriter,
    request_id: str,
    event_type: str,
    actor_id: str,
    previous_status: str,
    new_status: str,
    details: str,
) -> None:
    """Append an event to the audit workbook."""

    event = {
        "event_id": f"EV-{uuid4().hex[:12].upper()}",
        "request_id": request_id,
        "event_type": event_type,
        "actor_id": actor_id,
        "event_at": datetime.now(timezone.utc).isoformat(
            timespec="seconds"
        ),
        "previous_status": previous_status,
        "new_status": new_status,
        "details": details,
    }

    writer.append(
        AUDIT_FILENAME,
        AUDIT_COLUMNS,
        event,
    )


def _update_request_status(
    writer: ExcelWriter,
    request_id: str,
    new_status: str,
) -> None:
    """Update a request status and its last-updated timestamp."""

    writer.update(
        REQUEST_FILENAME,
        REQUEST_COLUMNS,
        "request_id",
        request_id,
        {
            "status": new_status,
            "updated_at": datetime.now(timezone.utc).isoformat(
                timespec="seconds"
            ),
        },
    )


def _validate_request_for_blocking(
    reader: ExcelReader,
    request: dict[str, Any],
) -> dict[str, Any]:
    """Re-run business validations using current workbook data."""

    supplier = _get_supplier(
        reader,
        request["supplier_id"],
    )

    try:
        purchase_orders = reader.read(
            PO_FILENAME,
            PO_COLUMNS,
        )

        purchase_orders = [
            po for po in purchase_orders
            if po["supplier_id"] == request["supplier_id"]
        ]

    except Exception:
        # A failed PO query must never be treated as an empty PO list.
        purchase_orders = None

    return validate_blocking_request(
        supplier=supplier,
        requestor_id=request["requestor_id"],
        purchase_orders=purchase_orders,
        user_role="Requestor",
    )


def _persist_stopping_outcome(
    writer: ExcelWriter,
    request: dict[str, Any],
    status: str,
    reason: str,
    actor_id: str,
) -> dict[str, Any]:
    """Persist a validation result that stops the workflow."""

    event_types = {
        "DENIED": "VALIDATION_DENIED",
        "NEEDS_ATTENTION": "VALIDATION_REQUIRES_ATTENTION",
        "ALREADY_BLOCKED": "SUPPLIER_ALREADY_BLOCKED",
    }

    if status not in event_types:
        raise ValueError(f"Unsupported stopping status: {status!r}")

    previous_status = request["status"]

    _update_request_status(
        writer,
        request["request_id"],
        status,
    )

    _append_audit_event(
        writer=writer,
        request_id=request["request_id"],
        event_type=event_types[status],
        actor_id=actor_id,
        previous_status=previous_status,
        new_status=status,
        details=reason,
    )

    return {
        "request_id": request["request_id"],
        "status": status,
        "message": reason,
    }


def record_validation_outcome(
    request_id: str,
    user_context: UserContext,
    validation_result: dict[str, Any],
    data_directory: Path | None = None,
) -> dict[str, Any]:
    """Persist a deterministic supplier blocking validation outcome.

    This function is called by trusted application logic.
    It is not registered as an AI-callable MCP tool.
    """

    _validate_user(
        user_context.user_id,
        user_context.user_role,
    )

    if user_context.user_role != "Requestor":
        raise PermissionError(
            "Only Requestors can initiate supplier blocking."
        )

    if not isinstance(validation_result, dict):
        raise TypeError("Validation result must be a dictionary.")

    status = validation_result.get("status")
    reason = validation_result.get("reason")

    if not isinstance(reason, str) or not reason.strip():
        raise ValueError("A validation reason is required.")

    reader, writer = _get_data_access(data_directory)

    request = _get_request(reader, request_id)

    if request["requestor_id"] != user_context.user_id:
        raise PermissionError(
            "You are not authorized to process this request."
        )

    if request["status"] not in PROCESSABLE_STATUSES:
        raise ValueError(
            "The request is not in a status that allows validation."
        )

    if status == "ELIGIBLE":
        # Revalidate using current supplier and PO data.
        # Do not rely on the earlier investigation result alone.
        current_validation = _validate_request_for_blocking(
            reader,
            request,
        )

        if current_validation["status"] != "ELIGIBLE":
            return _persist_stopping_outcome(
                writer=writer,
                request=request,
                status=current_validation["status"],
                reason=current_validation["reason"],
                actor_id=user_context.user_id,
            )

        current_route = current_validation.get("approval_route")

        if current_route == "AUTO_APPROVAL":
            # This function independently revalidates again
            # before recording the automatic approval.
            return record_automatic_approval(
                request_id,
                data_directory,
            )

        if current_route == "SERVICE_TEAM_REVIEW":
            supplier = _get_supplier(
                reader,
                request["supplier_id"],
            )

            if (
                supplier is None
                or supplier.get("supplier_type") != "TYPE_2"
            ):
                raise ValueError(
                    "The request does not qualify for TYPE_2 review."
                )

            _update_request_status(
                writer,
                request_id,
                "PENDING_SERVICE_REVIEW",
            )

            _append_audit_event(
                writer=writer,
                request_id=request_id,
                event_type="VALIDATION_PASSED",
                actor_id=user_context.user_id,
                previous_status=request["status"],
                new_status="PENDING_SERVICE_REVIEW",
                details=current_validation["reason"],
            )

            return {
                "request_id": request_id,
                "status": "PENDING_SERVICE_REVIEW",
                "approval_route": "SERVICE_TEAM_REVIEW",
                "message": (
                    "All blocking validations passed. "
                    "The request is awaiting Service Team review."
                ),
            }

        raise ValueError(
            "The eligible result has an unsupported approval route."
        )

    stopping_statuses = {
        "DENIED",
        "NEEDS_ATTENTION",
        "ALREADY_BLOCKED",
    }

    if status not in stopping_statuses:
        raise ValueError(
            f"Unsupported validation outcome: {status!r}"
        )

    return _persist_stopping_outcome(
        writer=writer,
        request=request,
        status=status,
        reason=reason,
        actor_id=user_context.user_id,
    )


def record_automatic_approval(
    request_id: str,
    data_directory: Path | None = None,
) -> dict[str, Any]:
    """Record automatic approval for an eligible TYPE_1 request.

    This function is called by trusted application logic.
    It is not registered as an AI-callable MCP tool.
    """

    reader, writer = _get_data_access(data_directory)

    request = _get_request(reader, request_id)

    if request["status"] not in PROCESSABLE_STATUSES:
        raise ValueError(
            "The request is not in a status that allows automatic approval."
        )

    if _get_approvals(reader, request_id):
        raise ValueError(
            "An approval decision already exists for this request."
        )

    validation = _validate_request_for_blocking(
        reader,
        request,
    )

    if validation["status"] != "ELIGIBLE":
        raise ValueError(
            "The request did not pass validation: "
            f"{validation['reason']}"
        )

    if validation.get("approval_route") != "AUTO_APPROVAL":
        raise PermissionError(
            "Automatic approval is only available for TYPE_1 suppliers."
        )

    timestamp = datetime.now(timezone.utc).isoformat(
        timespec="seconds"
    )

    approval = {
        "approval_id": f"APR-{uuid4().hex[:12].upper()}",
        "request_id": request_id,
        "approver_id": "SYSTEM",
        "decision": "AUTO_APPROVED",
        "decision_at": timestamp,
        "rejection_reason": "",
    }

    writer.append(
        APPROVAL_FILENAME,
        APPROVAL_COLUMNS,
        approval,
    )

    _update_request_status(
        writer,
        request_id,
        "AUTO_APPROVED",
    )

    _append_audit_event(
        writer=writer,
        request_id=request_id,
        event_type="AUTOMATIC_APPROVAL_RECORDED",
        actor_id="SYSTEM",
        previous_status=request["status"],
        new_status="AUTO_APPROVED",
        details=(
            "The TYPE_1 blocking request passed validation "
            "and received automatic approval."
        ),
    )

    return {
        "request_id": request_id,
        "decision": "AUTO_APPROVED",
        "approver_id": "SYSTEM",
        "message": "The request was automatically approved.",
    }


def record_approval_decision(
    request_id: str,
    user_context: UserContext,
    decision: str,
    rejection_reason: str = "",
    data_directory: Path | None = None,
) -> dict[str, Any]:
    """Record a human Service Team approval or rejection.

    This function must be called by trusted application logic,
    not directly by an AI agent.
    """

    _validate_user(
        user_context.user_id,
        user_context.user_role,
    )

    if user_context.user_role != "Service Team":
        raise PermissionError(
            "Only Service Team members can approve or reject requests."
        )

    if decision not in ("APPROVED", "REJECTED"):
        raise ValueError(
            "Decision must be APPROVED or REJECTED."
        )

    if decision == "REJECTED" and not rejection_reason.strip():
        raise ValueError(
            "A rejection reason is mandatory."
        )

    reader, writer = _get_data_access(data_directory)

    request = _get_request(reader, request_id)

    if request["status"] != "PENDING_SERVICE_REVIEW":
        raise ValueError(
            "The request is not awaiting Service Team review."
        )

    supplier = _get_supplier(
        reader,
        request["supplier_id"],
    )

    if supplier is None:
        raise ValueError("Supplier record not found.")

    if supplier.get("supplier_type") != "TYPE_2":
        raise PermissionError(
            "Human Service Team approval is only available for TYPE_2 suppliers."
        )

    if _get_approvals(reader, request_id):
        raise ValueError(
            "An approval decision already exists for this request."
        )

    timestamp = datetime.now(timezone.utc).isoformat(
        timespec="seconds"
    )

    approval = {
        "approval_id": f"APR-{uuid4().hex[:12].upper()}",
        "request_id": request_id,
        "approver_id": user_context.user_id,
        "decision": decision,
        "decision_at": timestamp,
        "rejection_reason": (
            rejection_reason.strip()
            if decision == "REJECTED"
            else ""
        ),
    }

    writer.append(
        APPROVAL_FILENAME,
        APPROVAL_COLUMNS,
        approval,
    )

    if decision == "REJECTED":
        _update_request_status(
            writer,
            request_id,
            "REJECTED",
        )

        new_status = "REJECTED"
        event_type = "SERVICE_TEAM_REJECTED"
        details = (
            f"Service Team member {user_context.user_id} "
            f"rejected the request. Reason: {rejection_reason.strip()}"
        )

    else:
        new_status = "PENDING_SERVICE_REVIEW"
        event_type = "SERVICE_TEAM_APPROVED"
        details = (
            f"Service Team member {user_context.user_id} "
            "approved the request. Blocking execution can proceed."
        )

    _append_audit_event(
        writer=writer,
        request_id=request_id,
        event_type=event_type,
        actor_id=user_context.user_id,
        previous_status="PENDING_SERVICE_REVIEW",
        new_status=new_status,
        details=details,
    )

    return {
        "request_id": request_id,
        "decision": decision,
        "approver_id": user_context.user_id,
        "message": (
            "The request was approved and is ready for execution."
            if decision == "APPROVED"
            else "The request was rejected."
        ),
    }


def execute_supplier_blocking(
    request_id: str,
    user_id: str,
    user_role: str,
    data_directory: Path | None = None,
) -> dict[str, Any]:
    """Revalidate and execute an authorized supplier blocking action."""

    _validate_user(user_id, user_role)

    reader, writer = _get_data_access(data_directory)

    request = _get_request(reader, request_id)

    if (
        user_role == "Requestor"
        and request["requestor_id"] != user_id
    ):
        raise PermissionError(
            "You are not authorized to execute this request."
        )

    if request["status"] not in (
        "AUTO_APPROVED",
        "PENDING_SERVICE_REVIEW",
    ):
        raise ValueError(
            "The request is not in an executable status."
        )

    approvals = _get_approvals(reader, request_id)

    if len(approvals) != 1:
        raise ValueError(
            "Exactly one approval record is required before execution."
        )

    approval = approvals[0]

    supplier = _get_supplier(
        reader,
        request["supplier_id"],
    )

    if supplier is None:
        raise ValueError("Supplier record not found.")

    supplier_type = supplier.get("supplier_type")

    if supplier_type == "TYPE_1":
        if (
            request["status"] != "AUTO_APPROVED"
            or approval["decision"] != "AUTO_APPROVED"
            or approval["approver_id"] != "SYSTEM"
        ):
            raise PermissionError(
                "The TYPE_1 request does not have a valid automatic approval."
            )

        if user_role != "Requestor":
            raise PermissionError(
                "TYPE_1 execution must be initiated in the Requestor workflow."
            )

    elif supplier_type == "TYPE_2":
        if (
            request["status"] != "PENDING_SERVICE_REVIEW"
            or approval["decision"] != "APPROVED"
            or approval["approver_id"] == "SYSTEM"
        ):
            raise PermissionError(
                "The TYPE_2 request does not have a valid Service Team approval."
            )

        if user_role != "Service Team":
            raise PermissionError(
                "TYPE_2 execution must be triggered by the Service Team workflow."
            )

    else:
        raise ValueError(
            "The supplier has a missing or unsupported supplier type."
        )

    validation = _validate_request_for_blocking(
        reader,
        request,
    )

    if validation["status"] != "ELIGIBLE":
        new_status = validation["status"]

        _update_request_status(
            writer,
            request_id,
            new_status,
        )

        _append_audit_event(
            writer=writer,
            request_id=request_id,
            event_type="EXECUTION_VALIDATION_FAILED",
            actor_id=user_id,
            previous_status=request["status"],
            new_status=new_status,
            details=validation["reason"],
        )

        return {
            "request_id": request_id,
            "status": new_status,
            "message": validation["reason"],
            "executed": False,
        }

    writer.update(
        SUPPLIER_FILENAME,
        SUPPLIER_COLUMNS,
        "supplier_id",
        request["supplier_id"],
        {"status": "BLOCKED"},
    )

    _update_request_status(
        writer,
        request_id,
        "COMPLETED",
    )

    _append_audit_event(
        writer=writer,
        request_id=request_id,
        event_type="SUPPLIER_BLOCKED",
        actor_id=user_id,
        previous_status=request["status"],
        new_status="COMPLETED",
        details=(
            f"Supplier {request['supplier_id']} was successfully blocked."
        ),
    )

    return {
        "request_id": request_id,
        "supplier_id": request["supplier_id"],
        "status": "COMPLETED",
        "supplier_status": "BLOCKED",
        "message": "The supplier was successfully blocked.",
        "executed": True,
    }
