from database import get_connection


# Преобразование давления в МПа
def normalize_pressure(value, unit):
    if value is None:
        return None

    if unit == "MPa":
        return value
    elif unit == "bar":
        return round(value / 10, 4)
    elif unit == "kPa":
        return round(value / 1000, 4)

    raise ValueError(f"Неизвестная единица давления: {unit}")


# Преобразование дебита в м3/сут
def normalize_flow(value, unit):
    if value is None:
        return None

    if unit == "m3/day":
        return value
    elif unit == "l/day":
        return round(value / 1000, 4)

    raise ValueError(f"Неизвестная единица дебита: {unit}")


# Преобразование температуры в градусы Цельсия
def normalize_temperature(value, unit):
    if value is None:
        return None

    if unit == "C":
        return value
    elif unit == "F":
        return round((value - 32) * 5 / 9, 4)
    elif unit == "K":
        return round(value - 273.15, 4)

    raise ValueError(f"Неизвестная единица температуры: {unit}")


def normalize_telemetry():
    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute("""
            SELECT parameter_name, min_value, max_value
            FROM ValidationRules
            WHERE is_active = 1
        """)

        rules = {
            row[0]: (row[1], row[2])
            for row in cursor.fetchall()
        }

        cursor.execute("""
            SELECT telemetry_id, pressure, pressure_unit,
                   flow_rate, flow_unit,
                   temperature, temperature_unit
            FROM RawTelemetry
            ORDER BY telemetry_id
        """)

        records = cursor.fetchall()

        normalized_count = 0
        valid_count = 0
        invalid_count = 0

        for record in records:
            telemetry_id = record[0]
            errors = []

            # Приведение параметров к единому формату
            try:
                pressure = normalize_pressure(record[1], record[2])
                flow = normalize_flow(record[3], record[4])
                temperature = normalize_temperature(
                    record[5], record[6]
                )
            except ValueError as error:
                pressure = None
                flow = None
                temperature = None
                errors.append(("UNKNOWN_UNIT", str(error)))

            # Проверка нормализованных значений
            if not errors:
                parameters = {
                    "pressure": pressure,
                    "flow_rate": flow,
                    "temperature": temperature
                }

                for name, value in parameters.items():
                    if value is None:
                        errors.append((
                            "MISSING_VALUE",
                            f"{name}: нет значения"
                        ))
                        continue

                    if name in rules:
                        minimum, maximum = rules[name]

                        if not minimum <= value <= maximum:
                            errors.append((
                                "OUT_OF_RANGE",
                                (f"{name}: {value}, "
                                f"допустимо от {minimum} до {maximum}")
                            ))

            changed = (
                record[2] != "MPa"
                or record[4] != "m3/day"
                or record[6] != "C"
            )

            if errors:
                status = "INVALID"
                invalid_count += 1
                print(f"Запись {telemetry_id}: ОШИБКА")

            elif changed:
                status = "NORMALIZED"
                normalized_count += 1

                print(f"Запись {telemetry_id}: НОРМАЛИЗОВАНА")
                print(f"  Давление: {record[1]} {record[2]} -> {pressure} MPa")
                print(f"  Дебит: {record[3]} {record[4]} -> {flow} m3/day")
                print(f"  Температура: {record[5]} {record[6]} -> {temperature} C")

            else:
                status = "VALID"
                valid_count += 1

            # Обновление результатов без дублирования записей
            cursor.execute("""
                DELETE FROM ValidatedTelemetry
                WHERE telemetry_id = ?
            """, telemetry_id)

            cursor.execute("""
                INSERT INTO ValidatedTelemetry
                (telemetry_id, pressure_mpa, flow_m3_day,
                 temperature_c, quality_status)
                VALUES (?, ?, ?, ?, ?)
            """, telemetry_id, pressure, flow,
                temperature, status)

            # Обновление журнала ошибок
            cursor.execute("""
                DELETE FROM ValidationErrors
                WHERE telemetry_id = ?
                AND error_type IN (
                    'MISSING_VALUE',
                    'OUT_OF_RANGE',
                    'UNKNOWN_UNIT'
                )
            """, telemetry_id)

            for error_type, description in errors:
                cursor.execute("""
                    INSERT INTO ValidationErrors
                    (telemetry_id, error_type, description)
                    VALUES (?, ?, ?)
                """, telemetry_id, error_type, description)

        connection.commit()

        print("\nРезультаты нормализации:")
        print(f"Всего записей: {len(records)}")
        print(f"Корректных без преобразования: {valid_count}")
        print(f"Нормализованных: {normalized_count}")
        print(f"Ошибочных: {invalid_count}")
        print("Результаты сохранены в SQL Server")

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


if __name__ == "__main__":
    normalize_telemetry()