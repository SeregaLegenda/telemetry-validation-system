
# ER-диаграмма базы данных TelemetryDB

```mermaid
erDiagram
    Wells ||--o{ RawTelemetry : contains
    RawTelemetry ||--o| ValidatedTelemetry : processed
    RawTelemetry ||--o{ ValidationErrors : has

    Wells {
        INT well_id PK
        NVARCHAR well_name UK
        NVARCHAR cluster_name
        NVARCHAR status
    }

    RawTelemetry {
        INT telemetry_id PK
        INT well_id FK
        FLOAT pressure
        NVARCHAR pressure_unit
        FLOAT flow_rate
        NVARCHAR flow_unit
        FLOAT temperature
        NVARCHAR temperature_unit
        DATETIME2 recorded_at
    }

    ValidatedTelemetry {
        INT result_id PK
        INT telemetry_id FK, UK
        FLOAT pressure_mpa
        FLOAT flow_m3_day
        FLOAT temperature_c
        NVARCHAR quality_status
        DATETIME2 processed_at
    }

    ValidationErrors {
        INT error_id PK
        INT telemetry_id FK
        NVARCHAR error_type
        NVARCHAR description
        DATETIME2 created_at
    }

    ValidationRules {
        INT rule_id PK
        NVARCHAR parameter_name UK
        FLOAT min_value
        FLOAT max_value
        NVARCHAR unit
        BIT is_active
    }
```

## Описание связей

- Wells и RawTelemetry: один ко многим.
- RawTelemetry и ValidatedTelemetry: один к нулю или одному.
- RawTelemetry и ValidationErrors: один ко многим.
- ValidationRules: отдельная таблица правил проверки.

PK - первичный ключ.
FK - внешний ключ.
UK - ограничение уникальности.
