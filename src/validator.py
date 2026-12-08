from database import get_connection


def validate_telemetry():
    connection = get_connection()

    try:
        cursor = connection.cursor()

        # Получение активных правил проверки
        cursor.execute("""
            SELECT parameter_name, min_value, max_value, unit
            FROM ValidationRules
            WHERE is_active = 1
        """)

        rules = {
            row[0]: (row[1], row[2], row[3])
            for row in cursor.fetchall()
        }

        # Получение исходных показаний
        cursor.execute("""
            SELECT telemetry_id, well_id,
                   pressure, pressure_unit,
                   flow_rate, flow_unit,
                   temperature, temperature_unit
            FROM RawTelemetry
            ORDER BY telemetry_id
        """)

        records = cursor.fetchall()

        valid_count = 0
        invalid_count = 0
        skipped_count = 0

        for record in records:
            telemetry_id = record[0]
            errors = []
            skipped = False

            parameters = {
                "pressure": (record[2], record[3]),
                "flow_rate": (record[4], record[5]),
                "temperature": (record[6], record[7])
            }

            # Проверка каждого параметра
            for name, (value, unit) in parameters.items():
                if name not in rules:
                    continue

                minimum, maximum, expected_unit = rules[name]

                if value is None:
                    errors.append(
                        ("MISSING_VALUE", f"{name}: нет значения")
                    )
                    continue

                if unit != expected_unit:
                    skipped = True
                    continue

                if not minimum <= value <= maximum:
                    errors.append((
                        "OUT_OF_RANGE",
                        (f"{name}: {value} {unit}, "
                        f"допустимо от {minimum} до {maximum}")
                    ))

            # Удаление прежних результатов проверки диапазонов
            cursor.execute("""
                DELETE FROM ValidationErrors
                WHERE telemetry_id = ?
                AND error_type IN ('MISSING_VALUE', 'OUT_OF_RANGE')
            """, telemetry_id)

            # Сохранение найденных ошибок
            for error_type, description in errors:
                cursor.execute("""
                    INSERT INTO ValidationErrors
                    (telemetry_id, error_type, description)
                    VALUES (?, ?, ?)
                """, telemetry_id, error_type, description)

            if errors:
                invalid_count += 1
                print(f"Запись {telemetry_id}: ОШИБКА")

                for _, description in errors:
                    print(f"  {description}")

            elif skipped:
                skipped_count += 1
                print(f"Запись {telemetry_id}: нужна нормализация")

            else:
                valid_count += 1
                print(f"Запись {telemetry_id}: НОРМА")

        connection.commit()

        print("\nРезультаты валидации:")
        print(f"Всего записей: {len(records)}")
        print(f"Корректных: {valid_count}")
        print(f"Ошибочных: {invalid_count}")
        print(f"Требуют нормализации: {skipped_count}")

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


if __name__ == "__main__":
    validate_telemetry()