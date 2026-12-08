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

    if iqr == 0:
        return None

    lower = q1 - 1.5 * iqr
    upper = q3 + 1.5 * iqr

    return lower, upper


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
                'VALID', 'NORMALIZED', 'OUTLIER'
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

        parameters = {
            "pressure": (2, "МПа"),
            "flow_rate": (3, "м3/сут"),
            "temperature": (4, "C")
        }

        bounds = {}
        outlier_ids = set()
        error_count = 0

        print("Статистические границы IQR:")

        # Расчёт границ отдельно для каждого параметра
        for name, (index, unit) in parameters.items():
            values = [
                row[index] for row in records
                if row[index] is not None
            ]

            result = calculate_bounds(values)

            if result is not None:
                bounds[name] = result

                lower, upper = result

                print(
                    f"{name}: "
                    f"от {lower:.2f} до {upper:.2f} {unit}"
                )

        print("\nОбнаруженные статистические выбросы:")

        # Проверка показаний
        for record in records:
            telemetry_id = record[0]

            for name, (index, unit) in parameters.items():
                value = record[index]

                if value is None or name not in bounds:
                    continue

                lower, upper = bounds[name]

                if value < lower or value > upper:
                    description = (
                        f"{name}: {value:.2f} {unit}; "
                        f"границы IQR: "
                        f"{lower:.2f} - {upper:.2f}"
                    )

                    cursor.execute("""
                        INSERT INTO ValidationErrors
                        (telemetry_id, error_type, description)
                        VALUES (?, ?, ?)
                    """, telemetry_id,
                        "STATISTICAL_OUTLIER",
                        description)

                    outlier_ids.add(telemetry_id)
                    error_count += 1

                    print(f"Запись {telemetry_id}: {description}")

        # Присвоение статуса выброса
        for telemetry_id in outlier_ids:
            cursor.execute("""
                UPDATE ValidatedTelemetry
                SET quality_status = 'OUTLIER'
                WHERE telemetry_id = ?
            """, telemetry_id)

        connection.commit()

        print("\nРезультаты статистической проверки:")
        print(f"Проверено записей: {len(records)}")
        print(f"Записей с выбросами: {len(outlier_ids)}")
        print(f"Обнаружено отклонений: {error_count}")
        print(
            f"Записей без выбросов: "
            f"{len(records) - len(outlier_ids)}"
        )
        print("Результаты сохранены в SQL Server")

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


if __name__ == "__main__":
    detect_outliers()