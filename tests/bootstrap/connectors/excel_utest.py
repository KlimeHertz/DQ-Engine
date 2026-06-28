import os
import shutil
import tempfile
import unittest

import openpyxl
import polars as pl

from source.helpers.errors import errors
from source.bootstrap.connectors.excel import ExcelLoader


def make_excel(path: str, sheets: dict) -> str:
    """
    Creates an Excel file at path.
    sheets = {"SheetName": [[row1_col1, ...], [row2_col1, ...], ...]}
    """
    wb = openpyxl.Workbook()
    first = True
    for name, rows in sheets.items():
        ws = wb.active if first else wb.create_sheet(name)
        ws.title = name
        first = False
        for row in rows:
            ws.append(row)
    wb.save(path)
    return path


class TestReadExcelWithDataRange(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        self.path = os.path.join(self.tmpdir, "test.xlsx")
        make_excel(self.path, {
            "Sheet1": [
                ["name",  "age", "city"],
                ["Alice", 30,    "NYC"],
                ["Bob",   25,    "LA"],
                ["Carol", 35,    "Chicago"],
            ]
        })

    def tearDown(self):
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    # --- happy path ---

    def test_full_sheet_with_header_returns_dataframe(self):
        result = ExcelLoader(self.path).readExcelWithDataRange()
        self.assertIsInstance(result, pl.DataFrame)

    def test_full_sheet_with_header_shape(self):
        result = ExcelLoader(self.path).readExcelWithDataRange()
        self.assertEqual(result.shape, (3, 3))

    def test_full_sheet_with_header_column_names(self):
        result = ExcelLoader(self.path).readExcelWithDataRange()
        self.assertEqual(result.columns, ["name", "age", "city"])

    def test_full_sheet_with_header_values(self):
        result = ExcelLoader(self.path).readExcelWithDataRange()
        self.assertEqual(result["name"].to_list(), ["Alice", "Bob", "Carol"])
        self.assertEqual(result["age"].to_list(), [30, 25, 35])

    def test_full_sheet_without_header_includes_all_rows(self):
        result = ExcelLoader(self.path).readExcelWithDataRange(header=False)
        self.assertIsInstance(result, pl.DataFrame)
        self.assertEqual(result.shape[0], 4)  # all 4 rows, no header consumed

    def test_cell_range_with_header_column_names(self):
        # cols 1-2, rows 1-3; row 1 is header
        result = ExcelLoader(self.path).readExcelWithDataRange(
            cell_range=[(1, 1), (3, 2)], header=True
        )
        self.assertIsInstance(result, pl.DataFrame)
        self.assertEqual(result.columns, ["name", "age"])

    def test_cell_range_with_header_row_count(self):
        result = ExcelLoader(self.path).readExcelWithDataRange(
            cell_range=[(1, 1), (3, 2)], header=True
        )
        self.assertEqual(result.shape[0], 2)  # rows 2-3 are data

    def test_cell_range_without_header_row_count(self):
        result = ExcelLoader(self.path).readExcelWithDataRange(
            cell_range=[(2, 1), (4, 2)], header=False
        )
        self.assertIsInstance(result, pl.DataFrame)
        self.assertEqual(result.shape[0], 3)

    def test_header_comes_from_range_start_not_row1(self):
        """Header row must be the first row of the range, not always row 1."""
        path = os.path.join(self.tmpdir, "offset.xlsx")
        make_excel(path, {
            "Sheet1": [
                ["wrong1", "wrong2"],   # row 1 — outside the range
                ["name",   "age"],      # row 2 — range starts here → header
                ["Alice",  30],         # row 3
                ["Bob",    25],         # row 4
            ]
        })
        result = ExcelLoader(path).readExcelWithDataRange(
            cell_range=[(2, 1), (4, 2)], header=True
        )
        self.assertIsInstance(result, pl.DataFrame)
        self.assertEqual(result.columns, ["name", "age"])
        self.assertEqual(result["name"].to_list(), ["Alice", "Bob"])

    def test_named_sheet_returns_dataframe(self):
        result = ExcelLoader(self.path).readExcelWithDataRange(sheet_name="Sheet1")
        self.assertIsInstance(result, pl.DataFrame)
        self.assertEqual(result.columns, ["name", "age", "city"])

    # --- failure cases ---

    def test_nonexistent_file_returns_error(self):
        result = ExcelLoader("/nonexistent/file.xlsx").readExcelWithDataRange()
        self.assertIsInstance(result, errors)

    def test_nonexistent_sheet_returns_error(self):
        result = ExcelLoader(self.path).readExcelWithDataRange(sheet_name="NoSuchSheet")
        self.assertIsInstance(result, errors)

    def test_invalid_cell_range_too_few_points_returns_error(self):
        result = ExcelLoader(self.path).readExcelWithDataRange(cell_range=[(1, 1)])
        self.assertIsInstance(result, errors)

    def test_invalid_cell_range_bad_inner_length_returns_error(self):
        result = ExcelLoader(self.path).readExcelWithDataRange(
            cell_range=[(1, 2, 3), (4, 5)]
        )
        self.assertIsInstance(result, errors)


class TestReadExcel(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        self.path = os.path.join(self.tmpdir, "test.xlsx")
        make_excel(self.path, {
            "Data": [
                ["id", "value"],
                [1,    "alpha"],
                [2,    "beta"],
            ]
        })

    def tearDown(self):
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def test_returns_dataframe(self):
        result = ExcelLoader(self.path).readExcel()
        self.assertIsInstance(result, pl.DataFrame)

    def test_column_names_with_header(self):
        result = ExcelLoader(self.path).readExcel(hasheader=True)
        self.assertIn("id", result.columns)
        self.assertIn("value", result.columns)

    def test_shape_with_header(self):
        result = ExcelLoader(self.path).readExcel(hasheader=True)
        self.assertEqual(result.shape, (2, 2))

    def test_without_header_includes_all_rows(self):
        result = ExcelLoader(self.path).readExcel(hasheader=False)
        self.assertIsInstance(result, pl.DataFrame)
        self.assertEqual(result.shape[0], 3)  # all 3 rows, no header consumed

    def test_named_sheet_returns_dataframe(self):
        result = ExcelLoader(self.path).readExcel(sheet_name="Data")
        self.assertIsInstance(result, pl.DataFrame)

    def test_nonexistent_sheet_returns_error(self):
        result = ExcelLoader(self.path).readExcel(sheet_name="NoSuchSheet")
        self.assertIsInstance(result, errors)

    def test_nonexistent_file_returns_error(self):
        result = ExcelLoader("/nonexistent/file.xlsx").readExcel()
        self.assertIsInstance(result, errors)


class TestReadExcelAllSheets(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        self.path = os.path.join(self.tmpdir, "multi.xlsx")
        make_excel(self.path, {
            "Sales": [
                ["region", "amount"],
                ["North",  100],
                ["South",  200],
            ],
            "Costs": [
                ["category", "amount"],
                ["HR",       50],
                ["IT",       75],
            ],
        })

    def tearDown(self):
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def test_returns_dict(self):
        result = ExcelLoader(self.path).readExcelAllSheets()
        self.assertIsInstance(result, dict)

    def test_dict_keys_are_sheet_names(self):
        result = ExcelLoader(self.path).readExcelAllSheets()
        self.assertIn("Sales", result)
        self.assertIn("Costs", result)

    def test_each_value_is_dataframe(self):
        result = ExcelLoader(self.path).readExcelAllSheets()
        for df in result.values():
            self.assertIsInstance(df, pl.DataFrame)

    def test_sales_sheet_column_names(self):
        result = ExcelLoader(self.path).readExcelAllSheets()
        self.assertIn("region", result["Sales"].columns)
        self.assertIn("amount", result["Sales"].columns)

    def test_costs_sheet_column_names(self):
        result = ExcelLoader(self.path).readExcelAllSheets()
        self.assertIn("category", result["Costs"].columns)

    def test_sales_sheet_row_count(self):
        result = ExcelLoader(self.path).readExcelAllSheets()
        self.assertEqual(result["Sales"].shape[0], 2)

    def test_without_header_returns_dict(self):
        result = ExcelLoader(self.path).readExcelAllSheets(hasheader=False)
        self.assertIsInstance(result, dict)

    def test_nonexistent_file_returns_error(self):
        result = ExcelLoader("/nonexistent/file.xlsx").readExcelAllSheets()
        self.assertIsInstance(result, errors)


if __name__ == "__main__":
    unittest.main()
