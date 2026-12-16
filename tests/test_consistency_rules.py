import sys
import unittest
from pathlib import Path
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from consistency_checker import ConsistencyThresholds, check_parameters, load_thresholds


class TestConsistencyRules(unittest.TestCase):
    def test_nearly_zero_flow_high_pressure(self):
        self.assertEqual(len(check_parameters(30, 0.001, 60)), 1)

    def test_zero_pressure_at_flow_boundary(self):
        self.assertEqual(len(check_parameters(0, 10, 62)), 1)
        self.assertEqual(len(check_parameters(0, 1, 62)), 1)

    def test_all_zero_parameters(self):
        self.assertEqual(len(check_parameters(0, 0, 0)), 1)

    def test_low_pressure_boundary(self):
        self.assertEqual(len(check_parameters(0.1, 10, 60)), 1)
        self.assertEqual(check_parameters(0.1001, 10, 60), [])
        self.assertEqual(check_parameters(0.1, 9.9999, 60), [])

    def test_high_pressure_boundary(self):
        self.assertEqual(check_parameters(25, 0.01, 60), [])
        self.assertEqual(len(check_parameters(25.0001, 0.01, 60)), 1)
        self.assertEqual(check_parameters(30, 0.0101, 60), [])

    def test_temperature_boundary(self):
        self.assertEqual(check_parameters(12, 0.01, 100), [])
        self.assertEqual(len(check_parameters(12, 0.01, 100.0001)), 1)
        self.assertEqual(check_parameters(12, 0.0101, 120), [])

    def test_custom_thresholds(self):
        rules = ConsistencyThresholds(high_pressure=20, near_zero_flow=0.1)
        self.assertEqual(check_parameters(21, 0.05, 60), [])
        self.assertEqual(len(check_parameters(21, 0.05, 60, rules)), 1)

    def test_invalid_thresholds(self):
        with self.assertRaises(ValueError):
            ConsistencyThresholds(near_zero_flow=11)

    def test_load_thresholds_from_database(self):
        cursor = Mock()
        cursor.fetchall.return_value = [
            ("consistency_pressure", 0.2, 22.0, "MPa", True),
            ("consistency_flow", 0.02, 11.0, "m3/day", True),
            ("consistency_temperature", 105.0, 105.0, "C", True),
        ]
        self.assertEqual(load_thresholds(cursor), ConsistencyThresholds(0.2, 22, 0.02, 11, 105))
        self.assertEqual(cursor.execute.call_count, 4)
        self.assertIn("WHERE NOT EXISTS", cursor.execute.call_args_list[0].args[0])

    def test_inactive_threshold_is_skipped(self):
        cursor = Mock()
        cursor.fetchall.return_value = [
            ("consistency_pressure", 99, 99, "ignored", False),
            ("consistency_flow", 0.01, 10, "m3/day", True),
            ("consistency_temperature", 100, 100, "C", True),
        ]
        rules = load_thresholds(cursor)
        self.assertFalse(rules.pressure_active)
        self.assertEqual(check_parameters(30, 0, 60, rules), [])
        self.assertEqual(len(check_parameters(30, 0, 120, rules)), 1)

    def test_disable_flow(self):
        rules = ConsistencyThresholds(flow_active=False)
        self.assertEqual(check_parameters(0, 120, 60, rules), [])
        self.assertEqual(check_parameters(30, 0, 120, rules), [])

    def test_disable_temperature(self):
        rules = ConsistencyThresholds(temperature_active=False)
        self.assertEqual(check_parameters(12, 0, 120, rules), [])
        self.assertEqual(len(check_parameters(30, 0, 120, rules)), 1)

    def test_zero_check_is_independent(self):
        rules = ConsistencyThresholds(pressure_active=False, flow_active=False,
                                      temperature_active=False)
        self.assertEqual(len(check_parameters(0, 0, 0, rules)), 1)

    def test_active_wrong_unit_is_rejected(self):
        cursor = Mock()
        cursor.fetchall.return_value = [
            ("consistency_pressure", 0.1, 25, "bar", True),
            ("consistency_flow", 0.01, 10, "m3/day", True),
            ("consistency_temperature", 100, 100, "C", True),
        ]
        with self.assertRaisesRegex(ValueError, "consistency_pressure"):
            load_thresholds(cursor)


if __name__ == "__main__":
    unittest.main()
