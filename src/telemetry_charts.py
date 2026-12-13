from matplotlib.dates import AutoDateLocator, ConciseDateFormatter
from matplotlib.figure import Figure

# Непригодные для расчёта записи остаются в журнале ошибок, а не на графике.
PLOTTABLE_STATUSES = ("VALID", "NORMALIZED", "OUTLIER", "INCONSISTENT")


def prepare_series(rows, column):
    """Строка: время, давление, дебит, температура, итоговый статус."""
    points = []
    for row in rows:
        if row[4] in PLOTTABLE_STATUSES and row[column] is not None:
            points.append((row[0], row[column], row[4]))
    return sorted(points, key=lambda point: point[0])


def build_figure(rows, *, panel="#1E293B", background="#101827", gray="#94A3B8"):
    figure = Figure(figsize=(9, 6), dpi=100, facecolor=panel)
    series = ((1, "Давление, МПа", "#38BDF8"),
              (2, "Дебит, м³/сут", "#22C55E"),
              (3, "Температура, °C", "#60A5FA"))
    markers = (("OUTLIER", "Выброс", "#EAB308", "D"),
               ("INCONSISTENT", "Несогласованность", "#F97316", "X"))
    for index, (column, label, color) in enumerate(series):
        axis = figure.add_subplot(3, 1, index + 1)
        axis.set_facecolor(background)
        points = prepare_series(rows, column)
        axis.plot([point[0] for point in points], [point[1] for point in points],
                  marker="o", markersize=4, color=color, linewidth=1.5)
        for status, title, marker_color, marker in markers:
            selected = [point for point in points if point[2] == status]
            axis.scatter([point[0] for point in selected], [point[1] for point in selected],
                         color=marker_color, marker=marker, s=55, zorder=4, label=title)
        axis.set_ylabel(label, color="white", fontsize=9)
        axis.tick_params(colors=gray, labelsize=8)
        axis.grid(alpha=0.15)
        locator = AutoDateLocator(minticks=3, maxticks=6)
        axis.xaxis.set_major_locator(locator)
        axis.xaxis.set_major_formatter(ConciseDateFormatter(locator))
        axis.xaxis.get_offset_text().set_color(gray)
        for spine in axis.spines.values():
            spine.set_color("#334155")
        if index == 0:
            axis.legend(loc="best", fontsize=8, facecolor=panel, labelcolor="white")
        if index == 2:
            axis.set_xlabel("Время, UTC", color=gray, fontsize=9)
    figure.tight_layout()
    return figure
