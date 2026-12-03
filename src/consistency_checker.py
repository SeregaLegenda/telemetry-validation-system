from database import get_connection


# Проверка взаимосвязи параметров телеметрии
def check_parameters(pressure, flow, temperature):
    errors = []

    # Низкое давление при значительном дебите
    if pressure <= 0.1 and flow > 10:
        errors.append(
            "Низкое давление при значительном дебите"
        )

    # Высокое давление при отсутствии дебита
    if pressure > 25 and flow == 0:
        errors.append(
            "Высокое давление при отсутствии дебита"
        )

    # Высокая температура при отсутствии дебита
    if temperature > 100 and flow == 0:
        errors.append(
            "Высокая температура при отсутствии дебита"
        )

    return errors


def check_consistency():
    connection = get_connection()

    try:
        cursor = connection.cursor()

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
                pressure, flow, temperature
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