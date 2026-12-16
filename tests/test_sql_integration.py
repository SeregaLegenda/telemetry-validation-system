"""Интеграционные тесты на отдельной временной базе SQL Server."""
import csv
import os
import re
import sys
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

import pyodbc

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'src'))

import export_data  # noqa: E402
import import_wells  # noqa: E402
import quality_report  # noqa: E402
from database import get_connection  # noqa: E402
from telemetry_domain import Violation  # noqa: E402
from telemetry_repository import SqlTelemetryRepository  # noqa: E402
from telemetry_service import TelemetryService  # noqa: E402


def batches(filename):
    return [part.strip() for part in re.split(r'^\s*GO\s*$', filename.read_text(
        encoding='utf-8-sig'), flags=re.MULTILINE | re.IGNORECASE) if part.strip()]


@unittest.skipUnless(os.getenv('TELEMETRY_SQL_TESTS') == '1',
                     'Для SQL-тестов задайте TELEMETRY_SQL_TESTS=1')
class TestSqlIntegration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db_name = 'TelemetryTest_' + uuid4().hex
        try:
            admin = get_connection()
        except (pyodbc.Error, ValueError) as error:
            raise unittest.SkipTest('SQL Server недоступен или не настроен') from error
        try:
            admin.autocommit = True
            admin.execute(f'CREATE DATABASE [{cls.db_name}]')
            cls.addClassCleanup(cls.drop_database)
        finally:
            admin.close()
        connection = cls.connect()
        try:
            cursor = connection.cursor()
            schema = batches(ROOT / 'database' / 'init.sql')
            seed = batches(ROOT / 'database' / 'seed.sql')
            # Не выполняем CREATE DATABASE / USE из исходных скриптов.
            assert schema[1].upper() == 'USE TELEMETRYDB;'
            assert seed[0].upper() == 'USE TELEMETRYDB;'
            for batch in schema[2:] + seed[1:]:
                cursor.execute(batch)
            cursor.execute("UPDATE RawTelemetry SET recorded_at = '2026-01-01T10:00:00'")
            cursor.execute("""
                INSERT INTO RawTelemetry (well_id, pressure, pressure_unit, flow_rate,
                    flow_unit, temperature, temperature_unit, recorded_at)
                VALUES (1, 1000000000000, 'MPa', 85, 'm3/day', 60, 'C', '2026-01-02T10:00:00')
            """)
            connection.commit()
        finally:
            connection.close()

    @classmethod
    def connect(cls):
        connection = get_connection()
        try:
            connection.execute(f'USE [{cls.db_name}]')
        except pyodbc.Error:
            connection.close()
            raise
        return connection

    @classmethod
    def drop_database(cls):
        connection = get_connection()
        try:
            connection.autocommit = True
            connection.execute('USE master')
            connection.execute(f'ALTER DATABASE [{cls.db_name}] SET SINGLE_USER WITH ROLLBACK IMMEDIATE')
            connection.execute(f'DROP DATABASE [{cls.db_name}]')
        finally:
            connection.close()

    def query(self, sql):
        connection = self.connect()
        try:
            return [tuple(row) for row in connection.execute(sql).fetchall()]
        finally:
            connection.close()

    def process(self):
        with SqlTelemetryRepository(self.connect) as repo:
            return TelemetryService(repo).process()

    def test_repeat_processing(self):
        first = self.process()
        second = self.process()
        self.assertEqual(first, second)
        self.assertEqual(len(second.readings), 18)
        self.assertEqual(self.query('SELECT COUNT(*), COUNT(DISTINCT telemetry_id) '
                                    'FROM ValidatedTelemetry'), [(18, 18)])
        self.assertEqual(self.query('SELECT COUNT(*) FROM ValidationErrors'),
                         [(len(second.violations),)])
        self.assertEqual(self.query('SELECT telemetry_id, error_type, description '
                                    'FROM ValidationErrors GROUP BY telemetry_id, error_type, '
                                    'description HAVING COUNT(*) > 1'), [])

    def test_transaction_rollback_on_foreign_key(self):
        report = self.process()
        queries = ('SELECT * FROM ValidatedTelemetry ORDER BY result_id',
                   'SELECT * FROM ValidationErrors ORDER BY error_id')
        before = [self.query(sql) for sql in queries]
        # Реальное нарушение внешнего ключа после операций записи результатов.
        broken = replace(report, violations=(*report.violations,
                         Violation(-1, 'INCONSISTENCY', 'Тест отката')))
        with self.assertRaises(pyodbc.Error), SqlTelemetryRepository(self.connect) as repo:
            repo.save_report(broken)
        self.assertEqual([self.query(sql) for sql in queries], before)

    def test_export_large_value(self):
        report = self.process()
        with tempfile.TemporaryDirectory() as folder:
            directory = Path(folder)
            with patch.object(export_data, 'get_connection', self.connect), \
                    patch.object(export_data, 'DATA_DIR', directory):
                export_data.export_data()
            with (directory / 'telemetry.csv').open(encoding='utf-8-sig', newline='') as file:
                rows = list(csv.DictReader(file, delimiter=';'))
            self.assertEqual(len(rows), 18)
            tid = self.query('SELECT telemetry_id FROM RawTelemetry WHERE pressure = 1e12')[0][0]
            row = next(row for row in rows if int(row['telemetry_id']) == tid)
            self.assertEqual(row['quality_status'], 'INVALID')
            self.assertEqual(row['pressure'], '')
            self.assertEqual(self.query('SELECT pressure FROM RawTelemetry WHERE pressure = 1e12'),
                             [(1e12,)])
            with (directory / 'errors.csv').open(encoding='utf-8-sig', newline='') as file:
                self.assertEqual(len(list(csv.DictReader(file, delimiter=';'))),
                                 len(report.violations))
            self.assertTrue((directory / 'summary.csv').is_file())

    def test_import_repeat_and_rollback(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'wells.csv'
            header = 'well_id;well_name;cluster_name;status\n'
            with patch.object(import_wells, 'get_connection', self.connect):
                path.write_text(header + '9001;Test 9001;Test cluster;active\n', encoding='utf-8')
                self.assertEqual(import_wells.import_wells(path), (1, 0))
                self.assertEqual(import_wells.import_wells(path), (0, 1))
                path.write_text(header + '9001;Test changed;Test cluster;active\n'
                                '9002;Скважина 101;Test cluster;active\n', encoding='utf-8')
                with self.assertRaises(ValueError):
                    import_wells.import_wells(path)
            self.assertEqual(self.query('SELECT well_name FROM Wells WHERE well_id >= 9001'),
                             [('Test 9001',)])

    def test_quality_report_period(self):
        self.process()
        with patch.object(quality_report, 'get_connection', self.connect):
            first = quality_report.load_report('2026-01-01', '2026-01-01')
            second = quality_report.load_report('2026-01-02', '2026-01-02')
        self.assertEqual(sum(row[4] for row in first.wells), 17)
        self.assertEqual(sum(row[4] for row in second.wells), 1)
        self.assertEqual(sum(row[7] for row in second.wells), 1)
        with tempfile.TemporaryDirectory() as folder:
            paths = quality_report.export_report(second, Path(folder))
            self.assertEqual(len(paths), 3)
            self.assertTrue(all(path.stat().st_size > 0 for path in paths))

    def test_seed_outlier_and_disabled_rules(self):
        report = self.process()
        seed = [row for row in report.readings if row.telemetry_id <= 17]
        self.assertEqual(len(seed), 17)
        self.assertEqual(next(row.status for row in seed if row.telemetry_id == 13),
                         'OUTLIER')
        self.assertEqual(sum(v.telemetry_id <= 17 for v in report.violations), 6)
        expected = {'consistency_pressure': 'VALID', 'consistency_flow': 'VALID',
                    'consistency_temperature': 'INCONSISTENT'}
        for name, status in expected.items():
            with self.subTest(rule=name):
                connection = self.connect()
                try:
                    connection.execute('UPDATE ValidationRules SET is_active=0 '
                                       'WHERE parameter_name=?', name)
                    connection.commit()
                    changed = self.process()
                    self.assertEqual(next(row.status for row in changed.readings
                                          if row.telemetry_id == 11), status)
                    self.assertEqual(len(changed.readings), 18)
                finally:
                    connection.execute('UPDATE ValidationRules SET is_active=1 '
                                       'WHERE parameter_name=?', name)
                    connection.commit()
                    connection.close()
        self.process()
