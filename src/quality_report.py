import csv
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from pathlib import Path

from database import get_connection

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
SUMMARY_COLUMNS = (
    "well_id", "well_name", "first_utc", "last_utc", "total", "valid", "normalized",
    "invalid", "outlier", "inconsistent", "unprocessed", "acceptable_percent", "violations",
)
DETAIL_COLUMNS = ("well_id", "well_name", "error_type", "parameters", "violations")


@dataclass(frozen=True)
class QualityReport:
    start: str
    end: str
    wells: tuple
    days: tuple
    violations: tuple


def parse_period(start="", end=""):
    """Пустая граница означает отсутствие фильтра. Даты относятся к UTC."""
    try:
        first = date.fromisoformat(start) if start else None
        last = date.fromisoformat(end) if end else None
        if first and last and first > last:
            raise ValueError
        return (datetime.combine(first, time.min) if first else None,
                datetime.combine(last + timedelta(days=1), time.min) if last else None)
    except (ValueError, OverflowError) as error:
        raise ValueError("Укажите даты ГГГГ-ММ-ДД: начало не позже окончания.") from error


def error_parameters(description):
    # Журнал старых версий хранит параметр в описании, а не в отдельном поле.
    text = description.casefold()
    names = []
    for key, stem, label in (("pressure", "давлен", "Давление"),
                             ("flow_rate", "дебит", "Дебит"),
                             ("temperature", "температур", "Температура")):
        if key in text or stem in text:
            names.append(label)
    if "все параметры" in text:
        return "Давление + Дебит + Температура"
    return " + ".join(names) or "Не определён"


def summarize(rows, start="", end=""):
    """Одна запись журнала считается один раз; показания не удваиваются при JOIN."""
    readings = {}
    errors = {}
    for tid, wid, name, stamp, status, eid, kind, description in rows:
        readings[tid] = (wid, name, stamp, status or "UNPROCESSED")
        if eid is not None:
            errors[eid] = (tid, kind, error_parameters(description or ""))

    groups = defaultdict(list)
    daily = defaultdict(list)
    for tid, (wid, name, stamp, status) in readings.items():
        item = (tid, stamp, status)
        groups[wid, name].append(item)
        daily[wid, name, stamp.date().isoformat()].append(item)
    by_reading = Counter(tid for tid, _, _ in errors.values())

    def aggregate(key, items):
        counts = Counter(item[2] for item in items)
        total = len(items)
        accepted = counts["VALID"] + counts["NORMALIZED"]
        stamps = [item[1] for item in items]
        return (*key, min(stamps).isoformat(sep=" ", timespec="seconds"),
                max(stamps).isoformat(sep=" ", timespec="seconds"), total,
                counts["VALID"], counts["NORMALIZED"], counts["INVALID"],
                counts["OUTLIER"], counts["INCONSISTENT"], counts["UNPROCESSED"],
                round(100 * accepted / total, 2), sum(by_reading[item[0]] for item in items))

    details = Counter()
    for tid, kind, params in errors.values():
        wid, name = readings[tid][:2]
        details[wid, name, kind, params] += 1
    return QualityReport(
        start, end,
        tuple(aggregate(key, items) for key, items in sorted(groups.items())),
        tuple(aggregate(key, items) for key, items in sorted(daily.items())),
        tuple((*key, count) for key, count in sorted(details.items())),
    )


def load_report(start="", end=""):
    first, after_last = parse_period(start, end)
    sql = """
        SELECT r.telemetry_id, w.well_id, w.well_name, r.recorded_at,
               v.quality_status, e.error_id, e.error_type, e.description
        FROM RawTelemetry r
        JOIN Wells w ON w.well_id = r.well_id
        LEFT JOIN ValidatedTelemetry v ON v.telemetry_id = r.telemetry_id
        LEFT JOIN ValidationErrors e ON e.telemetry_id = r.telemetry_id
        WHERE 1 = 1
    """
    params = []
    if first is not None:
        sql += " AND r.recorded_at >= ?"
        params.append(first)
    if after_last is not None:
        sql += " AND r.recorded_at < ?"
        params.append(after_last)
    connection = get_connection()
    try:
        cursor = connection.cursor()
        cursor.execute(sql, *params)
        return summarize(cursor.fetchall(), start, end)
    finally:
        connection.close()


def export_report(report, directory=DATA_DIR):
    directory.mkdir(parents=True, exist_ok=True)
    period = (report.start, report.end)
    files = (
        ("quality_by_well.csv", SUMMARY_COLUMNS, report.wells),
        ("quality_by_day.csv", (*SUMMARY_COLUMNS[:2], "day_utc", *SUMMARY_COLUMNS[2:]),
         report.days),
        ("quality_violations.csv", DETAIL_COLUMNS, report.violations),
    )
    paths = []
    for name, columns, rows in files:
        path = directory / name
        with path.open("w", encoding="utf-8-sig", newline="") as file:
            writer = csv.writer(file, delimiter=";")
            writer.writerow(("filter_start_utc", "filter_end_utc", *columns))
            writer.writerows((*period, *row) for row in rows)
        paths.append(path)
    return paths


if __name__ == "__main__":
    report = load_report()
    for path in export_report(report):
        print(f"Отчёт сохранён: {path}")
    print(f"Скважин с показаниями: {len(report.wells)}")
    print(f"Всего показаний: {sum(row[4] for row in report.wells)}")
    print(f"Всего нарушений: {sum(row[-1] for row in report.wells)}")
