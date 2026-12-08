import csv
from pathlib import Path

from database import get_connection


def import_wells():
    file_path = Path(__file__).resolve().parent.parent / "data" / "wells.csv"

    if not file_path.exists():
        print("Файл wells.csv не найден")
        return

    connection = get_connection()

    try:
        cursor = connection.cursor()

        added = 0
        updated = 0

        with open(file_path, encoding="utf-8-sig", newline="") as file:
            reader = csv.DictReader(file, delimiter=";")

            for row in reader:
                well_id = int(row["well_id"])
                name = row["well_name"]
                cluster = row["cluster_name"]
                status = row["status"]

                # Проверка наличия скважины в базе
                cursor.execute("""
                    SELECT well_id FROM Wells
                    WHERE well_id = ?
                """, well_id)

                existing = cursor.fetchone()

                if existing:
                    cursor.execute("""
                        UPDATE Wells
                        SET well_name = ?,
                            cluster_name = ?,
                            status = ?
                        WHERE well_id = ?
                    """, name, cluster, status, well_id)

                    updated += 1
                    print(f"{name}: обновлена")

                else:
                    cursor.execute("SET IDENTITY_INSERT Wells ON")

                    cursor.execute("""
                        INSERT INTO Wells
                        (well_id, well_name, cluster_name, status)
                        VALUES (?, ?, ?, ?)
                    """, well_id, name, cluster, status)

                    cursor.execute("SET IDENTITY_INSERT Wells OFF")

                    added += 1
                    print(f"{name}: добавлена")

        connection.commit()

        print("\nРезультаты импорта из 1С:")
        print(f"Добавлено скважин: {added}")
        print(f"Обновлено скважин: {updated}")
        print("Импорт успешно завершен!")

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


if __name__ == "__main__":
    import_wells()