from collections import defaultdict
from statistics import quantiles


# Расчёт допустимых статистических границ
def calculate_bounds(values):
    if len(values) < 4:
        return None

    q1, _median, q3 = quantiles(
        values, n=4, method="inclusive"
    )

    iqr = q3 - q1

    # При нулевом IQR границы совпадают с квартилем.
    # Значения вне этой границы всё равно проверяются.
    lower = q1 - 1.5 * iqr
    upper = q3 + 1.5 * iqr

    return lower, upper


# Индексы нормализованных параметров в строке запроса SQL
PARAMETERS = {
    "pressure": (2, "МПа"),
    "flow_rate": (3, "м3/сут"),
    "temperature": (4, "C"),
}


def analyze_outliers(records):
    """Проверка IQR отдельно для каждой скважины и параметра."""
    groups = defaultdict(list)
    for record in records:
        groups[record[1]].append(record)

    checks = []
    anomalies = []
    for well_id, rows in groups.items():
        for name, (index, unit) in PARAMETERS.items():
            values = [row[index] for row in rows if row[index] is not None]
            bounds = calculate_bounds(values)
            checks.append((well_id, name, len(values), bounds))
            if bounds is None:
                continue

            lower, upper = bounds
            for row in rows:
                value = row[index]
                if value is not None and (value < lower or value > upper):
                    description = (
                        f"{name}: {value:.2f} {unit}, скважина {well_id}, "
                        f"границы IQR: {lower:.2f} - {upper:.2f}"
                    )
                    anomalies.append((row[0], name, description))

    return checks, anomalies
