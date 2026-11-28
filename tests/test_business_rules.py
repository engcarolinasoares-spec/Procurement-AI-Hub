"""Tests for the Supplier Blocking business rules."""

from decimal import Decimal

import pytest

from src.business.blocking_rules import (
    validate_supplier_ownership,
    validate_supplier_status,
    validate_supplier_type,
    validate_purchase_orders,
    validate_blocking_request,
)


@pytest.fixture
def active_supplier():
    """Return a valid ACTIVE supplier owned by the test Requestor."""

    return {
        "supplier_id": "SUP-TEST-001",
        "supplier_name": "Test Supplier",
        "supplier_type": "TYPE_1",
        "status": "ACTIVE",
        "created_by": "REQ-001",
    }


@pytest.fixture
def completed_po():
    """Return a fully invoiced purchase order."""

    return {
        "po_id": "PO-TEST-001",
        "supplier_id": "SUP-TEST-001",
        "total_amount": 1000.00,
        "invoiced_amount": 1000.00,
    }


# ---------------------------------------------------------
# 1. Supplier existence and ownership
# ---------------------------------------------------------

def test_missing_supplier_is_denied():
    result = validate_supplier_ownership(
        supplier=None,
        requestor_id="REQ-001",
    )

    assert result["status"] == "DENIED"
    assert result["next_step"] == "CLOSE_REQUEST"


def test_supplier_owned_by_requestor_passes(active_supplier):
    result = validate_supplier_ownership(
        supplier=active_supplier,
        requestor_id="REQ-001",
    )

    assert result is None


def test_supplier_owned_by_another_requestor_is_denied(
    active_supplier,
):
    result = validate_supplier_ownership(
        supplier=active_supplier,
        requestor_id="REQ-002",
    )

    assert result["status"] == "DENIED"
    assert result["next_step"] == "CLOSE_REQUEST"


# ---------------------------------------------------------
# 2. Supplier status
# ---------------------------------------------------------

def test_active_supplier_passes_status_validation(active_supplier):
    result = validate_supplier_status(active_supplier)

    assert result is None


def test_blocked_supplier_is_already_blocked(active_supplier):
    active_supplier["status"] = "BLOCKED"

    result = validate_supplier_status(active_supplier)

    assert result["status"] == "ALREADY_BLOCKED"
    assert result["next_step"] == "CLOSE_REQUEST"


def test_inactive_supplier_requires_service_team_attention(
    active_supplier,
):
    active_supplier["status"] = "INACTIVE"

    result = validate_supplier_status(active_supplier)

    assert result["status"] == "NEEDS_ATTENTION"
    assert result["next_step"] == "ASSIGN_SERVICE_TEAM"


@pytest.mark.parametrize("invalid_status", [None, "", "UNKNOWN"])
def test_invalid_supplier_status_requires_attention(
    active_supplier,
    invalid_status,
):
    active_supplier["status"] = invalid_status

    result = validate_supplier_status(active_supplier)

    assert result["status"] == "NEEDS_ATTENTION"
    assert result["next_step"] == "ASSIGN_SERVICE_TEAM"


# ---------------------------------------------------------
# 3. Supplier type and approval route
# ---------------------------------------------------------

def test_type_1_uses_automatic_approval_route(active_supplier):
    active_supplier["supplier_type"] = "TYPE_1"

    result = validate_supplier_type(active_supplier)

    assert result["status"] == "ELIGIBLE"
    assert result["approval_route"] == "AUTO_APPROVAL"
    assert result["next_step"] == "VALIDATE_PURCHASE_ORDERS"


def test_type_2_uses_service_team_approval_route(active_supplier):
    active_supplier["supplier_type"] = "TYPE_2"

    result = validate_supplier_type(active_supplier)

    assert result["status"] == "ELIGIBLE"
    assert result["approval_route"] == "SERVICE_TEAM_REVIEW"
    assert result["next_step"] == "VALIDATE_PURCHASE_ORDERS"


@pytest.mark.parametrize("invalid_type", [None, "", "TYPE_3"])
def test_invalid_supplier_type_requires_attention(
    active_supplier,
    invalid_type,
):
    active_supplier["supplier_type"] = invalid_type

    result = validate_supplier_type(active_supplier)

    assert result["status"] == "NEEDS_ATTENTION"
    assert result["next_step"] == "ASSIGN_SERVICE_TEAM"


# ---------------------------------------------------------
# 4. Purchase order validation
# ---------------------------------------------------------

def test_no_purchase_orders_passes(active_supplier):
    result = validate_purchase_orders(
        supplier=active_supplier,
        purchase_orders=[],
    )

    assert result["status"] == "ELIGIBLE"
    assert result["po_summary"] == {
        "total": 0,
        "completed": 0,
        "incomplete": 0,
    }


def test_fully_invoiced_purchase_order_passes(
    active_supplier,
    completed_po,
):
    result = validate_purchase_orders(
        supplier=active_supplier,
        purchase_orders=[completed_po],
    )

    assert result["status"] == "ELIGIBLE"
    assert result["po_summary"]["total"] == 1
    assert result["po_summary"]["completed"] == 1
    assert result["po_summary"]["incomplete"] == 0


def test_outstanding_purchase_order_is_denied(active_supplier):
    purchase_order = {
        "po_id": "PO-TEST-002",
        "supplier_id": "SUP-TEST-001",
        "total_amount": 1000.00,
        "invoiced_amount": 600.00,
    }

    result = validate_purchase_orders(
        supplier=active_supplier,
        purchase_orders=[purchase_order],
    )

    assert result["status"] == "DENIED"
    assert result["next_step"] == "CLOSE_REQUEST"
    assert result["po_summary"]["incomplete"] == 1


def test_multiple_purchase_orders_require_all_to_be_invoiced(
    active_supplier,
    completed_po,
):
    incomplete_po = {
        "po_id": "PO-TEST-002",
        "supplier_id": "SUP-TEST-001",
        "total_amount": 500.00,
        "invoiced_amount": 400.00,
    }

    result = validate_purchase_orders(
        supplier=active_supplier,
        purchase_orders=[completed_po, incomplete_po],
    )

    assert result["status"] == "DENIED"
    assert result["po_summary"]["total"] == 2
    assert result["po_summary"]["completed"] == 1
    assert result["po_summary"]["incomplete"] == 1


def test_unavailable_purchase_order_data_requires_attention(
    active_supplier,
):
    result = validate_purchase_orders(
        supplier=active_supplier,
        purchase_orders=None,
    )

    assert result["status"] == "NEEDS_ATTENTION"
    assert result["next_step"] == "ASSIGN_SERVICE_TEAM"


def test_purchase_order_for_another_supplier_requires_attention(
    active_supplier,
):
    purchase_order = {
        "po_id": "PO-TEST-003",
        "supplier_id": "SUP-OTHER",
        "total_amount": 1000.00,
        "invoiced_amount": 1000.00,
    }

    result = validate_purchase_orders(
        supplier=active_supplier,
        purchase_orders=[purchase_order],
    )

    assert result["status"] == "NEEDS_ATTENTION"


@pytest.mark.parametrize(
    "total_amount,invoiced_amount",
    [
        (None, 100.00),
        (100.00, None),
        (-100.00, 0.00),
        (100.00, -10.00),
        (100.00, 110.00),
        ("invalid", 100.00),
    ],
)
def test_invalid_purchase_order_amounts_require_attention(
    active_supplier,
    total_amount,
    invoiced_amount,
):
    purchase_order = {
        "po_id": "PO-TEST-004",
        "supplier_id": "SUP-TEST-001",
        "total_amount": total_amount,
        "invoiced_amount": invoiced_amount,
    }

    result = validate_purchase_orders(
        supplier=active_supplier,
        purchase_orders=[purchase_order],
    )

    assert result["status"] == "NEEDS_ATTENTION"
    assert result["next_step"] == "ASSIGN_SERVICE_TEAM"


def test_requestor_does_not_receive_purchase_order_technical_details(
    active_supplier,
):
    purchase_order = {
        "po_id": "PO-TEST-005",
        "supplier_id": "SUP-TEST-001",
        "total_amount": 1000.00,
        "invoiced_amount": 500.00,
    }

    result = validate_purchase_orders(
        supplier=active_supplier,
        purchase_orders=[purchase_order],
        user_role="Requestor",
    )

    assert result["status"] == "DENIED"
    assert "technical_details" not in result


def test_service_team_receives_outstanding_amount_details(
    active_supplier,
):
    purchase_order = {
        "po_id": "PO-TEST-006",
        "supplier_id": "SUP-TEST-001",
        "total_amount": 1000.00,
        "invoiced_amount": 700.00,
    }

    result = validate_purchase_orders(
        supplier=active_supplier,
        purchase_orders=[purchase_order],
        user_role="Service Team",
    )

    assert result["status"] == "DENIED"
    assert result["technical_details"][0]["outstanding_amount"] == Decimal(
        "300.0"
    )


# ---------------------------------------------------------
# 5. Complete blocking validation
# ---------------------------------------------------------

def test_type_1_supplier_with_no_open_pos_is_eligible(
    active_supplier,
):
    active_supplier["supplier_type"] = "TYPE_1"

    result = validate_blocking_request(
        supplier=active_supplier,
        requestor_id="REQ-001",
        purchase_orders=[],
        user_role="Requestor",
    )

    assert result["status"] == "ELIGIBLE"
    assert result["approval_route"] == "AUTO_APPROVAL"
    assert result["next_step"] == "AUTO_APPROVE"


def test_type_2_supplier_with_no_open_pos_requires_service_review(
    active_supplier,
):
    active_supplier["supplier_type"] = "TYPE_2"

    result = validate_blocking_request(
        supplier=active_supplier,
        requestor_id="REQ-001",
        purchase_orders=[],
        user_role="Requestor",
    )

    assert result["status"] == "ELIGIBLE"
    assert result["approval_route"] == "SERVICE_TEAM_REVIEW"
    assert result["next_step"] == "SERVICE_TEAM_REVIEW"


def test_open_po_prevents_type_1_automatic_approval(
    active_supplier,
):
    active_supplier["supplier_type"] = "TYPE_1"

    purchase_order = {
        "po_id": "PO-TEST-007",
        "supplier_id": "SUP-TEST-001",
        "total_amount": 1000.00,
        "invoiced_amount": 800.00,
    }

    result = validate_blocking_request(
        supplier=active_supplier,
        requestor_id="REQ-001",
        purchase_orders=[purchase_order],
        user_role="Requestor",
    )

    assert result["status"] == "DENIED"
    assert "approval_route" not in result


def test_wrong_owner_is_denied_before_purchase_order_validation(
    active_supplier,
):
    result = validate_blocking_request(
        supplier=active_supplier,
        requestor_id="REQ-002",
        purchase_orders=None,
        user_role="Requestor",
    )

    assert result["status"] == "DENIED"
    assert result["next_step"] == "CLOSE_REQUEST"


def test_blocked_supplier_stops_complete_validation(
    active_supplier,
):
    active_supplier["status"] = "BLOCKED"

    result = validate_blocking_request(
        supplier=active_supplier,
        requestor_id="REQ-001",
        purchase_orders=[],
        user_role="Requestor",
    )

    assert result["status"] == "ALREADY_BLOCKED"


def test_missing_supplier_stops_complete_validation():
    result = validate_blocking_request(
        supplier=None,
        requestor_id="REQ-001",
        purchase_orders=None,
        user_role="Requestor",
    )

    assert result["status"] == "DENIED"
