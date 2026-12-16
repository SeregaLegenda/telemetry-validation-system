from dataclasses import dataclass
from math import isfinite


@dataclass(frozen=True)
class ConsistencyThresholds:
    low_pressure: float = 0.1
    high_pressure: float = 25.0
    near_zero_flow: float = 0.01
    significant_flow: float = 10.0
    high_temperature: float = 100.0
    pressure_active: bool = True
    flow_active: bool = True
    temperature_active: bool = True

    def __post_init__(self):
        values = (self.low_pressure, self.high_pressure, self.near_zero_flow,
                  self.significant_flow, self.high_temperature)
        if (not all(isfinite(value) for value in values)
                or not 0 <= self.low_pressure < self.high_pressure
                or not 0 <= self.near_zero_flow < self.significant_flow):
            raise ValueError("Некорректные пороги согласованности в ValidationRules.")


# Учебные пороги: реальные значения согласовываются с технологом объекта.
def check_parameters(pressure, flow, temperature, thresholds=None):
    rules = thresholds if thresholds is not None else ConsistencyThresholds()
    errors = []

    if (rules.pressure_active and rules.flow_active
            and ((pressure <= rules.low_pressure and flow >= rules.significant_flow)
                 or (pressure == 0 and flow > rules.near_zero_flow))):
        errors.append("Низкое давление при значительном дебите")

    if (rules.pressure_active and rules.flow_active
            and pressure > rules.high_pressure and flow <= rules.near_zero_flow):
        errors.append("Высокое давление при практически отсутствующем дебите")

    if (rules.temperature_active and rules.flow_active
            and temperature > rules.high_temperature and flow <= rules.near_zero_flow):
        errors.append("Высокая температура при практически отсутствующем дебите")

    # Независимая проверка трёх нулей не использует настраиваемые пороги.
    if pressure == flow == temperature == 0:
        errors.append("Все параметры равны нулю: требуется проверка датчиков или режима скважины")

    return errors


def load_thresholds(cursor):
    """Совместимость с прежним интерфейсом загрузки настроек."""
    from telemetry_repository import load_thresholds as load_from_sql

    return load_from_sql(cursor)
