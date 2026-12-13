from collections import Counter
from dataclasses import dataclass, replace
from typing import Protocol

from consistency_checker import check_parameters
from outlier_detector import analyze_outliers
from telemetry_domain import ProcessedReading, Violation, normalize_reading


@dataclass(frozen=True)
class ProcessingReport:
    readings: tuple[ProcessedReading, ...]
    violations: tuple[Violation, ...]
    iqr_checks: tuple
    normalization_counts: dict

    @property
    def counts(self):
        return Counter(reading.status for reading in self.readings)


class TelemetryRepository(Protocol):
    def load_readings(self): ...
    def load_rules(self): ...
    def load_consistency_thresholds(self): ...
    def save_report(self, report): ...


class TelemetryService:
    def __init__(self, repository: TelemetryRepository):
        self.repository = repository

    def process(self):
        rules = self.repository.load_rules()
        thresholds = self.repository.load_consistency_thresholds()
        readings = {}
        errors = []
        for raw in self.repository.load_readings():
            reading, violations = normalize_reading(raw, rules)
            readings[reading.telemetry_id] = reading
            errors.extend(violations)

        normalization_counts = dict(Counter(r.status for r in readings.values()))
        eligible = [(r.telemetry_id, r.well_id, r.pressure, r.flow_rate, r.temperature)
                    for r in readings.values() if r.status != 'INVALID']
        checks, anomalies = analyze_outliers(eligible)
        for telemetry_id, _, description in anomalies:
            errors.append(Violation(telemetry_id, 'STATISTICAL_OUTLIER', description))
            readings[telemetry_id] = replace(readings[telemetry_id], status='OUTLIER')

        for telemetry_id, _, pressure, flow, temperature in eligible:
            descriptions = check_parameters(pressure, flow, temperature, thresholds)
            if descriptions:
                errors.extend(Violation(telemetry_id, 'INCONSISTENCY', text)
                              for text in descriptions)
                readings[telemetry_id] = replace(readings[telemetry_id], status='INCONSISTENT')

        report = ProcessingReport(tuple(readings.values()), tuple(errors), tuple(checks),
                                  normalization_counts)
        self.repository.save_report(report)
        return report
