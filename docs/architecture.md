# Архитектура системы контроля телеметрии

## Разделение на слои

```mermaid
flowchart TD
    GUI[GUI: src/gui.py] --> CLI[CLI: src/main.py]
    CLI --> Service[Сервис: TelemetryService]
    Service --> Domain[Модели и правила предметной области]
    Service --> Interface[Интерфейс TelemetryRepository]
    SQL[SqlTelemetryRepository] -. реализует .-> Interface
    Memory[MemoryTelemetryRepository] -. реализует .-> Interface
    SQL --> DB[(SQL Server: TelemetryDB)]
    GUI --> Report[Отчёт качества и обмен CSV]
    Report --> DB
    GUI --> DB
```

Сервис получает исходные показания и настройки через интерфейс репозитория. Он выполняет нормализацию, групповой IQR и проверку согласованности, возвращая модели результатов и нарушений. SQL-репозиторий сохраняет результат одной транзакцией. Повторный запуск заменяет результаты и нарушения для обработанных записей. Репозиторий в памяти позволяет тестировать сквозной сценарий без подключения к SQL Server.

## Диаграмма классов (UML)

```mermaid
classDiagram
    class RawReading {
        +int telemetry_id
        +int well_id
        +float pressure
        +str pressure_unit
        +float flow_rate
        +str flow_unit
        +float temperature
        +str temperature_unit
    }
    class ProcessedReading {
        +int telemetry_id
        +int well_id
        +float pressure
        +float flow_rate
        +float temperature
        +str status
    }
    class Violation {
        +int telemetry_id
        +str error_type
        +str description
    }
    class ConsistencyThresholds {
        +float low_pressure
        +float high_pressure
        +float near_zero_flow
        +float significant_flow
        +float high_temperature
        +bool pressure_active
        +bool flow_active
        +bool temperature_active
    }
    class ProcessingReport {
        +tuple readings
        +tuple violations
        +tuple iqr_checks
        +dict normalization_counts
        +counts
    }
    class TelemetryRepository {
        <<interface>>
        +load_readings()
        +load_rules()
        +load_consistency_thresholds()
        +save_report(report)
    }
    class SqlTelemetryRepository {
        +load_readings()
        +load_rules()
        +load_consistency_thresholds()
        +save_report(report)
    }
    class MemoryTelemetryRepository {
        +load_readings()
        +load_rules()
        +load_consistency_thresholds()
        +save_report(report)
    }
    class TelemetryService {
        +repository
        +process() ProcessingReport
    }
    TelemetryRepository <|.. SqlTelemetryRepository
    TelemetryRepository <|.. MemoryTelemetryRepository
    TelemetryService --> TelemetryRepository
    TelemetryService ..> RawReading
    TelemetryService ..> ConsistencyThresholds
    TelemetryService ..> ProcessingReport
    ProcessingReport "1" *-- "0..*" ProcessedReading
    ProcessingReport "1" *-- "0..*" Violation
```

Модели RawReading, ProcessedReading и Violation неизменяемые. Сервис формирует новый результат, не меняя исходные значения. Приоритет статусов: INVALID (не участвует в дальнейших проверках), INCONSISTENT, OUTLIER, NORMALIZED, VALID. Если запись имеет выброс и несогласованность, оба нарушения сохраняются, а итоговый статус — INCONSISTENT.

## Границы выполненного рефакторинга

SQL-запросы основного конвейера вынесены в telemetry_repository.py. Правила преобразования, IQR и согласованности остаются в normalizer.py, outlier_detector.py и consistency_checker.py. Основная точка входа — `python src/main.py`; эти три модуля больше не запускаются отдельно. GUI вызывает main.py. Чтение таблиц в GUI, генератор, CSV и отчёт качества ещё используют собственные SQL-запросы. Полный пересчёт таблицы сохраняется. Эти ограничения остаются техническим долгом. Диаграмма показывает фактическое разделение основного конвейера, а не утверждает, что всё приложение полностью декомпозировано.
