USE TelemetryDB;
GO

-- Добавление скважин кустовой площадки
INSERT INTO Wells (well_name, cluster_name, status)
VALUES
(N'Скважина 101', N'Кустовая площадка 1', N'active'),
(N'Скважина 102', N'Кустовая площадка 1', N'active'),
(N'Скважина 103', N'Кустовая площадка 1', N'active'),
(N'Скважина 104', N'Кустовая площадка 1', N'active'),
(N'Скважина 105', N'Кустовая площадка 1', N'active');

-- Допустимые диапазоны параметров
INSERT INTO ValidationRules
(parameter_name, min_value, max_value, unit)
VALUES
('pressure', 0, 35, 'MPa'),
('flow_rate', 0, 500, 'm3/day'),
('temperature', -40, 150, 'C'),
('consistency_pressure', 0.1, 25, 'MPa'),
('consistency_flow', 0.01, 10, 'm3/day'),
('consistency_temperature', 100, 100, 'C');

-- Нормальные показания
INSERT INTO RawTelemetry
(well_id, pressure, pressure_unit, flow_rate,
flow_unit, temperature, temperature_unit)
VALUES
(1, 12.5, 'MPa', 85, 'm3/day', 64, 'C'),
(2, 14.2, 'MPa', 91, 'm3/day', 58, 'C'),
(3, 11.8, 'MPa', 79, 'm3/day', 61, 'C'),
(4, 13.1, 'MPa', 95, 'm3/day', 67, 'C'),
(5, 10.9, 'MPa', 72, 'm3/day', 55, 'C');

-- Показания в других единицах измерения
INSERT INTO RawTelemetry
(well_id, pressure, pressure_unit, flow_rate,
flow_unit, temperature, temperature_unit)
VALUES
(1, 125, 'bar', 85000, 'l/day', 147.2, 'F'),
(2, 14200, 'kPa', 91000, 'l/day', 331.15, 'K');

-- Ошибочные и аномальные показания
INSERT INTO RawTelemetry
(well_id, pressure, pressure_unit, flow_rate,
flow_unit, temperature, temperature_unit)
VALUES
(1, -4.2, 'MPa', 85, 'm3/day', 64, 'C'),
(2, 14.2, 'MPa', -15, 'm3/day', 58, 'C'),
(3, 11.8, 'MPa', 79, 'm3/day', 850, 'C'),
(4, 0, 'MPa', 120, 'm3/day', 62, 'C'),
(5, NULL, 'MPa', 72, 'm3/day', 55, 'C'),
(1, 30, 'MPa', 85, 'm3/day', 64, 'C');

-- Дополнительные нормальные показания скважины 101 для проверки IQR.
-- Сохраняем идентификаторы первоначальных 13 записей.
INSERT INTO RawTelemetry
(well_id, pressure, pressure_unit, flow_rate,
flow_unit, temperature, temperature_unit)
VALUES
(1, 12.4, 'MPa', 85, 'm3/day', 64, 'C'),
(1, 12.6, 'MPa', 85, 'm3/day', 64, 'C'),
(1, 12.5, 'MPa', 85, 'm3/day', 64, 'C'),
(1, 12.7, 'MPa', 85, 'm3/day', 64, 'C');

GO
