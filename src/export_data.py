import csv
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from database import get_connection

DATA_DIR = Path(__file__).resolve().parent.parent / "data"


def format_measurement(value):
    # Регистр 1С хранит числа с точностью 15,4 (11 цифр до запятой).
    if value is None:
        return None
    number = Decimal(str(value))
    limit = Decimal("99999999999.9999")
    if not number.is_finite() or abs(number) > limit:
        return None
    rounded = number.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
    return format(rounded, "f")


def export_csv(cursor, filename, query, data_dir=None):
    cursor.execute(query)

    columns = [column[0] for column in cursor.description]
    rows = cursor.fetchall()

    file_path = (DATA_DIR if data_dir is None else data_dir) / filename
    omitted = 0
    if filename == "telemetry.csv":
        converted = []
        for row in rows:
            fields = list(row)
            for index in (3, 4, 5):
                original = fields[index]
                fields[index] = format_measurement(original)
                if original is not None and fields[index] is None:
                    omitted += 1
                    print(f"Запись {fields[0]}, {columns[index]}: значение вне формата 1С; "
                          "в CSV оставлено пустое поле, исходное значение сохранено в SQL.")
            converted.append(fields)
        rows = converted

    with open(file_path, "w", encoding="utf-8-sig",
              newline="") as file:
        writer = csv.writer(file, delimiter=";")
        writer.writerow(columns)
        writer.writerows(rows)

    print(f"{filename}: выгружено записей {len(rows)}")
    if omitted:
        print(f"Значений вне числового формата 1С: {omitted}")


def export_data():
    DATA_DIR.mkdir(exist_ok=True)
    connection = get_connection()

    try:
        cursor = connection.cursor()

        # Выгрузка обработанной телеметрии
        export_csv(cursor, "telemetry.csv", """
            SELECT v.telemetry_id,
                   r.well_id,
                   CONVERT(VARCHAR(19), r.recorded_at, 120)
                       AS recorded_at,
                   v.pressure_mpa
                       AS pressure,
                   v.flow_m3_day
                       AS flow_rate,
                   v.temperature_c
                       AS temperature,
                   v.quality_status
            FROM ValidatedTelemetry v
            JOIN RawTelemetry r
                ON v.telemetry_id = r.telemetry_id
            ORDER BY v.telemetry_id
        """)

        # Выгрузка журнала ошибок
        export_csv(cursor, "errors.csv", """
            SELECT error_id,
                   telemetry_id,
                   error_type,
                   description,
                   CONVERT(VARCHAR(19), created_at, 120)
                       AS created_at
            FROM ValidationErrors
            ORDER BY error_id
        """)

        # Выгрузка сводного отчета
        export_csv(cursor, "summary.csv", """
            SELECT quality_status, COUNT(*) AS total
            FROM ValidatedTelemetry
            GROUP BY quality_status
            ORDER BY quality_status
        """)

        print("\nВыгрузка данных успешно завершена!")
        print(f"Каталог: {DATA_DIR}")

    finally:
        connection.close()


if __name__ == "__main__":
    export_data()