import random
from datetime import datetime, timedelta, timezone

from database import get_connection


def build_readings(wells, count=20, *, rng=None, end=None):
    """Создаёт учебный ряд показаний с интервалом 15 минут."""
    if not wells:
        raise ValueError("В базе нет скважин. Сначала загрузите справочник.")
    if count < 1:
        raise ValueError("Количество показаний должно быть положительным.")
    rng = rng if rng is not None else random.Random()
    end = end if end is not None else datetime.now(timezone.utc)
    if end.tzinfo is not None:
        end = end.astimezone(timezone.utc).replace(tzinfo=None)
    # SQL Server хранит время UTC в DATETIME2 без часового пояса.
    end = end.replace(second=0, microsecond=0)
    readings = []
    for i in range(count):
        well_id = wells[(i + i // 10) % len(wells)]
        pressure = round(rng.uniform(10, 15), 2)
        flow = round(rng.uniform(70, 100), 2)
        temperature = round(rng.uniform(50, 70), 2)
        pu, fu, tu = "MPa", "m3/day", "C"
        scenario = i % 10
        if scenario == 1:
            pressure, pu = round(pressure * 10, 2), "bar"
            flow, fu = round(flow * 1000, 2), "l/day"
            temperature, tu = round(temperature * 9 / 5 + 32, 4), "F"
        elif scenario == 2:
            pressure, pu = round(pressure * 1000, 2), "kPa"
            temperature, tu = round(temperature + 273.15, 4), "K"
        elif scenario == 3:
            pressure = None
        elif scenario == 4:
            pressure = -5.0
        elif scenario == 5:
            pressure, flow = 30.0, 0.001
        elif scenario == 6:
            pressure, flow = 0.0, 10.0
        elif scenario == 7:
            temperature = 850.0
        elif scenario == 8:
            pressure = 34.0
        recorded_at = end - timedelta(minutes=15 * (count - 1 - i))
        readings.append((well_id, pressure, pu, flow, fu, temperature, tu, recorded_at))
    return readings


def generate_telemetry(count=20):
    connection = get_connection()
    try:
        cursor = connection.cursor()
        cursor.execute("SELECT well_id FROM Wells ORDER BY well_id")
        wells = [row[0] for row in cursor.fetchall()]
        readings = build_readings(wells, count)
        for row in readings:
            cursor.execute("""
                INSERT INTO RawTelemetry
                (well_id, pressure, pressure_unit, flow_rate, flow_unit,
                 temperature, temperature_unit, recorded_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, *row)
            well, pressure, pu, flow, fu, temperature, tu, timestamp = row
            print(f"{timestamp:%Y-%m-%d %H:%M} UTC, скважина {well}: "
                  f"P={pressure} {pu}, Q={flow} {fu}, T={temperature} {tu}")
        connection.commit()
        print(f"\nДобавлено показаний: {len(readings)}")
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


if __name__ == "__main__":
    generate_telemetry(20)
