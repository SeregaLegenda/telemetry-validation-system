from consistency_checker import ConsistencyThresholds
from database import get_connection
from telemetry_domain import RawReading


def load_thresholds(cursor):
    # Дополняем ранее созданные базы, не изменяя заданные пользователем пороги.
    defaults = ConsistencyThresholds()
    rows = (
        ("consistency_pressure", defaults.low_pressure, defaults.high_pressure, "MPa"),
        ("consistency_flow", defaults.near_zero_flow, defaults.significant_flow, "m3/day"),
        ("consistency_temperature", defaults.high_temperature, defaults.high_temperature, "C"),
    )
    for name, minimum, maximum, unit in rows:
        cursor.execute("""
            INSERT INTO ValidationRules (parameter_name, min_value, max_value, unit)
            SELECT ?, ?, ?, ?
            WHERE NOT EXISTS (
                SELECT 1 FROM ValidationRules WHERE parameter_name = ?
            )
        """, name, minimum, maximum, unit, name)
    cursor.execute("""
        SELECT parameter_name, min_value, max_value, unit, is_active
        FROM ValidationRules
        WHERE parameter_name IN (
            'consistency_pressure', 'consistency_flow', 'consistency_temperature'
        )
    """)
    rules = {row[0]: row[1:] for row in cursor.fetchall()}
    effective = {}
    for name, minimum, maximum, unit in rows:
        if name not in rules:
            raise ValueError(f"Отсутствует правило {name} в ValidationRules.")
        actual_min, actual_max, actual_unit, active = rules[name]
        if not active:
            # Не используем и не проверяем пороги отключённой настройки.
            effective[name] = (minimum, maximum, False)
            continue
        if actual_unit != unit:
            raise ValueError(f"Неверная единица правила {name} в ValidationRules.")
        effective[name] = (actual_min, actual_max, True)
    pressure = effective["consistency_pressure"]
    flow = effective["consistency_flow"]
    temperature = effective["consistency_temperature"]
    if temperature[0] != temperature[1]:
        raise ValueError("Для consistency_temperature задайте одинаковые min_value и max_value.")
    return ConsistencyThresholds(pressure[0], pressure[1], flow[0], flow[1], temperature[1],
                                 pressure[2], flow[2], temperature[2])


class SqlTelemetryRepository:
    """Единая транзакция чтения настроек и записи результатов обработки."""

    def __init__(self, connection_factory=get_connection):
        self.connection_factory = connection_factory

    def __enter__(self):
        self.connection = self.connection_factory()
        self.cursor = self.connection.cursor()
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        try:
            if exc_type is None:
                self.connection.commit()
            else:
                self.connection.rollback()
        finally:
            self.connection.close()

    def load_readings(self):
        self.cursor.execute('''
            SELECT telemetry_id, well_id, pressure, pressure_unit, flow_rate, flow_unit,
                   temperature, temperature_unit
            FROM RawTelemetry ORDER BY telemetry_id
        ''')
        return [RawReading(*row) for row in self.cursor.fetchall()]

    def load_rules(self):
        self.cursor.execute('''
            SELECT parameter_name, min_value, max_value FROM ValidationRules
            WHERE is_active = 1 AND parameter_name IN ('pressure', 'flow_rate', 'temperature')
        ''')
        return {name: (minimum, maximum) for name, minimum, maximum in self.cursor.fetchall()}

    def load_consistency_thresholds(self):
        return load_thresholds(self.cursor)

    def save_report(self, report):
        for row in report.readings:
            self.cursor.execute('DELETE FROM ValidatedTelemetry WHERE telemetry_id = ?',
                                row.telemetry_id)
            self.cursor.execute('''
                INSERT INTO ValidatedTelemetry
                (telemetry_id, pressure_mpa, flow_m3_day, temperature_c, quality_status)
                VALUES (?, ?, ?, ?, ?)
            ''', row.telemetry_id, row.pressure, row.flow_rate, row.temperature, row.status)
            self.cursor.execute('''
                DELETE FROM ValidationErrors WHERE telemetry_id = ? AND error_type IN
                ('MISSING_VALUE', 'OUT_OF_RANGE', 'UNKNOWN_UNIT', 'STATISTICAL_OUTLIER',
                 'INCONSISTENCY')
            ''', row.telemetry_id)
        for error in report.violations:
            self.cursor.execute('''
                INSERT INTO ValidationErrors (telemetry_id, error_type, description)
                VALUES (?, ?, ?)
            ''', error.telemetry_id, error.error_type, error.description)


class MemoryTelemetryRepository:
    """Репозиторий для проверки полного сценария без внешней базы."""

    def __init__(self, readings, rules, thresholds=None):
        self.readings = tuple(readings)
        self.rules = dict(rules)
        self.thresholds = thresholds if thresholds is not None else ConsistencyThresholds()
        self.report = None

    def load_readings(self):
        return self.readings

    def load_rules(self):
        return self.rules.copy()

    def load_consistency_thresholds(self):
        return self.thresholds

    def save_report(self, report):
        self.report = report
