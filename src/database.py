import os
from pathlib import Path

import pyodbc
from dotenv import load_dotenv

# Загрузка настроек подключения
load_dotenv(Path(__file__).resolve().parent.parent / ".env")


def get_connection():
    password = os.getenv("MSSQL_SA_PASSWORD")

    if not password:
        raise ValueError("Пароль базы данных не найден")

    connection_string = (
        "DRIVER={ODBC Driver 18 for SQL Server};"
        f"SERVER={os.getenv('DB_HOST', '127.0.0.1')},1433;"
        "DATABASE=TelemetryDB;"
        "UID=sa;"
        f"PWD={password};"
        "Encrypt=yes;"
        "TrustServerCertificate=yes;"
    )

    return pyodbc.connect(connection_string)


# Проверка подключения к базе данных
if __name__ == "__main__":
    connection = None

    try:
        connection = get_connection()
        cursor = connection.cursor()

        cursor.execute("SELECT COUNT(*) FROM Wells")
        wells = cursor.fetchone()[0]

        cursor.execute("SELECT COUNT(*) FROM RawTelemetry")
        telemetry = cursor.fetchone()[0]

        print("Подключение к SQL Server успешно!")
        print(f"Количество скважин: {wells}")
        print(f"Количество показаний: {telemetry}")

    except Exception as error:
        print(f"Ошибка подключения: {error}")

    finally:
        if connection is not None:
            connection.close()