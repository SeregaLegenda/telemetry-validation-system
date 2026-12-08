import csv
from pathlib import Path

from database import get_connection

DATA_DIR = Path(__file__).resolve().parent.parent / "data"


def export_csv(cursor, filename, query):
    cursor.execute(query)

    columns = [column[0] for column in cursor.description]
    rows = cursor.fetchall()

    file_path = DATA_DIR / filename

    with open(file_path, "w", encoding="utf-8-sig",
              newline="") as file:
        writer = csv.writer(file, delimiter=";")
        writer.writerow(columns)
        writer.writerows(rows)

    print(f"{filename}: выгружено записей {len(rows)}")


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
                   CAST(v.pressure_mpa AS DECIMAL(15,4))
                       AS pressure,
                   CAST(v.flow_m3_day AS DECIMAL(15,4))
                       AS flow_rate,
                   CAST(v.temperature_c AS DECIMAL(15,4))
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