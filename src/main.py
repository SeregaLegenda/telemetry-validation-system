from telemetry_repository import SqlTelemetryRepository
from telemetry_service import TelemetryService


def main():
    print('=' * 50)
    print('СИСТЕМА ОБРАБОТКИ ТЕЛЕМЕТРИИ')
    print('=' * 50)
    with SqlTelemetryRepository() as repository:
        report = TelemetryService(repository).process()

    print('\nЭтап 1. Нормализация и валидация')
    for status, count in sorted(report.normalization_counts.items()):
        print(f'{status}: {count}')
    print('\nЭтап 2. Статистические границы IQR по скважинам:')
    for well, name, count, bounds in report.iqr_checks:
        prefix = f'Скважина {well}, {name} (n={count})'
        if bounds is None:
            print(f'{prefix}: недостаточно данных (нужно не менее 4)')
        else:
            lower, upper = bounds
            print(f'{prefix}: {lower:.2f} - {upper:.2f}')
    print('\nЭтап 3. Проверка согласованности и журнал нарушений:')
    for violation in report.violations:
        print(f'Запись {violation.telemetry_id}: {violation.error_type}: {violation.description}')
    print('\n' + '=' * 50)
    print('ИТОГОВЫЕ РЕЗУЛЬТАТЫ')
    print('=' * 50)
    for status, count in sorted(report.counts.items()):
        print(f'{status}: {count}')
    print(f'\nВсего обработано записей: {len(report.readings)}')
    print(f'Всего выявлено нарушений: {len(report.violations)}')
    print('Результаты сохранены в SQL Server одной транзакцией.')
    print('Обработка успешно завершена!')


if __name__ == '__main__':
    main()
