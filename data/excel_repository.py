
from pathlib import Path
from typing import Any

from openpyxl import load_workbook


class ExcelRepository:
    """Centralized access to Excel-based application data."""

    def __init__(self, data_directory: Path):
        self.data_directory = Path(data_directory)

        if not self.data_directory.exists():
            raise FileNotFoundError(
                f"Data directory not found: {self.data_directory}"
            )

        if not self.data_directory.is_dir():
            raise NotADirectoryError(
                f"Expected a directory: {self.data_directory}"
            )

    def read_records(
        self,
        filename: str,
        expected_columns: list[str],
    ) -> list[dict[str, Any]]:
        """Read workbook records as dictionaries."""

        path = self.data_directory / filename

        if not path.exists():
            raise FileNotFoundError(
                f"Workbook not found: {path}"
            )

        workbook = load_workbook(
            path,
            read_only=True,
            data_only=True,
        )

        try:
            worksheet = workbook.active
            rows = worksheet.iter_rows(values_only=True)

            headers = next(rows, None)

            if headers is None:
                raise ValueError(
                    f"Workbook has no header row: {filename}"
                )

            headers = list(headers)

            if headers != expected_columns:
                raise ValueError(
                    f"Invalid columns in {filename}. "
                    f"Expected {expected_columns}, "
                    f"found {headers}"
                )

            return [
                dict(zip(headers, row))
                for row in rows
            ]

        finally:
            workbook.close()

    def append_record(
        self,
        filename: str,
        expected_columns: list[str],
        record: dict[str, Any],
    ) -> None:
        """Append one record without changing existing records."""

        if set(record.keys()) != set(expected_columns):
            raise ValueError(
                "Record fields do not match workbook columns."
            )

        path = self.data_directory / filename

        if not path.exists():
            raise FileNotFoundError(
                f"Workbook not found: {path}"
            )

        workbook = load_workbook(path)

        try:
            worksheet = workbook.active

            headers = [
                cell.value
                for cell in worksheet[1]
            ]

            if headers != expected_columns:
                raise ValueError(
                    f"Invalid columns in {filename}. "
                    f"Expected {expected_columns}, "
                    f"found {headers}"
                )

            worksheet.append([
                record[column]
                for column in expected_columns
            ])

            workbook.save(path)

        finally:
            workbook.close()

    def update_record(
        self,
        filename: str,
        expected_columns: list[str],
        identifier_column: str,
        identifier_value: Any,
        updates: dict[str, Any],
    ) -> None:
        """Update an existing record using its unique identifier."""

        if identifier_column not in expected_columns:
            raise ValueError(
                f"Unknown identifier column: {identifier_column}"
            )

        if not updates:
            raise ValueError("No updates provided.")

        if not set(updates).issubset(expected_columns):
            raise ValueError(
                "Updates contain unknown columns."
            )

        if identifier_column in updates:
            raise ValueError(
                "The record identifier cannot be changed."
            )

        path = self.data_directory / filename

        if not path.exists():
            raise FileNotFoundError(
                f"Workbook not found: {path}"
            )

        workbook = load_workbook(path)

        try:
            worksheet = workbook.active

            headers = [
                cell.value
                for cell in worksheet[1]
            ]

            if headers != expected_columns:
                raise ValueError(
                    f"Invalid columns in {filename}. "
                    f"Expected {expected_columns}, "
                    f"found {headers}"
                )

            identifier_index = (
                expected_columns.index(identifier_column) + 1
            )

            matching_rows = [
                row_number
                for row_number in range(
                    2,
                    worksheet.max_row + 1,
                )
                if worksheet.cell(
                    row=row_number,
                    column=identifier_index,
                ).value == identifier_value
            ]

            if len(matching_rows) != 1:
                raise ValueError(
                    f"Expected exactly one record with "
                    f"{identifier_column}={identifier_value}; "
                    f"found {len(matching_rows)}."
                )

            row_number = matching_rows[0]

            for column_name, value in updates.items():
                column_index = (
                    expected_columns.index(column_name) + 1
                )

                worksheet.cell(
                    row=row_number,
                    column=column_index,
                    value=value,
                )

            workbook.save(path)

        finally:
            workbook.close()
    