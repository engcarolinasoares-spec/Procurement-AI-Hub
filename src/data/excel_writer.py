from pathlib import Path
from typing import Any

from openpyxl import load_workbook


class ExcelWriter:
    """Append and update records in the project's Excel workbooks."""

    AUDIT_FILENAME = "audit_log.xlsx"

    def __init__(self, data_directory: Path):
        self.data_directory = Path(data_directory)

    def append(
        self,
        filename: str,
        expected_columns: list[str],
        record: dict[str, Any],
    ) -> None:
        """Append a new record to a workbook."""

        if set(record.keys()) != set(expected_columns):
            raise ValueError("Record fields do not match workbook columns.")

        path = self.data_directory / filename

        if not path.exists():
            raise FileNotFoundError(f"Workbook not found: {filename}")

        workbook = load_workbook(path)

        try:
            worksheet = workbook.active
            headers = [cell.value for cell in worksheet[1]]

            if headers != expected_columns:
                raise ValueError(f"Invalid columns in {filename}.")

            worksheet.append([
                record[column] for column in expected_columns
            ])

            workbook.save(path)

        finally:
            workbook.close()

    def update(
        self,
        filename: str,
        expected_columns: list[str],
        identifier_column: str,
        identifier_value: Any,
        updates: dict[str, Any],
    ) -> None:
        """Update an existing record using its unique identifier."""

        if filename == self.AUDIT_FILENAME:
            raise PermissionError("Audit records cannot be updated.")

        if identifier_column not in expected_columns:
            raise ValueError("Invalid identifier column.")

        if not updates:
            raise ValueError("No updates provided.")

        if not set(updates).issubset(expected_columns):
            raise ValueError("Updates contain unknown columns.")

        if identifier_column in updates:
            raise ValueError("The record identifier cannot be changed.")

        path = self.data_directory / filename

        if not path.exists():
            raise FileNotFoundError(f"Workbook not found: {filename}")

        workbook = load_workbook(path)

        try:
            worksheet = workbook.active
            headers = [cell.value for cell in worksheet[1]]

            if headers != expected_columns:
                raise ValueError(f"Invalid columns in {filename}.")

            identifier_index = expected_columns.index(identifier_column) + 1

            matching_rows = [
                row_number
                for row_number in range(2, worksheet.max_row + 1)
                if worksheet.cell(
                    row=row_number,
                    column=identifier_index,
                ).value == identifier_value
            ]

            if len(matching_rows) != 1:
                raise ValueError(
                    f"Expected exactly one matching record; "
                    f"found {len(matching_rows)}."
                )

            row_number = matching_rows[0]

            for column, value in updates.items():
                column_index = expected_columns.index(column) + 1
                worksheet.cell(
                    row=row_number,
                    column=column_index,
                    value=value,
                )

            workbook.save(path)

        finally:
            workbook.close()
