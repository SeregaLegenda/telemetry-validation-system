from dataclasses import dataclass

from normalizer import normalize_flow, normalize_pressure, normalize_temperature


@dataclass(frozen=True)
class RawReading:
    telemetry_id: int
    well_id: int
    pressure: float | None
    pressure_unit: str
    flow_rate: float | None
    flow_unit: str
    temperature: float | None
    temperature_unit: str


@dataclass(frozen=True)
class Violation:
    telemetry_id: int
    error_type: str
    description: str


@dataclass(frozen=True)
class ProcessedReading:
    telemetry_id: int
    well_id: int
    pressure: float | None
    flow_rate: float | None
    temperature: float | None
    status: str


def normalize_reading(raw, rules):
    errors = []
    try:
        pressure = normalize_pressure(raw.pressure, raw.pressure_unit)
        flow = normalize_flow(raw.flow_rate, raw.flow_unit)
        temperature = normalize_temperature(raw.temperature, raw.temperature_unit)
    except ValueError as error:
        pressure = flow = temperature = None
        errors.append(Violation(raw.telemetry_id, 'UNKNOWN_UNIT', str(error)))

    if not errors:
        for name, value in (('pressure', pressure), ('flow_rate', flow),
                            ('temperature', temperature)):
            if value is None:
                errors.append(Violation(raw.telemetry_id, 'MISSING_VALUE', f'{name}: нет значения'))
            elif name in rules:
                minimum, maximum = rules[name]
                if not minimum <= value <= maximum:
                    errors.append(Violation(raw.telemetry_id, 'OUT_OF_RANGE',
                                            f'{name}: {value}, допустимо от {minimum} до {maximum}'))
    changed = (raw.pressure_unit, raw.flow_unit, raw.temperature_unit) != ('MPa', 'm3/day', 'C')
    status = 'INVALID' if errors else 'NORMALIZED' if changed else 'VALID'
    return ProcessedReading(raw.telemetry_id, raw.well_id, pressure, flow, temperature, status), errors
