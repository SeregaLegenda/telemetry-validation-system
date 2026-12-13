from dataclasses import dataclass
from math import isfinite

from database import get_connection


@dataclass(frozen=True)
class ConsistencyThresholds:
    low_pressure: float = 0.1
    high_pressure: float = 25.0
    near_zero_flow: float = 0.01
    significant_flow: float = 10.0
    high_temperature: float = 100.0

    def __post_init__(self):
        values = (self.low_pressure, self.high_pressure, self.near_zero_flow,
                  self.significant_flow, self.high_temperature)
        if (not all(isfinite(value) for value in values)
                or not 0 <= self.low_pressure < self.high_pressure
                or not 0 <= self.near_zero_flow < self.significant_flow):
            raise ValueError("Некорректные пороги согласованности в ValidationRules.")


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
    for name, _, _, unit in rows:
        if name not in rules or rules[name][2] != unit or not rules[name][3]:
            raise ValueError(f"Настройте и включите правило {name} в ValidationRules.")
    pressure = rules["consistency_pressure"]
    flow = rules["consistency_flow"]
    temperature = rules["consistency_temperature"]
    if temperature[0] != temperature[1]:
        raise ValueError("Для consistency_temperature задайте одинаковые min_value и max_value.")
    return ConsistencyThresholds(pressure[0], pressure[1], flow[0], flow[1], temperature[1])


# Учебные пороги: реальные значения согласовываются с технологом объекта.
def check_parameters(pressure, flow, temperature, thresholds=None):
    rules = thresholds if thresholds is not None else ConsistencyThresholds()
    errors = []

    if ((pressure <= rules.low_pressure and flow >= rules.significant_flow)
            or (pressure == 0 and flow > rules.near_zero_flow)):
        errors.append("Низкое давление при значительном дебите")

    if pressure > rules.high_pressure and flow <= rules.near_zero_flow:
        errors.append("Высокое давление при практически отсутствующем дебите")

    if temperature > rules.high_temperature and flow <= rules.near_zero_flow:
        errors.append("Высокая температура при практически отсутствующем дебите")

    if pressure == flow == temperature == 0:
        errors.append("Все параметры равны нулю: требуется проверка датчиков или режима скважины")

    return errors


def check_consistency():
    connection = get_connection()

    try:
        cursor = connection.cursor()
        thresholds = load_thresholds(cursor)
        print(f"Пороги из ValidationRules: давление <= {thresholds.low_pressure:g} / "
              f"> {thresholds.high_pressure:g} МПа; дебит <= {thresholds.near_zero_flow:g} / "
              f">= {thresholds.significant_flow:g} м3/сут; "
              f"температура > {thresholds.high_temperature:g} C")

        # Удаление прежних результатов проверки
        cursor.execute("""
            DELETE FROM ValidationErrors
            WHERE error_type = 'INCONSISTENCY'
        """)

        # Восстановление статусов перед повторной проверкой
        cursor.execute("""
            UPDATE v
            SET quality_status =
                CASE
                    WHEN EXISTS (
                        SELECT 1 FROM ValidationErrors e
                        WHERE e.telemetry_id = v.telemetry_id
                        AND e.error_type = 'STATISTICAL_OUTLIER'
                    )
                    THEN 'OUTLIER'
                    WHEN r.pressure_unit <> 'MPa'
                      OR r.flow_unit <> 'm3/day'
                      OR r.temperature_unit <> 'C'
                    THEN 'NORMALIZED'
                    ELSE 'VALID'
                END
            FROM ValidatedTelemetry v
            JOIN RawTelemetry r
                ON v.telemetry_id = r.telemetry_id
            WHERE v.quality_status = 'INCONSISTENT'
        """)

        # Получение обработанных показаний
        cursor.execute("""
            SELECT telemetry_id, pressure_mpa,
                   flow_m3_day, temperature_c,
                   quality_status
            FROM ValidatedTelemetry
            WHERE quality_status IN (
                'VALID', 'NORMALIZED', 'OUTLIER'
            )
            ORDER BY telemetry_id
        """)

        records = cursor.fetchall()

        checked_count = 0
        inconsistent_count = 0
        error_count = 0
        skipped_count = 0

        print("Проверка согласованности параметров:")

        for record in records:
            telemetry_id = record[0]
            pressure = record[1]
            flow = record[2]
            temperature = record[3]

            # Пропуск неполных показаний
            if None in (pressure, flow, temperature):
                skipped_count += 1
                continue

            checked_count += 1

            errors = check_parameters(
                pressure, flow, temperature, thresholds
            )

            if errors:
                inconsistent_count += 1

                print(
                    f"\nЗапись {telemetry_id}: "
                    "НЕСОГЛАСОВАННОСТЬ"
                )
                print(f"  Давление: {pressure} МПа")
                print(f"  Дебит: {flow} м3/сут")
                print(f"  Температура: {temperature} C")

                # Запись нарушений в журнал
                for description in errors:
                    cursor.execute("""
                        INSERT INTO ValidationErrors
                        (telemetry_id, error_type, description)
                        VALUES (?, ?, ?)
                    """, telemetry_id,
                        "INCONSISTENCY", description)

                    error_count += 1
                    print(f"  Причина: {description}")

                # Обновление итогового статуса
                cursor.execute("""
                    UPDATE ValidatedTelemetry
                    SET quality_status = 'INCONSISTENT'
                    WHERE telemetry_id = ?
                """, telemetry_id)

        connection.commit()

        print("\nРезультаты проверки согласованности:")
        print(f"Проверено записей: {checked_count}")
        print(
            f"Согласованных: "
            f"{checked_count - inconsistent_count}"
        )
        print(f"Несогласованных: {inconsistent_count}")
        print(f"Обнаружено нарушений: {error_count}")
        print(f"Пропущено неполных записей: {skipped_count}")
        print("Результаты сохранены в SQL Server")

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


if __name__ == "__main__":
    check_consistency()
