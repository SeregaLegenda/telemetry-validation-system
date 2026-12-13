import csv
import io
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from export_data import export_csv, format_measurement
from import_wells import COLUMNS, import_wells, read_wells


class TestWellsImport(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / "wells.csv"

    def write_rows(self, *rows):
        with self.path.open("w", encoding="utf-8-sig", newline="") as file:
            writer = csv.writer(file, delimiter=";")
            writer.writerow(COLUMNS)
            writer.writerows(rows)

    def test_valid_file(self):
        self.write_rows((1, "Скважина 101", "Куст 1", "active"))
        self.assertEqual(read_wells(self.path), [(1, "Скважина 101", "Куст 1", "active")])

    def test_extra_separator(self):
        self.path.write_text(";".join(COLUMNS) + "\n1;Скважина;101;Куст;active\n",
                             encoding="utf-8-sig")
        with self.assertRaisesRegex(ValueError, "ожидается 4 поля"):
            read_wells(self.path)

    def test_quoted_separator(self):
        self.write_rows((1, "Скважина;101", "Куст", "active"))
        with self.assertRaisesRegex(ValueError, "недопустимый символ"):
            read_wells(self.path)

    def test_invalid_ids(self):
        for value in ("", "0", "-1", "abc", "2147483648"):
            with self.subTest(value=value):
                self.write_rows((value, "Скважина", "Куст", "active"))
                with self.assertRaisesRegex(ValueError, "well_id"):
                    read_wells(self.path)

    def test_duplicate_id(self):
        self.write_rows((1, "Скважина 1", "Куст", "active"),
                        (1, "Скважина 2", "Куст", "active"))
        with self.assertRaisesRegex(ValueError, "повтор well_id"):
            read_wells(self.path)

    def test_duplicate_name(self):
        self.write_rows((1, "Скважина", "Куст", "active"),
                        (2, "скважина", "Куст", "active"))
        with self.assertRaisesRegex(ValueError, "повтор названия"):
            read_wells(self.path)

    def test_invalid_file_never_connects(self):
        self.write_rows(("", "Скважина", "Куст", "active"))
        with patch("import_wells.get_connection") as connect:
            with self.assertRaises(ValueError):
                import_wells(self.path)
            connect.assert_not_called()

    def test_database_duplicate_rolls_back(self):
        self.write_rows((1, "Скважина 1", "Куст", "active"),
                        (2, "Скважина 2", "Куст", "active"))
        connection = Mock()
        cursor = connection.cursor.return_value
        cursor.fetchone.side_effect = [None, (1,), (3,)]
        with patch("import_wells.get_connection", return_value=connection):
            with self.assertRaisesRegex(ValueError, "уже занято"):
                import_wells(self.path)
        connection.rollback.assert_called_once()
        connection.commit.assert_not_called()
        connection.close.assert_called_once()


class TestTelemetryExport(unittest.TestCase):
    def test_measurement_format(self):
        self.assertEqual(format_measurement(12.34567), "12.3457")
        self.assertEqual(format_measurement(-12.34565), "-12.3457")
        self.assertIsNone(format_measurement(None))
        self.assertIsNone(format_measurement(10**12))
        self.assertIsNone(format_measurement(-10**12))
        self.assertIsNone(format_measurement(float("inf")))

    def test_large_value_does_not_break_csv(self):
        cursor = Mock()
        cursor.description = [(name,) for name in ("telemetry_id", "well_id", "recorded_at",
                              "pressure", "flow_rate", "temperature", "quality_status")]
        cursor.fetchall.return_value = [(1, 1, "2026-12-13 12:00:00", 10**12, 72.0, 60.0,
                                          "INVALID"),
                                         (2, 1, "2026-12-13 12:01:00", 12.0, 72.0, 60.0,
                                          "VALID")]
        with tempfile.TemporaryDirectory() as directory:
            output = io.StringIO()
            with redirect_stdout(output):
                export_csv(cursor, "telemetry.csv", "SELECT ...", Path(directory))
            with (Path(directory) / "telemetry.csv").open(encoding="utf-8-sig", newline="") as f:
                rows = list(csv.DictReader(f, delimiter=";"))
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["pressure"], "")
        self.assertEqual(rows[0]["quality_status"], "INVALID")
        self.assertEqual(rows[1]["pressure"], "12.0000")
        self.assertIn("вне формата 1С", output.getvalue())


if __name__ == "__main__":
    unittest.main()
