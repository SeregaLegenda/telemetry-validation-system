import sys
import unittest
from pathlib import Path

sys.path.insert(
    0, str(Path(__file__).resolve().parent.parent / "src")
)

from normalizer import (
    normalize_pressure,
    normalize_flow,
    normalize_temperature
)
from outlier_detector import calculate_bounds
from consistency_checker import check_parameters


class TestNormalization(unittest.TestCase):

    # Проверка преобразования давления
    def test_pressure_mpa(self):
        self.assertAlmostEqual(normalize_pressure(12.5, "MPa"), 12.5)

    def test_pressure_bar(self):
        self.assertAlmostEqual(normalize_pressure(125, "bar"), 12.5)

    def test_pressure_kpa(self):
        self.assertAlmostEqual(normalize_pressure(14200, "kPa"), 14.2)

    # Проверка преобразования дебита
    def test_flow_standard(self):
        self.assertAlmostEqual(normalize_flow(85, "m3/day"), 85)

    def test_flow_liters(self):
        self.assertAlmostEqual(normalize_flow(85000, "l/day"), 85)

    # Проверка преобразования температуры
    def test_temperature_celsius(self):
        self.assertAlmostEqual(normalize_temperature(64, "C"), 64)

    def test_temperature_fahrenheit(self):
        self.assertAlmostEqual(normalize_temperature(147.2, "F"), 64)

    def test_temperature_kelvin(self):
        self.assertAlmostEqual(normalize_temperature(331.15, "K"), 58)

    # Проверка отсутствующих значений
    def test_missing_pressure(self):
        self.assertIsNone(normalize_pressure(None, "MPa"))

    def test_missing_flow(self):
        self.assertIsNone(normalize_flow(None, "m3/day"))

    def test_missing_temperature(self):
        self.assertIsNone(normalize_temperature(None, "C"))

    # Проверка неизвестной единицы измерения
    def test_unknown_unit(self):
        with self.assertRaises(ValueError):
            normalize_pressure(100, "unknown")


class TestOutliers(unittest.TestCase):

    # Проверка обнаружения верхнего выброса
    def test_upper_outlier(self):
        values = [10, 11, 12, 13, 14, 30]
        lower, upper = calculate_bounds(values)
        self.assertGreater(30, upper)

    # Проверка обнаружения нижнего выброса
    def test_lower_outlier(self):
        values = [0, 10, 11, 12, 13, 14]
        lower, upper = calculate_bounds(values)
        self.assertLess(0, lower)

    # Проверка нормального значения
    def test_normal_value(self):
        values = [10, 11, 12, 13, 14]
        lower, upper = calculate_bounds(values)
        self.assertTrue(lower <= 12 <= upper)

    # Недостаточное количество данных
    def test_insufficient_data(self):
        self.assertIsNone(calculate_bounds([10, 12, 14]))

    # Одинаковые значения
    def test_constant_values(self):
        self.assertIsNone(calculate_bounds([12, 12, 12, 12]))


class TestConsistency(unittest.TestCase):

    # Согласованные параметры
    def test_normal_parameters(self):
        self.assertEqual(check_parameters(12.5, 85, 64), [])

    # Низкое давление при наличии дебита
    def test_zero_pressure(self):
        self.assertEqual(len(check_parameters(0, 120, 62)), 1)

    # Высокое давление без дебита
    def test_high_pressure(self):
        self.assertEqual(len(check_parameters(30, 0, 60)), 1)

    # Высокая температура без дебита
    def test_high_temperature(self):
        self.assertEqual(len(check_parameters(12, 0, 120)), 1)

    # Одновременное нарушение двух правил
    def test_multiple_errors(self):
        self.assertEqual(len(check_parameters(30, 0, 120)), 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)