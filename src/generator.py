import random

from database import get_connection


def generate_telemetry(count=20):
    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute("SELECT well_id FROM Wells")
        wells = [row[0] for row in cursor.fetchall()]

        for i in range(count):
            well_id = random.choice(wells)

            # Генерация нормальных показаний
            pressure = round(random.uniform(10, 15), 2)
            flow_rate = round(random.uniform(70, 100), 2)
            temperature = round(random.uniform(50, 70), 2)

            # Имитация ошибок датчиков
            if random.random() < 0.2:
                error_type = random.choice(
                    ["pressure", "flow", "temperature"]
                )

                if error_type == "pressure":
                    pressure = -5.0
                elif error_type == "flow":
                    flow_rate = -20.0
                else:
                    temperature = 850.0

            # Запись показаний в базу данных
            cursor.execute("""
                INSERT INTO RawTelemetry
                (well_id, pressure, pressure_unit,
                 flow_rate, flow_unit,
                 temperature, temperature_unit)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, well_id, pressure, "MPa",
                flow_rate, "m3/day", temperature, "C")

            print(
                f"Скважина {well_id}: "
                f"P={pressure} МПа, "
                f"Q={flow_rate} м3/сут, "
                f"T={temperature} C"
            )

        connection.commit()
        print(f"\nДобавлено показаний: {count}")

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


if __name__ == "__main__":
    generate_telemetry(20)