"""MCP tools for managing supplier blocking requests."""

from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from src.config.settings import DATA_DIR
from src.data.excel_reader import ExcelReader
from src.data.excel_writer import ExcelWriter


REQUEST_FILENAME = "blocking_requests.xlsx"
SUPPLIER_FILENAME = "suppliers.xlsx"
AUDIT_FILENAME = "audit_log.xlsx"

REQUEST_COLUMNS = [
    "request_id", "supplier_id", "requestor_id",
    "submitted_at", "status", "updated_at",
]

SUPPLIER_COLUMNS = [
    "supplier_id", "supplier_name", "country",
    "supplier_type", "status", "created_by", "created_at",
]

AUDIT_COLUMNS = [
    "event_id", "request_id", "event_type", "actor_id",
    "event_at", "previous_status", "new_status", "details",
]

ACTIVE_STATUSES = {
    "RECEIVED", "VALIDATING", "NEEDS_ATTENTION",
    "PENDING_SERVICE_REVIEW", "AUTO_APPROVED",
}


def _get_data_access(data_directory: Path | None = None):
    """Create the Excel reader and writer."""

    if data_directory is None:
        data_directory = DATA_DIR

    return (
        ExcelReader(data_directory),
        ExcelWriter(data_directory),
    )


def _validate_user(user_id: str, user_role: str) -> None:
    """Validate identity information received from the application."""

    if not user_id or not user_id.strip():
        raise ValueError("User ID is required.")

    if user_role not in ("Requestor", "Service Team"):
        raise PermissionError("Invalid or unauthorized user role.")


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

    writer.append(AUDIT_FILENAME, AUDIT_COLUMNS, event)


def create_blocking_request(
    supplier_id: str,
    user_id: str,
    user_role: str,
) -> dict[str, Any]:
    """Create a blocking request for an eligible Requestor."""

    _validate_user(user_id, user_role)

    if user_role != "Requestor":
        raise PermissionError(
            "Only Requestors can submit supplier blocking requests."
        )

    if not supplier_id or not supplier_id.strip():
        raise ValueError("Supplier ID is required.")

    reader, writer = _get_data_access()

    suppliers = reader.read(SUPPLIER_FILENAME, SUPPLIER_COLUMNS)

    supplier = next(
        (item for item in suppliers
         if item["supplier_id"] == supplier_id),
        None,
    )

    if supplier is None:
        raise ValueError("Supplier record not found.")

    if supplier["created_by"] != user_id:
        raise PermissionError(
            "You can only request blocking for suppliers "
            "you originally created."
        )

    requests = reader.read(REQUEST_FILENAME, REQUEST_COLUMNS)

    if any(
        request["supplier_id"] == supplier_id
        and request["status"] in ACTIVE_STATUSES
        for request in requests
    ):
        raise ValueError(
            "An active blocking request already exists for this supplier."
        )

    timestamp = datetime.now(timezone.utc).isoformat(
        timespec="seconds"
    )

    request = {
        "request_id": f"BR-{uuid4().hex[:12].upper()}",
        "supplier_id": supplier_id,
        "requestor_id": user_id,
        "submitted_at": timestamp,
        "status": "RECEIVED",
        "updated_at": timestamp,
    }

    writer.append(REQUEST_FILENAME, REQUEST_COLUMNS, request)

    _append_audit_event(
        writer=writer,
        request_id=request["request_id"],
        event_type="REQUEST_SUBMITTED",
        actor_id=user_id,
        previous_status="",
        new_status="RECEIVED",
        details=f"Blocking request submitted for supplier {supplier_id}.",
    )

    return request


def get_blocking_requests(
    user_id: str,
    user_role: str,
) -> list[dict[str, Any]]:
    """Retrieve blocking requests according to the user's role."""

    _validate_user(user_id, user_role)

    reader, _ = _get_data_access()
    requests = reader.read(REQUEST_FILENAME, REQUEST_COLUMNS)

    if user_role == "Service Team":
        return requests

    return [
        request for request in requests
        if request["requestor_id"] == user_id
    ]


def get_blocking_request(
    request_id: str,
    user_id: str,
    user_role: str,
) -> dict[str, Any] | None:
    """Retrieve an individual request if the user is authorized."""

    _validate_user(user_id, user_role)

    if not request_id or not request_id.strip():
        raise ValueError("Request ID is required.")

    reader, _ = _get_data_access()
    requests = reader.read(REQUEST_FILENAME, REQUEST_COLUMNS)

    request = next(
        (item for item in requests
         if item["request_id"] == request_id),
        None,
    )

    if request is None:
        return None

    if (
        user_role == "Requestor"
        and request["requestor_id"] != user_id
    ):
        raise PermissionError(
            "You are not authorized to access this request."
        )

    return request


def get_request_history(
    request_id: str,
    user_id: str,
    user_role: str,
) -> list[dict[str, Any]]:
    """Retrieve request audit history if the user is authorized."""

    request = get_blocking_request(
        request_id, user_id, user_role
    )

    if request is None:
        return []

    reader, _ = _get_data_access()
    audit_events = reader.read(AUDIT_FILENAME, AUDIT_COLUMNS)

    return [
        event for event in audit_events
        if event["request_id"] == request_id
    ]
