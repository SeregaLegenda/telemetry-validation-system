from collections import defaultdict
from statistics import quantiles

from database import get_connection


# Расчёт допустимых статистических границ
def calculate_bounds(values):
    if len(values) < 4:
        return None

    q1, _median, q3 = quantiles(
        values, n=4, method="inclusive"
    )

    iqr = q3 - q1

    # При нулевом IQR границы совпадают с квартилем.
    # Значения вне этой границы всё равно проверяются.
    lower = q1 - 1.5 * iqr
    upper = q3 + 1.5 * iqr

    return lower, upper


# Индексы нормализованных параметров в строке запроса SQL
PARAMETERS = {
    "pressure": (2, "МПа"),
    "flow_rate": (3, "м3/сут"),
    "temperature": (4, "C"),
}


def analyze_outliers(records):
    """Проверка IQR отдельно для каждой скважины и параметра."""
    groups = defaultdict(list)
    for record in records:
        groups[record[1]].append(record)

    checks = []
    anomalies = []
    for well_id, rows in groups.items():
        for name, (index, unit) in PARAMETERS.items():
            values = [row[index] for row in rows if row[index] is not None]
            bounds = calculate_bounds(values)
            checks.append((well_id, name, len(values), bounds))
            if bounds is None:
                continue

            lower, upper = bounds
            for row in rows:
                value = row[index]
                if value is not None and (value < lower or value > upper):
                    description = (
                        f"{name}: {value:.2f} {unit}, скважина {well_id}, "
                        f"границы IQR: {lower:.2f} - {upper:.2f}"
                    )
                    anomalies.append((row[0], name, description))

    return checks, anomalies


def detect_outliers():
    connection = get_connection()

    try:
        cursor = connection.cursor()

        # Удаление результатов предыдущей проверки
        cursor.execute("""
            DELETE FROM ValidationErrors
            WHERE error_type = 'STATISTICAL_OUTLIER'
        """)

        # Получение корректных и нормализованных данных
        cursor.execute("""
            SELECT v.telemetry_id, r.well_id,
                   v.pressure_mpa, v.flow_m3_day,
                   v.temperature_c
            FROM ValidatedTelemetry v
            JOIN RawTelemetry r
                ON v.telemetry_id = r.telemetry_id
            WHERE v.quality_status IN (
                'VALID', 'NORMALIZED', 'OUTLIER', 'INCONSISTENT'
            )
            ORDER BY v.telemetry_id
        """)

        records = cursor.fetchall()

        # Восстановление исходного статуса перед проверкой
        cursor.execute("""
            UPDATE v
            SET quality_status =
                CASE
                    WHEN r.pressure_unit <> 'MPa'
                      OR r.flow_unit <> 'm3/day'
                      OR r.temperature_unit <> 'C'
                    THEN 'NORMALIZED'
                    ELSE 'VALID'
                END
            FROM ValidatedTelemetry v
            JOIN RawTelemetry r
                ON v.telemetry_id = r.telemetry_id
            WHERE v.quality_status = 'OUTLIER'
        """)

        checks, anomalies = analyze_outliers(records)
        outlier_ids = {telemetry_id for telemetry_id, _, _ in anomalies}
        skipped = 0
        print("Статистические границы IQR по скважинам:")

        for well_id, name, count, bounds in checks:
            prefix = f"Скважина {well_id}, {name} (n={count})"
            if bounds is None:
                skipped += 1
                print(f"{prefix}: недостаточно данных (нужно не менее 4)")
            else:
                lower, upper = bounds
                note = " (нулевой IQR)" if lower == upper else ""
                print(f"{prefix}: {lower:.2f} - {upper:.2f}{note}")

        print("\nОбнаруженные статистические выбросы:")
        for telemetry_id, _name, description in anomalies:
            cursor.execute("""
                INSERT INTO ValidationErrors
                (telemetry_id, error_type, description)
                VALUES (?, ?, ?)
            """, telemetry_id, "STATISTICAL_OUTLIER", description)
            print(f"Запись {telemetry_id}: {description}")

        # Присвоение статуса выброса
        for telemetry_id in outlier_ids:
            cursor.execute("""
                UPDATE ValidatedTelemetry
                SET quality_status = 'OUTLIER'
                WHERE telemetry_id = ? AND quality_status <> 'INCONSISTENT'
            """, telemetry_id)

        connection.commit()

        print("\nРезультаты статистической проверки:")
        print(f"Записей в выборке: {len(records)}")
        print(f"Записей с выбросами: {len(outlier_ids)}")
        print(f"Обнаружено отклонений: {len(anomalies)}")
        print(f"Пропущено групп скважина/параметр: {skipped} из {len(checks)}")
        print("Результаты сохранены в SQL Server")

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


if __name__ == "__main__":
    detect_outliers()
