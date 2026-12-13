import sys
import unittest
from pathlib import Path
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'src'))

from telemetry_domain import RawReading
from telemetry_repository import MemoryTelemetryRepository, SqlTelemetryRepository
from telemetry_service import TelemetryService

RULES = {'pressure': (0, 35), 'flow_rate': (0, 500), 'temperature': (-40, 150)}


def reading(tid, pressure=12, flow=85, temp=60, unit='MPa', well=1):
    return RawReading(tid, well, pressure, unit, flow, 'm3/day', temp, 'C')


class TestTelemetryService(unittest.TestCase):
    def test_normalization_and_missing_value(self):
        repo = MemoryTelemetryRepository([reading(1, 120, unit='bar'), reading(2, None)], RULES)
        report = TelemetryService(repo).process()
        self.assertEqual(report.counts, {'NORMALIZED': 1, 'INVALID': 1})
        self.assertEqual(report.readings[0].pressure, 12)
        self.assertEqual(report.violations[0].error_type, 'MISSING_VALUE')
        self.assertIs(repo.report, report)

    def test_priority_and_preserved_violations(self):
        rows = [reading(i) for i in range(1, 11)] + [reading(11, 30, 0.001)]
        report = TelemetryService(MemoryTelemetryRepository(rows, RULES)).process()
        self.assertEqual(report.readings[-1].status, 'INCONSISTENT')
        self.assertEqual({e.error_type for e in report.violations if e.telemetry_id == 11},
                         {'INCONSISTENCY', 'STATISTICAL_OUTLIER'})

    def test_repeat_is_identical(self):
        repo = MemoryTelemetryRepository([reading(1), reading(2, -1)], RULES)
        service = TelemetryService(repo)
        self.assertEqual(service.process(), service.process())
        self.assertEqual(len(repo.report.violations), 1)

    def test_invalid_is_not_used_for_iqr(self):
        rows = [reading(i) for i in range(1, 4)] + [reading(4, 1e12)]
        report = TelemetryService(MemoryTelemetryRepository(rows, RULES)).process()
        self.assertTrue(all(count == 3 and bounds is None
                            for _, _, count, bounds in report.iqr_checks))
        self.assertEqual(report.counts['INVALID'], 1)

    def test_sql_transaction_commits(self):
        connection = Mock()
        with SqlTelemetryRepository(lambda: connection):
            pass
        connection.commit.assert_called_once()
        connection.rollback.assert_not_called()
        connection.close.assert_called_once()

    def test_sql_transaction_rolls_back(self):
        connection = Mock()
        with self.assertRaises(RuntimeError), SqlTelemetryRepository(lambda: connection):
            raise RuntimeError('test failure')
        connection.commit.assert_not_called()
        connection.rollback.assert_called_once()
        connection.close.assert_called_once()


if __name__ == '__main__':
    unittest.main()
