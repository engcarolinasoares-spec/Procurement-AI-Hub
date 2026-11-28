from collections import Counter
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path
import random

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter


# --------------------------------------------------
# Configuration
# --------------------------------------------------

DATA_DIR = Path(__file__).resolve().parent
RANDOM_SEED = 42

random.seed(RANDOM_SEED)

BASE_DATE = datetime(2026, 1, 1)

COUNTRIES = [
    "Portugal",
    "Spain",
    "France",
    "Germany",
    "Italy",
    "Netherlands",
    "Belgium",
]

SUPPLIER_NAMES = [
    "Alpha Supplies Ltd",
    "Beta Industrial Solutions",
    "Gamma Trading GmbH",
    "Delta Logistics SA",
    "Epsilon Technologies",
    "Zeta Components BV",
    "Eta Manufacturing SL",
    "Theta Services SRL",
    "Iota Distribution SAS",
    "Kappa Equipment GmbH",
    "Lambda Materials SA",
    "Mu Engineering BV",
    "Nu Industrial Group",
    "Xi Procurement Solutions",
    "Omicron Parts SL",
    "Pi Technical Services",
    "Rho Commercial SA",
    "Sigma Industrial BV",
    "Tau Systems GmbH",
    "Upsilon Trading SL",
    "Phi Components SA",
    "Chi Logistics BV",
    "Psi Manufacturing GmbH",
    "Omega Supplies SL",
    "Atlas Industrial SA",
    "Apex Technical GmbH",
    "Nova Distribution BV",
    "Orion Materials SL",
    "Vertex Engineering SA",
    "Horizon Services GmbH",
    "Pioneer Components BV",
    "Summit Trading SL",
    "Cobalt Industrial SA",
    "Meridian Supplies GmbH",
    "Sterling Logistics BV",
    "Everest Technologies SL",
    "Fusion Manufacturing SA",
    "Quantum Equipment GmbH",
    "Nexus Materials BV",
    "Vector Industrial SL",
    "Crescent Services SA",
    "Radiant Components GmbH",
    "Vanguard Trading BV",
    "Terra Engineering SL",
    "Pinnacle Supplies SA",
    "Horizon Industrial GmbH",
    "Keystone Logistics BV",
    "Spectrum Technologies SL",
    "Continental Materials SA",
    "BluePeak Solutions GmbH",
]


# --------------------------------------------------
# Excel workbook utilities
# --------------------------------------------------

def save_workbook(filename, headers, records):
    """Create and save a formatted Excel workbook."""

    path = DATA_DIR / filename

    if path.exists():
        raise FileExistsError(
            f"{path} already exists. "
            "The generator will not overwrite existing files."
        )

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = filename.replace(".xlsx", "")

    sheet.append(headers)

    for record in records:
        sheet.append(record)

    # Format header
    header_fill = PatternFill(
        fill_type="solid",
        fgColor="1F4E78",
    )

    for cell in sheet[1]:
        cell.font = Font(
            bold=True,
            color="FFFFFF",
        )
        cell.fill = header_fill

    # Adjust column widths
    for column_cells in sheet.columns:
        max_length = max(
            len(str(cell.value or ""))
            for cell in column_cells
        )
        column_letter = get_column_letter(
            column_cells[0].column
        )
        sheet.column_dimensions[column_letter].width = (
            max_length + 3
        )

    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = sheet.dimensions

    workbook.save(path)

    print(f"Created: {path.name} ({len(records)} records)")


# --------------------------------------------------
# Users
# --------------------------------------------------

def generate_users():
    users = []

    for number in range(1, 6):
        users.append([
            f"REQ-{number:03d}",
            f"Requestor {number:03d}",
            "REQUESTOR",
            True,
        ])

    for number in range(1, 3):
        users.append([
            f"ST-{number:03d}",
            f"Service Team {number:03d}",
            "SERVICE_TEAM",
            True,
        ])

    return users


# --------------------------------------------------
# Suppliers
# --------------------------------------------------

def generate_suppliers():
    supplier_types = (
        ["TYPE_1"] * 25
        + ["TYPE_2"] * 25
    )

    supplier_statuses = (
        ["ACTIVE"] * 35
        + ["INACTIVE"] * 10
        + ["BLOCKED"] * 5
    )

    random.shuffle(supplier_types)
    random.shuffle(supplier_statuses)

    suppliers = []

    for number in range(50):
        supplier_id = f"SUP-{1001 + number}"

        created_by_number = random.randint(1, 5)
        created_by = f"REQ-{created_by_number:03d}"

        created_at = (
            BASE_DATE
            + timedelta(days=random.randint(0, 300))
        )

        suppliers.append([
            supplier_id,
            SUPPLIER_NAMES[number],
            random.choice(COUNTRIES),
            supplier_types[number],
            supplier_statuses[number],
            created_by,
            created_at,
        ])

    return suppliers


# --------------------------------------------------
# Purchase orders
# --------------------------------------------------

def generate_purchase_orders(suppliers):
    supplier_ids = [
        supplier[0]
        for supplier in suppliers
    ]

    # Exactly:
    # 10 suppliers with zero POs
    # 20 suppliers with one PO
    # 20 suppliers with multiple POs
    shuffled_ids = supplier_ids.copy()
    random.shuffle(shuffled_ids)

    no_po_suppliers = shuffled_ids[:10]
    one_po_suppliers = shuffled_ids[10:30]
    multiple_po_suppliers = shuffled_ids[30:]

    po_supplier_ids = []

    # One PO for each of 20 suppliers
    po_supplier_ids.extend(one_po_suppliers)

    # At least two POs for each of 20 suppliers
    for supplier_id in multiple_po_suppliers:
        po_supplier_ids.extend([supplier_id, supplier_id])

    # Remaining 40 POs distributed among multiple-PO suppliers
    for _ in range(40):
        po_supplier_ids.append(
            random.choice(multiple_po_suppliers)
        )

    random.shuffle(po_supplier_ids)

    purchase_orders = []

    for number, supplier_id in enumerate(
        po_supplier_ids,
        start=5001,
    ):
        total_amount = Decimal(
            random.randrange(1000, 50001, 100)
        )

        invoicing_scenario = random.choices(
            population=[
                "FULLY_INVOICED",
                "PARTIALLY_INVOICED",
            ],
            weights=[60, 40],
            k=1,
        )[0]

        if invoicing_scenario == "FULLY_INVOICED":
            invoiced_amount = total_amount
        else:
            invoiced_percentage = Decimal(
                random.randint(10, 90)
            ) / Decimal("100")

            invoiced_amount = (
                total_amount * invoiced_percentage
            ).quantize(Decimal("0.01"))

        purchase_orders.append([
            f"PO-{number}",
            supplier_id,
            float(total_amount),
            float(invoiced_amount),
        ])

    return purchase_orders, no_po_suppliers, one_po_suppliers, multiple_po_suppliers


# --------------------------------------------------
# Empty workflow workbooks
# --------------------------------------------------

def empty_workbook_records():
    return []


# --------------------------------------------------
# Dataset validation
# --------------------------------------------------

def validate_dataset(
    users,
    suppliers,
    purchase_orders,
    no_po_suppliers,
    one_po_suppliers,
    multiple_po_suppliers,
):
    assert len(users) == 7
    assert len(suppliers) == 50
    assert len(purchase_orders) == 100

    assert Counter(
        supplier[3] for supplier in suppliers
    ) == {
        "TYPE_1": 25,
        "TYPE_2": 25,
    }

    assert Counter(
        supplier[4] for supplier in suppliers
    ) == {
        "ACTIVE": 35,
        "INACTIVE": 10,
        "BLOCKED": 5,
    }

    assert len(no_po_suppliers) == 10
    assert len(one_po_suppliers) == 20
    assert len(multiple_po_suppliers) == 20

    user_ids = {
        user[0]
        for user in users
        if user[2] == "REQUESTOR"
    }

    supplier_ids = {
        supplier[0]
        for supplier in suppliers
    }

    for supplier in suppliers:
        assert supplier[5] in user_ids

    for po in purchase_orders:
        assert po[1] in supplier_ids
        assert po[2] >= 0
        assert po[3] >= 0
        assert po[3] <= po[2]

    po_counts = Counter(
        po[1] for po in purchase_orders
    )

    assert all(
        po_counts[supplier_id] == 0
        for supplier_id in no_po_suppliers
    )

    assert all(
        po_counts[supplier_id] == 1
        for supplier_id in one_po_suppliers
    )

    assert all(
        po_counts[supplier_id] >= 2
        for supplier_id in multiple_po_suppliers
    )

    print("\nAll dataset consistency checks passed.")


# --------------------------------------------------
# Main
# --------------------------------------------------

def main():
    print("Generating Procurement AI Hub synthetic data...")
    print(f"Random seed: {RANDOM_SEED}\n")

    users = generate_users()
    suppliers = generate_suppliers()

    (
        purchase_orders,
        no_po_suppliers,
        one_po_suppliers,
        multiple_po_suppliers,
    ) = generate_purchase_orders(suppliers)

    validate_dataset(
        users,
        suppliers,
        purchase_orders,
        no_po_suppliers,
        one_po_suppliers,
        multiple_po_suppliers,
    )

    save_workbook(
        "users.xlsx",
        [
            "user_id",
            "display_name",
            "role",
            "is_active",
        ],
        users,
    )

    save_workbook(
        "suppliers.xlsx",
        [
            "supplier_id",
            "supplier_name",
            "country",
            "supplier_type",
            "status",
            "created_by",
            "created_at",
        ],
        suppliers,
    )

    save_workbook(
        "purchase_orders.xlsx",
        [
            "po_id",
            "supplier_id",
            "total_amount",
            "invoiced_amount",
        ],
        purchase_orders,
    )

    save_workbook(
        "blocking_requests.xlsx",
        [
            "request_id",
            "supplier_id",
            "requestor_id",
            "submitted_at",
            "status",
            "updated_at",
        ],
        empty_workbook_records(),
    )

    save_workbook(
        "approvals.xlsx",
        [
            "approval_id",
            "request_id",
            "approver_id",
            "decision",
            "decision_at",
            "rejection_reason",
        ],
        empty_workbook_records(),
    )

    save_workbook(
        "audit_log.xlsx",
        [
            "event_id",
            "request_id",
            "event_type",
            "actor_id",
            "event_at",
            "previous_status",
            "new_status",
            "details",
        ],
        empty_workbook_records(),
    )

    print("\nSynthetic dataset generated successfully.")


if __name__ == "__main__":
    main()
