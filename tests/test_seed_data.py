import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from telemetry_domain import RawReading  # noqa: E402
from telemetry_repository import MemoryTelemetryRepository  # noqa: E402
from telemetry_service import TelemetryService  # noqa: E402


class TestSeedData(unittest.TestCase):
    def test_seed_expected_results(self):
        sql = (ROOT / "database" / "seed.sql").read_text(encoding="utf-8-sig")
        raw = []
        for batch in re.findall(r"INSERT INTO RawTelemetry.*?VALUES(.*?);", sql, re.S):
            for row in re.findall(r"\(([^()]+)\)", batch):
                fields = [part.strip().strip("'") for part in row.split(",")]
                for i in (1, 3, 5):
                    fields[i] = None if fields[i] == "NULL" else float(fields[i])
                fields[0] = int(fields[0])
                raw.append(RawReading(len(raw) + 1, *fields))
        repo = MemoryTelemetryRepository(raw, {"pressure": (0, 35), "flow_rate": (0, 500),
                                               "temperature": (-40, 150)})
        report = TelemetryService(repo).process()
        self.assertEqual(len(report.readings), 17)
        self.assertEqual(dict(report.counts), {"VALID": 9, "NORMALIZED": 2, "INVALID": 4,
                                              "OUTLIER": 1, "INCONSISTENT": 1})
        self.assertEqual(len(report.violations), 6)
        self.assertEqual(report.readings[12].status, "OUTLIER")
        self.assertEqual(report, TelemetryService(repo).process())
