import openpyxl as px
import polars as pl

from source.bootstrap.connectors.aconnector import abstractConnector
from source.helpers.errors import ExcelReadError


class ExcelLoader(abstractConnector):
    def __init__(self, file_path: str) -> None:
        self.file_path = file_path

    def load(self, params: dict = None) -> pl.LazyFrame:
        """
        Loads an Excel file and returns a Polars LazyFrame.

        Excel has no scan path (openpyxl reads the workbook row by row), so
        the sheet is materialized eagerly and wrapped lazily — a documented
        limitation: Excel sources must fit in memory.

        @param params : A dictionary containing parameters for loading the Excel file.
        @return       : A Polars LazyFrame over the loaded sheet.
        @raise ExcelReadError : If the file cannot be read.
        """
        sheet_name = params.get("sheet_name") if params else None
        hasheader = params.get("hasheader", True) if params else True
        cell_range = params.get("cell_range") if params else None
        return self.readExcelWithDataRange(sheet_name=sheet_name, cell_range=cell_range, header=hasheader).lazy()

    def readExcelWithDataRange(
        self,
        sheet_name: str = None,
        cell_range: list = None,
        header: bool = True,
    ) -> pl.DataFrame:
        """
        Reads a rectangular region of an Excel sheet and returns a Polars DataFrame.

        @param sheet_name  : Sheet to read; uses the active sheet if None.
        @param cell_range  : [(row_start, col_start), (row_end, col_end)] (1-based).
                             None reads the entire sheet.
        @param header      : When True the first row of the range is treated as column names.
        @return            : A Polars DataFrame.
        @raise ExcelReadError : If the cell_range is malformed or the file cannot be read.
        """
        if cell_range is not None and (
            len(cell_range) != 2
            or len(cell_range[0]) != 2
            or len(cell_range[1]) != 2
        ):
            raise ExcelReadError(
                "cell_range must be [(row_start, col_start), (row_end, col_end)]"
            )

        row_start = cell_range[0][0] if cell_range else 1
        col_start = cell_range[0][1] if cell_range else 1
        row_end   = cell_range[1][0] if cell_range else None
        col_end   = cell_range[1][1] if cell_range else None

        try:
            workbook = px.load_workbook(self.file_path, data_only=True)
            sheet = workbook[sheet_name] if sheet_name else workbook.active

            if header:
                headers = [
                    cell.value
                    for cell in next(
                        sheet.iter_rows(
                            min_row=row_start, max_row=row_start,
                            min_col=col_start, max_col=col_end,
                        )
                    )
                ]
                data_row_start = row_start + 1
            else:
                headers = None
                data_row_start = row_start

            data = []
            for row in sheet.iter_rows(
                min_row=data_row_start, max_row=row_end,
                min_col=col_start,      max_col=col_end,
                values_only=True,
            ):
                if headers:
                    data.append(dict(zip(headers, row, strict=False)))
                else:
                    data.append(list(row))

            if headers:
                return pl.DataFrame(data)
            return pl.DataFrame(data, orient="row", strict=False)

        except Exception as e:
            raise ExcelReadError(f"'{self.file_path}': {e}") from e

    def readExcel(self, sheet_name: str = None, hasheader: bool = True) -> pl.DataFrame:
        """
        Reads a full Excel sheet and returns a Polars DataFrame.

        @param sheet_name : Sheet to read; uses the active sheet if None.
        @param hasheader  : When True the first row is treated as column names.
        @return           : A Polars DataFrame.
        @raise ExcelReadError : If the file cannot be read.
        """
        try:
            return pl.read_excel(self.file_path, sheet_name=sheet_name, has_header=hasheader)

        except Exception as e:
            raise ExcelReadError(f"'{self.file_path}': {e}") from e

    def readExcelAllSheets(self, hasheader: bool = True) -> dict[str, pl.DataFrame]:
        """
        Reads all sheets in an Excel file and returns a dictionary of Polars DataFrames.

        @param hasheader : When True the first row of each sheet is treated as column names.
        @return          : A dictionary with sheet names as keys and Polars DataFrames as values.
        @raise ExcelReadError : If the file cannot be read.
        """
        try:
            return pl.read_excel(self.file_path, sheet_id=0, sheet_name=None, has_header=hasheader)

        except Exception as e:
            raise ExcelReadError(f"'{self.file_path}': {e}") from e

    def readExcelMetaData(self) -> dict[str, list[str]]:
        """
        Returns sheet names mapped to their header row column names.

        @return : {"SheetName": ["col1", "col2", ...], ...}
        @raise ExcelReadError : If the file cannot be read.
        """
        try:
            workbook = px.load_workbook(self.file_path, data_only=True)
            result = {}
            for name in workbook.sheetnames:
                ws = workbook[name]
                first_row = next(ws.iter_rows(min_row=1, max_row=1), None)
                result[name] = [cell.value for cell in first_row] if first_row else []
            return result
        except Exception as e:
            raise ExcelReadError(f"'{self.file_path}': {e}") from e
