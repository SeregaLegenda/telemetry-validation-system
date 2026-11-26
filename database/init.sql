IF DB_ID('TelemetryDB') IS NULL
    CREATE DATABASE TelemetryDB;
GO

USE TelemetryDB;
GO

-- Справочник скважин
CREATE TABLE Wells (
    well_id INT IDENTITY(1,1) PRIMARY KEY,
    well_name NVARCHAR(100) NOT NULL UNIQUE,
    cluster_name NVARCHAR(100) NOT NULL,
    status NVARCHAR(30) NOT NULL
);

-- Исходные показания датчиков
CREATE TABLE RawTelemetry (
    telemetry_id INT IDENTITY(1,1) PRIMARY KEY,
    well_id INT NOT NULL,
    pressure FLOAT,
    pressure_unit NVARCHAR(20) NOT NULL,
    flow_rate FLOAT,
    flow_unit NVARCHAR(20) NOT NULL,
    temperature FLOAT,
    temperature_unit NVARCHAR(20) NOT NULL,
    recorded_at DATETIME2 NOT NULL DEFAULT SYSUTCDATETIME(),
    FOREIGN KEY (well_id) REFERENCES Wells(well_id)
);

-- Результаты обработки телеметрии
CREATE TABLE ValidatedTelemetry (
    result_id INT IDENTITY(1,1) PRIMARY KEY,
    telemetry_id INT NOT NULL UNIQUE,
    pressure_mpa FLOAT,
    flow_m3_day FLOAT,
    temperature_c FLOAT,
    quality_status NVARCHAR(30) NOT NULL,
    processed_at DATETIME2 NOT NULL DEFAULT SYSUTCDATETIME(),
    FOREIGN KEY (telemetry_id)
        REFERENCES RawTelemetry(telemetry_id)
);

-- Журнал ошибок валидации
CREATE TABLE ValidationErrors (
    error_id INT IDENTITY(1,1) PRIMARY KEY,
    telemetry_id INT NOT NULL,
    error_type NVARCHAR(50) NOT NULL,
    description NVARCHAR(500) NOT NULL,
    created_at DATETIME2 NOT NULL DEFAULT SYSUTCDATETIME(),
    FOREIGN KEY (telemetry_id)
        REFERENCES RawTelemetry(telemetry_id)
);

-- Настраиваемые правила проверки
CREATE TABLE ValidationRules (
    rule_id INT IDENTITY(1,1) PRIMARY KEY,
    parameter_name NVARCHAR(50) NOT NULL UNIQUE,
    min_value FLOAT NOT NULL,
    max_value FLOAT NOT NULL,
    unit NVARCHAR(20) NOT NULL,
    is_active BIT NOT NULL DEFAULT 1,
    CHECK (min_value <= max_value)
);
GO