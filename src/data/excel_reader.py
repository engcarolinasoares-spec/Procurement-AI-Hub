from pathlib import Path
from typing import Any

from openpyxl import load_workbook


class ExcelReader:
    """Read records from the project's Excel workbooks."""

    def __init__(self, data_directory: Path):
        self.data_directory = Path(data_directory)

    def read(
        self,
        filename: str,
        expected_columns: list[str],
    ) -> list[dict[str, Any]]:
        """Read workbook records and return them as dictionaries."""

        path = self.data_directory / filename

        if not path.exists():
            raise FileNotFoundError(
                f"Workbook not found: {filename}"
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
                    f"Expected {expected_columns}, found {headers}"
                )

            return [
                dict(zip(headers, row))
                for row in rows
            ]

        finally:
            workbook.close()
