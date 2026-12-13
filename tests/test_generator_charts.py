import random
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from generator import build_readings
from normalizer import normalize_flow, normalize_pressure, normalize_temperature
from telemetry_charts import build_figure, prepare_series


class TestGenerator(unittest.TestCase):
    def setUp(self):
        self.end = datetime(2026, 12, 13, 12, 0, tzinfo=timezone.utc)
        self.rows = build_readings([1, 2, 3, 4, 5], rng=random.Random(42), end=self.end)

    def test_time_spacing(self):
        times = [row[7] for row in self.rows]
        self.assertEqual(len(set(times)), 20)
        self.assertEqual(times[-1], self.end.replace(tzinfo=None))
        self.assertTrue(all(b - a == timedelta(minutes=15) for a, b in zip(times, times[1:])))

    def test_wells_and_count(self):
        self.assertEqual(len(self.rows), 20)
        self.assertEqual({row[0] for row in self.rows}, {1, 2, 3, 4, 5})

    def test_converted_units(self):
        row = self.rows[1]
        self.assertEqual((row[2], row[4], row[6]), ("bar", "l/day", "F"))
        self.assertTrue(10 <= normalize_pressure(row[1], row[2]) <= 15)
        self.assertTrue(70 <= normalize_flow(row[3], row[4]) <= 100)
        self.assertTrue(50 <= normalize_temperature(row[5], row[6]) <= 70)
        self.assertEqual((self.rows[2][2], self.rows[2][6]), ("kPa", "K"))

    def test_anomaly_scenarios(self):
        self.assertIsNone(self.rows[3][1])
        self.assertEqual(self.rows[4][1], -5)
        self.assertEqual(self.rows[5][1:5], (30.0, "MPa", 0.001, "m3/day"))
        self.assertEqual(self.rows[6][1:5], (0.0, "MPa", 10.0, "m3/day"))
        self.assertEqual(self.rows[7][5], 850)
        self.assertEqual(self.rows[8][1], 34)

    def test_invalid_input(self):
        with self.assertRaises(ValueError):
            build_readings([])
        with self.assertRaises(ValueError):
            build_readings([1], 0)


class TestCharts(unittest.TestCase):
    def setUp(self):
        time = datetime(2026, 12, 13, 10)
        self.rows = [(time + timedelta(minutes=i), p, 80, 60, status)
                     for i, (p, status) in enumerate([
                         (12, "VALID"), (13, "NORMALIZED"), (34, "OUTLIER"),
                         (0, "INCONSISTENT"), (None, "INVALID")])]

    def test_series_includes_anomalies(self):
        points = prepare_series(self.rows[::-1], 1)
        self.assertEqual([p[1] for p in points], [12, 13, 34, 0])
        self.assertEqual([p[2] for p in points][-2:], ["OUTLIER", "INCONSISTENT"])

    def test_figure_contains_anomaly_markers(self):
        figure = build_figure(self.rows)
        self.assertEqual(len(figure.axes), 3)
        for axis in figure.axes:
            self.assertEqual(len(axis.lines[0].get_ydata()), 4)
            self.assertEqual([c.get_label() for c in axis.collections],
                             ["Выброс", "Несогласованность"])
            self.assertEqual([len(c.get_offsets()) for c in axis.collections], [1, 1])
        figure.clear()
