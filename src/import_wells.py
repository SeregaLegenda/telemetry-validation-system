import csv
from pathlib import Path

import pyodbc

from database import get_connection

DATA_FILE = Path(__file__).resolve().parent.parent / "data" / "wells.csv"
COLUMNS = ["well_id", "well_name", "cluster_name", "status"]


def read_wells(file_path):
    """Проверка всего файла до начала записи в базу."""
    records = []
    ids = set()
    names = set()
    with open(file_path, encoding="utf-8-sig", newline="") as file:
        reader = csv.reader(file, delimiter=";", strict=True)
        if next(reader, None) != COLUMNS:
            raise ValueError("Неверный заголовок wells.csv")
        for row in reader:
            line = reader.line_num
            if not row:
                continue
            if len(row) != 4:
                raise ValueError(f"Строка {line}: ожидается 4 поля. "
                                 "Проверьте, нет ли точки с запятой в названии.")
            raw_id, name, cluster, status = (field.strip() for field in row)
            if not raw_id.isascii() or not raw_id.isdecimal():
                raise ValueError(f"Строка {line}: well_id должен быть положительным целым "
                                 "числом. Укажите идентификатор SQL в 1С.")
            # Ограничиваем длину до int(), чтобы обработать и чрезмерно длинные ID.
            if len(raw_id) > 10 or not 1 <= int(raw_id) <= 2147483647:
                raise ValueError(f"Строка {line}: well_id вне диапазона SQL INT.")
            well_id = int(raw_id)
            for label, value, limit in zip(COLUMNS[1:], (name, cluster, status), (100, 100, 30)):
                if not value or len(value.encode("utf-16-le")) // 2 > limit:
                    raise ValueError(f"Строка {line}: поле {label} пустое или слишком длинное.")
                if any(char in value for char in (';', '"', '\r', '\n')):
                    raise ValueError(f"Строка {line}: поле {label} содержит недопустимый символ "
                                     "(точка с запятой, кавычки или перенос строки).")
            if well_id in ids:
                raise ValueError(f"Строка {line}: повтор well_id {well_id}.")
            if name.casefold() in names:
                raise ValueError(f"Строка {line}: повтор названия скважины {name}.")
            ids.add(well_id)
            names.add(name.casefold())
            records.append((well_id, name, cluster, status))
    if not records:
        raise ValueError("Файл wells.csv не содержит скважин.")
    return records


def import_wells(file_path=DATA_FILE):
    records = read_wells(file_path)
    connection = get_connection()
    try:
        cursor = connection.cursor()
        added = 0
        updated = 0
        for well_id, name, cluster, status in records:
            cursor.execute("SELECT well_id FROM Wells WHERE well_name = ? AND well_id <> ?",
                           name, well_id)
            if cursor.fetchone() is not None:
                raise ValueError(f"Название «{name}» уже занято другой скважиной в SQL Server.")
            cursor.execute("SELECT well_id FROM Wells WHERE well_id = ?", well_id)
            if cursor.fetchone():
                cursor.execute("""
                    UPDATE Wells SET well_name = ?, cluster_name = ?, status = ?
                    WHERE well_id = ?
                """, name, cluster, status, well_id)
                updated += 1
            else:
                cursor.execute("SET IDENTITY_INSERT Wells ON")
                cursor.execute("""
                    INSERT INTO Wells (well_id, well_name, cluster_name, status)
                    VALUES (?, ?, ?, ?)
                """, well_id, name, cluster, status)
                cursor.execute("SET IDENTITY_INSERT Wells OFF")
                added += 1
        connection.commit()
    except (ValueError, pyodbc.Error):
        connection.rollback()
        raise
    finally:
        connection.close()
    print("\nРезультаты импорта из 1С:")
    print(f"Добавлено скважин: {added}")
    print(f"Обновлено скважин: {updated}")
    print("Импорт успешно завершен!")
    return added, updated


def main():
    try:
        import_wells()
    except (OSError, ValueError, csv.Error, pyodbc.Error) as error:
        print(f"Импорт отклонён: {error}. Изменения не сохранены.")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
