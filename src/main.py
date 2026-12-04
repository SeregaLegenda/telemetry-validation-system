from normalizer import normalize_telemetry
from outlier_detector import detect_outliers
from consistency_checker import check_consistency
from database import get_connection


def main():
    print("=" * 50)
    print("СИСТЕМА ОБРАБОТКИ ТЕЛЕМЕТРИИ")
    print("=" * 50)

    print("\nЭтап 1. Нормализация и валидация")
    normalize_telemetry()

    print("\nЭтап 2. Обнаружение выбросов")
    detect_outliers()

    print("\nЭтап 3. Проверка согласованности")
    check_consistency()

    # Получение итоговой статистики
    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute("""
            SELECT quality_status, COUNT(*)
            FROM ValidatedTelemetry
            GROUP BY quality_status
            ORDER BY quality_status
        """)

        print("\n" + "=" * 50)
        print("ИТОГОВЫЕ РЕЗУЛЬТАТЫ")
        print("=" * 50)

        total = 0

        for status, count in cursor.fetchall():
            print(f"{status}: {count}")
            total += count

        print(f"\nВсего обработано записей: {total}")

        cursor.execute("""
            SELECT COUNT(*) FROM ValidationErrors
        """)

        errors = cursor.fetchone()[0]

        print(f"Всего выявлено нарушений: {errors}")
        print("\nОбработка успешно завершена!")

    finally:
        connection.close()


if __name__ == "__main__":
    main()