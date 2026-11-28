"""Business rules for the Supplier Blocking workflow."""

from decimal import Decimal, InvalidOperation


def validation_result(
    status: str,
    reason: str,
    next_step: str,
    approval_route: str | None = None,
) -> dict:
    """Return a structured validation result."""

    result = {
        "status": status,
        "reason": reason,
        "next_step": next_step,
    }

    if approval_route:
        result["approval_route"] = approval_route

    return result


def validate_supplier_ownership(
    supplier: dict | None,
    requestor_id: str,
) -> dict | None:
    """Check supplier existence and original ownership."""

    if supplier is None:
        return validation_result(
            "DENIED",
            "The selected supplier could not be found in the supplier records.",
            "CLOSE_REQUEST",
        )

    supplier_id = supplier["supplier_id"]
    supplier_name = supplier["supplier_name"]

    if requestor_id != supplier["created_by"]:
        return validation_result(
            "DENIED",
            (
                f"Blocking request denied for supplier "
                f"{supplier_id} - {supplier_name}. "
                f"You are not the original creator of this supplier."
            ),
            "CLOSE_REQUEST",
        )

    return None


def validate_supplier_status(supplier: dict) -> dict | None:
    """Validate the supplier's current status."""

    supplier_id = supplier["supplier_id"]
    supplier_name = supplier["supplier_name"]
    status = supplier.get("status")

    if status == "ACTIVE":
        return None

    if status == "BLOCKED":
        return validation_result(
            "ALREADY_BLOCKED",
            (
                f"Supplier {supplier_id} - {supplier_name} "
                f"is already blocked. No further action is required."
            ),
            "CLOSE_REQUEST",
        )

    if status == "INACTIVE":
        return validation_result(
            "NEEDS_ATTENTION",
            (
                f"Supplier {supplier_id} - {supplier_name} "
                f"is INACTIVE. The request requires Service Team attention."
            ),
            "ASSIGN_SERVICE_TEAM",
        )

    return validation_result(
        "NEEDS_ATTENTION",
        (
            f"Supplier {supplier_id} - {supplier_name} "
            f"has a missing or invalid status: {status!r}. "
            f"The status must be checked by the Service Team."
        ),
        "ASSIGN_SERVICE_TEAM",
    )


def validate_supplier_type(supplier: dict) -> dict:
    """Determine the approval route based on supplier type."""

    supplier_id = supplier["supplier_id"]
    supplier_name = supplier["supplier_name"]
    supplier_type = supplier.get("supplier_type")

    if supplier_type == "TYPE_1":
        return validation_result(
            "ELIGIBLE",
            (
                f"Supplier {supplier_id} - {supplier_name} is TYPE_1. "
                f"The request can proceed to automatic approval, "
                f"subject to successful purchase order validation."
            ),
            "VALIDATE_PURCHASE_ORDERS",
            "AUTO_APPROVAL",
        )

    if supplier_type == "TYPE_2":
        return validation_result(
            "ELIGIBLE",
            (
                f"Supplier {supplier_id} - {supplier_name} is TYPE_2. "
                f"The request will require Service Team approval, "
                f"subject to successful purchase order validation."
            ),
            "VALIDATE_PURCHASE_ORDERS",
            "SERVICE_TEAM_REVIEW",
        )

    return validation_result(
        "NEEDS_ATTENTION",
        (
            f"Supplier {supplier_id} - {supplier_name} "
            f"has a missing or invalid supplier type: {supplier_type!r}. "
            f"The supplier type must be checked by the Service Team."
        ),
        "ASSIGN_SERVICE_TEAM",
    )


def validate_purchase_orders(
    supplier: dict,
    purchase_orders: list[dict] | None,
    user_role: str = "Requestor",
) -> dict:
    """Validate purchase orders and return role-appropriate information."""

    supplier_id = supplier["supplier_id"]
    supplier_name = supplier["supplier_name"]

    if purchase_orders is None:
        result = validation_result(
            "NEEDS_ATTENTION",
            (
                f"Purchase order information for supplier "
                f"{supplier_id} - {supplier_name} could not be retrieved. "
                f"The request requires Service Team attention."
            ),
            "ASSIGN_SERVICE_TEAM",
        )

        if user_role == "Service Team":
            result["technical_details"] = (
                "The purchase order data source did not return a result."
            )

        return result

    if not purchase_orders:
        return validation_result(
            "ELIGIBLE",
            (
                f"Supplier {supplier_id} - {supplier_name} "
                f"has no purchase orders. The purchase order validation passed."
            ),
            "CONTINUE_TO_APPROVAL",
        ) | {
            "po_summary": {
                "total": 0,
                "completed": 0,
                "incomplete": 0,
            }
        }

    completed = 0
    incomplete = 0
    technical_errors = []

    for index, po in enumerate(purchase_orders, start=1):
        po_id = po.get("po_id", f"Record {index}")

        if po.get("supplier_id") != supplier_id:
            technical_errors.append(
                f"{po_id}: supplier ID does not match the selected supplier."
            )
            continue

        try:
            total_amount = Decimal(str(po["total_amount"]))
            invoiced_amount = Decimal(str(po["invoiced_amount"]))

            if not total_amount.is_finite() or not invoiced_amount.is_finite():
                raise InvalidOperation

            if total_amount < 0 or invoiced_amount < 0:
                raise InvalidOperation

            if invoiced_amount > total_amount:
                raise InvalidOperation

        except (KeyError, TypeError, ValueError, InvalidOperation):
            technical_errors.append(
                f"{po_id}: missing or invalid purchase order amounts."
            )
            continue

        if invoiced_amount == total_amount:
            completed += 1
        else:
            incomplete += 1

    if technical_errors:
        result = validation_result(
            "NEEDS_ATTENTION",
            (
                f"Purchase order information for supplier "
                f"{supplier_id} - {supplier_name} contains inconsistencies. "
                f"The request requires Service Team attention."
            ),
            "ASSIGN_SERVICE_TEAM",
        )

        if user_role == "Service Team":
            result["technical_details"] = technical_errors

        return result

    if incomplete > 0:
        result = validation_result(
            "DENIED",
            (
                f"Supplier {supplier_id} - {supplier_name} has a total of "
                f"{len(purchase_orders)} purchase orders, of which "
                f"{incomplete} are not fully invoiced. Blocking cannot proceed."
            ),
            "CLOSE_REQUEST",
        )
    else:
        result = validation_result(
            "ELIGIBLE",
            (
                f"Supplier {supplier_id} - {supplier_name} has a total of "
                f"{len(purchase_orders)} purchase orders, all fully invoiced. "
                f"The purchase order validation passed."
            ),
            "CONTINUE_TO_APPROVAL",
        )

    result["po_summary"] = {
        "total": len(purchase_orders),
        "completed": completed,
        "incomplete": incomplete,
    }

    if user_role == "Service Team":
        result["technical_details"] = [
            {
                "po_id": po["po_id"],
                "total_amount": po["total_amount"],
                "invoiced_amount": po["invoiced_amount"],
                "outstanding_amount": (
                    Decimal(str(po["total_amount"]))
                    - Decimal(str(po["invoiced_amount"]))
                ),
            }
            for po in purchase_orders
            if Decimal(str(po["invoiced_amount"]))
            < Decimal(str(po["total_amount"]))
        ]

    return result


def validate_blocking_request(
    supplier: dict | None,
    requestor_id: str,
    purchase_orders: list[dict] | None,
    user_role: str,
) -> dict:
    """Run all supplier blocking validations in the correct order."""

    # 1. Check supplier existence and ownership.
    result = validate_supplier_ownership(supplier, requestor_id)

    if result is not None:
        return result

    # 2. Check supplier status.
    result = validate_supplier_status(supplier)

    if result is not None:
        return result

    # 3. Determine the approval route from supplier type.
    type_result = validate_supplier_type(supplier)

    if type_result["status"] != "ELIGIBLE":
        return type_result

    # 4. Validate purchase orders.
    po_result = validate_purchase_orders(
        supplier,
        purchase_orders,
        user_role,
    )

    if po_result["status"] != "ELIGIBLE":
        return po_result

    # 5. All validations passed.
    approval_route = type_result["approval_route"]

    if approval_route == "AUTO_APPROVAL":
        next_step = "AUTO_APPROVE"
        approval_explanation = "The request qualifies for automatic approval."
    else:
        next_step = "SERVICE_TEAM_REVIEW"
        approval_explanation = "The request requires Service Team approval."

    return {
        "status": "ELIGIBLE",
        "reason": (
            f"All blocking validations passed for supplier "
            f"{supplier['supplier_id']} - {supplier['supplier_name']}. "
            f"{po_result['reason']} {approval_explanation}"
        ),
        "next_step": next_step,
        "approval_route": approval_route,
        "po_summary": po_result["po_summary"],
    }
