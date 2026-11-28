"""Read-only MCP tools for supplier investigation."""

from src.config.settings import DATA_DIR
from src.data.excel_reader import ExcelReader


reader = ExcelReader(DATA_DIR)

SUPPLIER_COLUMNS = [
    "supplier_id",
    "supplier_name",
    "country",
    "supplier_type",
    "status",
    "created_by",
    "created_at",
]

PURCHASE_ORDER_COLUMNS = [
    "po_id",
    "supplier_id",
    "total_amount",
    "invoiced_amount",
]


def list_suppliers() -> list[dict]:
    """Retrieve all suppliers for selection in the application."""

    return reader.read(
        "suppliers.xlsx",
        SUPPLIER_COLUMNS,
    )


def get_supplier(supplier_id: str) -> dict | None:
    """Retrieve a supplier using its unique identifier."""

    suppliers = reader.read(
        "suppliers.xlsx",
        SUPPLIER_COLUMNS,
    )

    for supplier in suppliers:
        if supplier["supplier_id"] == supplier_id:
            return supplier

    return None


def get_purchase_orders(supplier_id: str) -> list[dict]:
    """Retrieve all purchase orders belonging to a supplier."""

    purchase_orders = reader.read(
        "purchase_orders.xlsx",
        PURCHASE_ORDER_COLUMNS,
    )

    return [
        purchase_order
        for purchase_order in purchase_orders
        if purchase_order["supplier_id"] == supplier_id
    ]


def check_supplier_data(supplier_id: str) -> dict:
    """Check the completeness and validity of supplier master data."""

    supplier = get_supplier(supplier_id)

    if supplier is None:
        return {
            "valid": False,
            "supplier_id": supplier_id,
            "issues": ["Supplier record not found."],
        }

    issues = []

    required_fields = [
        "supplier_id",
        "supplier_name",
        "country",
        "supplier_type",
        "status",
        "created_by",
        "created_at",
    ]

    for field in required_fields:
        value = supplier.get(field)

        if value is None or (
            isinstance(value, str) and not value.strip()
        ):
            issues.append(f"Missing required field: {field}.")

    if supplier.get("supplier_type") not in ("TYPE_1", "TYPE_2"):
        issues.append("Supplier type is missing or invalid.")

    if supplier.get("status") not in (
        "ACTIVE",
        "INACTIVE",
        "BLOCKED",
    ):
        issues.append("Supplier status is missing or invalid.")

    return {
        "valid": not issues,
        "supplier_id": supplier_id,
        "issues": issues,
    }
