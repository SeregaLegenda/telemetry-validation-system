import csv
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from quality_report import error_parameters, export_report, load_report, parse_period, summarize


class TestQualityReport(unittest.TestCase):
    def setUp(self):
        self.rows = [
            (1, 1, "A", datetime(2026, 12, 12, 1), "VALID", None, None, None),
            (2, 1, "A", datetime(2026, 12, 12, 2), "NORMALIZED", None, None, None),
            (3, 1, "A", datetime(2026, 12, 13, 1), "INVALID", 10, "MISSING_VALUE", "pressure"),
            (3, 1, "A", datetime(2026, 12, 13, 1), "INVALID", 11, "OUT_OF_RANGE", "flow_rate"),
            (4, 2, "B", datetime(2026, 12, 13, 2), None, None, None, None),
        ]

    def test_counts_not_duplicated(self):
        report = summarize(self.rows)
        self.assertEqual(report.wells[0][4:], (3, 1, 1, 1, 0, 0, 0, 66.67, 2))
        self.assertEqual(report.wells[1][10:], (1, 0.0, 0))
        self.assertEqual(sum(row[-1] for row in report.violations), 2)

    def test_daily_breakdown(self):
        report = summarize(self.rows)
        self.assertEqual([row[2] for row in report.days],
                         ["2026-12-12", "2026-12-13", "2026-12-13"])
        self.assertEqual([row[5] for row in report.days], [2, 1, 1])

    def test_parameters(self):
        self.assertEqual(error_parameters("Низкое давление при значительном дебите"),
                         "Давление + Дебит")
        self.assertEqual(error_parameters("Неизвестная единица температуры: X"), "Температура")
        self.assertEqual(error_parameters("Все параметры равны нулю"),
                         "Давление + Дебит + Температура")
        self.assertEqual(error_parameters("?"), "Не определён")

    def test_period(self):
        self.assertEqual(parse_period("2026-12-12", "2026-12-13"),
                         (datetime(2026, 12, 12), datetime(2026, 12, 14)))
        self.assertEqual(parse_period(), (None, None))
        for start, end in [("x", ""), ("2026-12-13", "2026-12-12"), ("", "9999-12-31")]:
            with self.assertRaises(ValueError):
                parse_period(start, end)

    def test_query_parameters_and_close(self):
        with patch("quality_report.get_connection") as connect:
            connection = connect.return_value
            cursor = connection.cursor.return_value
            cursor.fetchall.return_value = self.rows
            report = load_report("2026-12-12", "2026-12-13")
            self.assertEqual(len(report.wells), 2)
            args = cursor.execute.call_args.args
            self.assertIn("r.recorded_at >= ?", args[0])
            self.assertIn("r.recorded_at < ?", args[0])
            self.assertEqual(args[1:], (datetime(2026, 12, 12), datetime(2026, 12, 14)))
            connection.close.assert_called_once()

    def test_export_and_empty(self):
        with tempfile.TemporaryDirectory() as folder:
            paths = export_report(summarize(self.rows, "2026-12-12", "2026-12-13"), Path(folder))
            self.assertEqual(len(paths), 3)
            with paths[0].open(encoding="utf-8-sig", newline="") as file:
                rows = list(csv.DictReader(file, delimiter=";"))
            self.assertEqual(rows[0]["total"], "3")
            self.assertEqual(rows[0]["filter_start_utc"], "2026-12-12")
            for path in export_report(summarize([]), Path(folder)):
                self.assertEqual(len(path.read_text(encoding="utf-8-sig").splitlines()), 1)
