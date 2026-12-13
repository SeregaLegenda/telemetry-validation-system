
import queue
import subprocess
import sys
import threading
from pathlib import Path
from tkinter import messagebox, ttk

import customtkinter as ctk
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg

from database import get_connection
from quality_report import export_report, load_report
from telemetry_charts import build_figure

ROOT = Path(__file__).resolve().parent.parent

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")

BG = "#101827"
PANEL = "#1E293B"
BLUE = "#2563EB"
GREEN = "#22C55E"
RED = "#EF4444"
GRAY = "#94A3B8"

STATUSES = {
    "VALID": ("Корректные", GREEN),
    "NORMALIZED": ("Нормализованные", "#38BDF8"),
    "INVALID": ("Ошибочные", RED),
    "OUTLIER": ("Выбросы", "#EAB308"),
    "INCONSISTENT": ("Несогласованные", "#F97316")
}


def query(sql, *params):
    connection = get_connection()
    try:
        cursor = connection.cursor()
        cursor.execute(sql, *params)
        return cursor.fetchall()
    finally:
        connection.close()


class TelemetryApp(ctk.CTk):

    def __init__(self):
        super().__init__()

        self.title("Система контроля телеметрии")
        self.geometry("1350x850")
        self.minsize(1000, 650)
        self.configure(fg_color=BG)

        self.events = queue.Queue()
        self.busy = False
        self.buttons = []

        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self.sidebar = ctk.CTkFrame(
            self, width=220, corner_radius=0,
            fg_color=PANEL
        )
        self.sidebar.grid(row=0, column=0, sticky="nsew")
        self.sidebar.grid_propagate(False)

        ctk.CTkLabel(
            self.sidebar,
            text="TELEMETRY\nCONTROL",
            font=("Segoe UI", 25, "bold")
        ).pack(pady=(30, 35))

        menu = [
            ("Главная", self.dashboard),
            ("Скважины", self.wells),
            ("Исходные показания", self.raw_data),
            ("Обработанные данные", self.validated),
            ("Журнал ошибок", self.errors),
            ("Правила проверки", self.rules),
            ("Графики", self.charts),
            ("Отчёт о качестве", self.quality_report),
            ("Обмен с 1С", self.exchange)
        ]

        for name, command in menu:
            self.add_menu(name, command)

        self.add_menu(
            "Запустить обработку",
            lambda: self.run_script("main.py"),
            BLUE
        )

        ctk.CTkLabel(
            self.sidebar,
            text="Трунов Сергей\nИСП-41",
            text_color=GRAY
        ).pack(side="bottom", pady=25)

        self.content = ctk.CTkFrame(
            self, fg_color=BG, corner_radius=0
        )
        self.content.grid(
            row=0, column=1, sticky="nsew",
            padx=20, pady=20
        )

        self.status = ctk.CTkLabel(
            self, text="Система готова",
            text_color=GRAY, anchor="w"
        )
        self.status.grid(
            row=1, column=1, sticky="ew",
            padx=25, pady=(0, 10)
        )

        self.setup_tables()
        self.after(150, self.poll_events)
        self.open_page(self.dashboard)

    def add_menu(self, text, command, color="transparent"):
        button = ctk.CTkButton(
            self.sidebar,
            text=text,
            command=lambda: self.open_page(command),
            fg_color=color,
            hover_color="#334155",
            anchor="w",
            height=42,
            font=("Segoe UI", 14)
        )
        button.pack(fill="x", padx=12, pady=4)
        self.buttons.append(button)

    def open_page(self, command):
        if self.busy:
            return

        try:
            command()
        except Exception as error:
            messagebox.showerror("Ошибка", str(error))
            self.status.configure(
                text="Ошибка выполнения операции",
                text_color=RED
            )

    def clear(self, title, description=""):
        for widget in self.content.winfo_children():
            widget.destroy()

        ctk.CTkLabel(
            self.content, text=title,
            font=("Segoe UI", 28, "bold"),
            anchor="w"
        ).pack(fill="x", pady=(5, 5))

        if description:
            ctk.CTkLabel(
                self.content, text=description,
                text_color=GRAY, anchor="w"
            ).pack(fill="x", pady=(0, 20))

    def dashboard(self):
        wells = query("SELECT COUNT(*) FROM Wells")[0][0]
        raw = query("SELECT COUNT(*) FROM RawTelemetry")[0][0]

        errors = query(
            "SELECT COUNT(*) FROM ValidationErrors"
        )[0][0]

        stats = dict(query("""
            SELECT quality_status, COUNT(*)
            FROM ValidatedTelemetry
            GROUP BY quality_status
        """))

        total = sum(stats.values())

        self.clear(
            "Панель мониторинга",
            "Контроль качества телеметрии кустовой площадки"
        )

        cards = ctk.CTkFrame(
            self.content, fg_color="transparent"
        )
        cards.pack(fill="x", pady=10)

        values = [
            ("Скважины", wells, "#FFFFFF"),
            ("Исходные показания", raw, "#38BDF8"),
            ("Обработано", total, GREEN),
            ("Нарушения", errors, RED)
        ]

        for index, (name, value, color) in enumerate(values):
            cards.grid_columnconfigure(index, weight=1)

            card = ctk.CTkFrame(
                cards, fg_color=PANEL, corner_radius=12
            )
            card.grid(
                row=0, column=index,
                sticky="nsew", padx=5
            )

            ctk.CTkLabel(
                card, text=name,
                text_color=GRAY
            ).pack(pady=(18, 5))

            ctk.CTkLabel(
                card, text=str(value),
                font=("Segoe UI", 36, "bold"),
                text_color=color
            ).pack(pady=(0, 18))

        quality = ctk.CTkFrame(
            self.content, fg_color=PANEL
        )
        quality.pack(fill="x", pady=20)

        ctk.CTkLabel(
            quality, text="Качество телеметрии",
            font=("Segoe UI", 21, "bold")
        ).pack(anchor="w", padx=20, pady=20)

        for status, (label, color) in STATUSES.items():
            count = stats.get(status, 0)

            row = ctk.CTkFrame(
                quality, fg_color="transparent"
            )
            row.pack(fill="x", padx=20, pady=9)

            ctk.CTkLabel(
                row, text=label,
                width=150, anchor="w"
            ).pack(side="left")

            bar = ctk.CTkProgressBar(
                row, progress_color=color,
                height=13
            )
            bar.pack(
                side="left", fill="x",
                expand=True, padx=15
            )
            bar.set(count / total if total else 0)

            ctk.CTkLabel(
                row, text=str(count),
                width=40
            ).pack(side="right")

        ctk.CTkButton(
            self.content,
            text="Запустить обработку телеметрии",
            height=48,
            font=("Segoe UI", 16, "bold"),
            command=lambda: self.run_script("main.py")
        ).pack(fill="x", pady=10)

        ctk.CTkButton(
            self.content,
            text="Обновить статистику",
            height=38,
            fg_color=PANEL,
            command=lambda: self.open_page(self.dashboard)
        ).pack(fill="x", pady=5)

        self.status.configure(
            text="SQL Server подключён",
            text_color=GREEN
        )

    def setup_tables(self):
        style = ttk.Style(self)
        style.theme_use("clam")

        style.configure(
            "Treeview",
            background=PANEL,
            foreground="white",
            fieldbackground=PANEL,
            rowheight=32,
            borderwidth=0,
            font=("Segoe UI", 11)
        )

        style.configure(
            "Treeview.Heading",
            background="#334155",
            foreground="white",
            font=("Segoe UI", 11, "bold")
        )

        style.map(
            "Treeview",
            background=[("selected", BLUE)],
            foreground=[("selected", "white")]
        )

    def format_value(self, value):
        if value is None:
            return "—"
        if isinstance(value, float):
            return f"{value:.3f}".rstrip("0").rstrip(".")
        return str(value)

    def show_table(self, title, columns, rows, widths=None):
        self.clear(
            title, f"Количество записей: {len(rows)}"
        )

        self.render_table(self.content, columns, rows, widths)

    def render_table(self, parent, columns, rows, widths=None):
        frame = ctk.CTkFrame(parent, fg_color=PANEL)
        frame.pack(fill="both", expand=True)

        tree = ttk.Treeview(
            frame, columns=columns, show="headings"
        )

        vertical = ttk.Scrollbar(
            frame, orient="vertical", command=tree.yview
        )
        horizontal = ttk.Scrollbar(
            frame, orient="horizontal", command=tree.xview
        )

        tree.configure(
            yscrollcommand=vertical.set,
            xscrollcommand=horizontal.set
        )

        frame.grid_rowconfigure(0, weight=1)
        frame.grid_columnconfigure(0, weight=1)

        tree.grid(row=0, column=0, sticky="nsew")
        vertical.grid(row=0, column=1, sticky="ns")
        horizontal.grid(row=1, column=0, sticky="ew")

        for index, column in enumerate(columns):
            tree.heading(column, text=column)
            width = widths[index] if widths else 130

            tree.column(
                column, width=width,
                minwidth=70, anchor="center"
            )

        tree.tag_configure("even", background=PANEL)
        tree.tag_configure("odd", background="#172233")
        tree.tag_configure("bad", foreground="#FCA5A5")
        tree.tag_configure("good", foreground="#86EFAC")

        for index, row in enumerate(rows):
            tags = ["even" if index % 2 == 0 else "odd"]

            if any(
                value in ("INVALID", "OUTLIER", "INCONSISTENT")
                for value in row
            ):
                tags.append("bad")
            elif any(
                value in ("VALID", "NORMALIZED")
                for value in row
            ):
                tags.append("good")

            tree.insert(
                "", "end",
                values=[self.format_value(v) for v in row],
                tags=tags
            )

    def wells(self):
        rows = query("""
            SELECT well_id, well_name, cluster_name, status
            FROM Wells
            ORDER BY well_id
        """)

        self.show_table(
            "Справочник скважин",
            ["ID", "Скважина", "Кустовая площадка", "Статус"],
            rows, [80, 250, 300, 180]
        )

    def raw_data(self):
        rows = query("""
            SELECT r.telemetry_id, w.well_name,
                   r.pressure, r.pressure_unit,
                   r.flow_rate, r.flow_unit,
                   r.temperature, r.temperature_unit,
                   CONVERT(VARCHAR(19), r.recorded_at, 120)
            FROM RawTelemetry r
            JOIN Wells w ON r.well_id = w.well_id
            ORDER BY r.telemetry_id
        """)

        self.show_table(
            "Исходная телеметрия",
            ["ID", "Скважина", "Давление", "Ед. давления",
             "Дебит", "Ед. дебита", "Температура",
             "Ед. температуры", "Дата и время (UTC)"],
            rows
        )

    def validated(self):
        rows = query("""
            SELECT v.telemetry_id, w.well_name,
                   v.pressure_mpa, v.flow_m3_day,
                   v.temperature_c, v.quality_status,
                   CONVERT(VARCHAR(19), v.processed_at, 120)
            FROM ValidatedTelemetry v
            JOIN RawTelemetry r
                ON v.telemetry_id = r.telemetry_id
            JOIN Wells w ON r.well_id = w.well_id
            ORDER BY v.telemetry_id
        """)

        self.show_table(
            "Обработанная телеметрия",
            ["ID", "Скважина", "Давление, МПа",
             "Дебит, м³/сут", "Температура, °C",
             "Качество", "Дата обработки (UTC)"],
            rows, [70, 140, 150, 150, 150, 150, 190]
        )

    def errors(self):
        rows = query("""
            SELECT e.error_id, e.telemetry_id,
                   w.well_name, e.error_type,
                   e.description,
                   CONVERT(VARCHAR(19), e.created_at, 120)
            FROM ValidationErrors e
            JOIN RawTelemetry r
                ON e.telemetry_id = r.telemetry_id
            JOIN Wells w ON r.well_id = w.well_id
            ORDER BY e.error_id
        """)

        self.show_table(
            "Журнал ошибок",
            ["ID", "ID показания", "Скважина",
             "Тип ошибки", "Описание", "Дата (UTC)"],
            rows, [65, 110, 130, 190, 450, 180]
        )

    def rules(self):
        rows = query("""
            SELECT parameter_name, min_value,
                   max_value, unit,
                   CASE WHEN is_active = 1
                        THEN N'Активно'
                        ELSE N'Отключено' END
            FROM ValidationRules
            ORDER BY rule_id
        """)

        self.show_table(
            "Правила проверки параметров",
            ["Параметр", "Минимум", "Максимум",
             "Единица измерения", "Статус"],
            rows, [200, 150, 150, 180, 160]
        )

    def charts(self):
        wells = query("""
            SELECT well_id, well_name
            FROM Wells ORDER BY well_id
        """)

        self.clear(
            "Графики телеметрии",
            "Показания по скважинам: выбросы и несогласованности выделены"
        )

        if not wells:
            ctk.CTkLabel(
                self.content, text="Нет доступных скважин"
            ).pack()
            return

        well_map = {name: identifier for identifier, name in wells}

        controls = ctk.CTkFrame(
            self.content, fg_color="transparent"
        )
        controls.pack(fill="x", pady=5)

        ctk.CTkLabel(
            controls, text="Выберите скважину:"
        ).pack(side="left", padx=10)

        selector = ctk.CTkComboBox(
            controls, values=list(well_map.keys()),
            width=250, state="readonly"
        )
        selector.pack(side="left", padx=10)
        selector.set(next(iter(well_map)))

        graph_frame = ctk.CTkFrame(
            self.content, fg_color=PANEL
        )
        graph_frame.pack(fill="both", expand=True, pady=15)

        def draw():
            rows = query("""
                SELECT r.recorded_at,
                       v.pressure_mpa,
                       v.flow_m3_day,
                       v.temperature_c, v.quality_status
                FROM ValidatedTelemetry v
                JOIN RawTelemetry r
                    ON v.telemetry_id = r.telemetry_id
                WHERE r.well_id = ?
                  AND v.quality_status IN ('VALID', 'NORMALIZED', 'OUTLIER', 'INCONSISTENT')
                ORDER BY r.recorded_at, r.telemetry_id
            """, well_map[selector.get()])

            for widget in graph_frame.winfo_children():
                widget.destroy()

            if not rows:
                ctk.CTkLabel(
                    graph_frame,
                    text="Нет обработанных показаний для графика"
                ).pack(pady=30)
                return

            figure = build_figure(rows, panel=PANEL, background=BG, gray=GRAY)

            canvas = FigureCanvasTkAgg(
                figure, master=graph_frame
            )
            canvas.draw()
            canvas.get_tk_widget().pack(
                fill="both", expand=True
            )

        ctk.CTkButton(
            controls, text="Построить графики",
            command=lambda: self.open_page(draw)
        ).pack(side="left", padx=10)

        draw()

    def quality_report(self):
        self.clear("Отчёт о качестве данных", "Период UTC; пустые даты — весь период")
        controls = ctk.CTkFrame(self.content, fg_color=PANEL)
        controls.pack(fill="x", pady=(0, 10))
        ctk.CTkLabel(controls, text="С").pack(side="left", padx=8)
        first = ctk.CTkEntry(controls, placeholder_text="ГГГГ-ММ-ДД", width=120)
        first.pack(side="left", padx=5, pady=10)
        ctk.CTkLabel(controls, text="По").pack(side="left", padx=8)
        last = ctk.CTkEntry(controls, placeholder_text="ГГГГ-ММ-ДД", width=120)
        last.pack(side="left", padx=5, pady=10)
        summary = ctk.CTkLabel(self.content, text="", anchor="w")
        summary.pack(fill="x", pady=5)
        ctk.CTkLabel(
            self.content, text="Доля пригодных = (VALID + NORMALIZED) / все показания. "
            "Одно показание может иметь несколько нарушений.",
            text_color=GRAY, anchor="w", wraplength=760, justify="left"
        ).pack(fill="x", pady=(0, 5))
        tabs = ctk.CTkTabview(self.content, fg_color=PANEL)
        tabs.pack(fill="both", expand=True)
        for name in ("По скважинам", "По дням", "Нарушения"):
            tabs.add(name)
        current = None
        columns = ["ID", "Скважина", "Всего", "Норма", "Нормализ.", "Пригодные %",
                   "Нарушения", "Ошибки", "Выбросы", "Несоглас.", "Не обработано",
                   "Первое UTC", "Последнее UTC"]
        widths = [55, 125, 70, 75, 95, 115, 95, 80, 85, 95, 115, 155, 155]
        order = (0, 1, 4, 5, 6, 11, 12, 7, 8, 9, 10, 2, 3)

        def refresh():
            nonlocal current
            report = load_report(first.get().strip(), last.get().strip())
            current = report
            total = sum(row[4] for row in report.wells)
            acceptable = sum(row[5] + row[6] for row in report.wells)
            violations = sum(row[-1] for row in report.wells)
            percent = 100 * acceptable / total if total else 0
            summary.configure(text=f"Показаний: {total}  |  Пригодных: {acceptable} "
                              f"({percent:.2f}%)  |  Нарушений: {violations}")
            for name in ("По скважинам", "По дням", "Нарушения"):
                for widget in tabs.tab(name).winfo_children():
                    widget.destroy()
            well_rows = [tuple(row[i] for i in order) for row in report.wells]
            day_rows = [(*row[:3], *(row[i + 1] for i in order[2:])) for row in report.days]
            self.render_table(tabs.tab("По скважинам"), columns, well_rows, widths)
            self.render_table(tabs.tab("По дням"), [*columns[:2], "День UTC", *columns[2:]],
                              day_rows, [*widths[:2], 110, *widths[2:]])
            self.render_table(tabs.tab("Нарушения"),
                              ["ID", "Скважина", "Тип", "Параметры", "Количество"],
                              report.violations, [55, 140, 190, 300, 100])

        def save():
            refresh()
            if current is None:
                return
            paths = export_report(current)
            messagebox.showinfo("Отчёт сохранён", "\n".join(str(path) for path in paths))

        ctk.CTkButton(controls, text="Сформировать", width=135,
                      command=lambda: self.open_page(refresh)).pack(side="left", padx=8)
        ctk.CTkButton(controls, text="Экспорт CSV", width=125,
                      command=lambda: self.open_page(save)).pack(side="left", padx=8)
        refresh()

    def exchange(self):
        self.clear(
            "Обмен данными с 1С",
            "Файловая интеграция через CSV"
        )

        panel = ctk.CTkFrame(
            self.content, fg_color=PANEL
        )
        panel.pack(fill="x", pady=15)

        ctk.CTkLabel(
            panel,
            text="Экспорт результатов обработки",
            font=("Segoe UI", 20, "bold")
        ).pack(anchor="w", padx=25, pady=20)

        for name, description in [
            ("telemetry.csv", "Обработанные показания"),
            ("errors.csv", "Журнал нарушений"),
            ("summary.csv", "Сводный отчёт")
        ]:
            ctk.CTkLabel(
                panel,
                text=f"{name} — {description}",
                anchor="w"
            ).pack(fill="x", padx=25, pady=6)

        ctk.CTkButton(
            panel,
            text="Выгрузить данные для 1С",
            height=45,
            command=lambda: self.run_script("export_data.py")
        ).pack(fill="x", padx=25, pady=20)

        ctk.CTkButton(
            panel,
            text="Импортировать справочник скважин",
            height=45,
            fg_color="#334155",
            command=lambda: self.run_script("import_wells.py")
        ).pack(fill="x", padx=25, pady=(0, 20))

        ctk.CTkLabel(
            self.content,
            text=f"Каталог обмена:\n{ROOT / 'data'}",
            text_color=GRAY
        ).pack(anchor="w", pady=10)

    def run_script(self, filename):
        if self.busy:
            return

        self.clear(
            "Выполнение операции",
            f"Запуск модуля {filename}"
        )

        self.output = ctk.CTkTextbox(
            self.content,
            fg_color=PANEL,
            font=("Consolas", 13)
        )
        self.output.pack(fill="both", expand=True, pady=10)
        self.output.insert("end", "Запуск...\n\n")

        self.busy = True

        for button in self.buttons:
            button.configure(state="disabled")

        self.status.configure(
            text="Выполняется операция...",
            text_color="#EAB308"
        )

        def worker():
            try:
                process = subprocess.Popen(
                    [
                        sys.executable,
                        "-X", "utf8",
                        "-u",
                        str(ROOT / "src" / filename)
                    ],
                    cwd=str(ROOT),
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    encoding="utf-8",
                    errors="replace"
                )

                for line in process.stdout:
                    self.events.put(("line", line))

                process.wait()
                self.events.put(("done", process.returncode))

            except Exception as error:
                self.events.put(("line", str(error) + "\n"))
                self.events.put(("done", 1))

        threading.Thread(
            target=worker, daemon=True
        ).start()

    def poll_events(self):
        try:
            while True:
                event, value = self.events.get_nowait()

                if event == "line":
                    self.output.insert("end", value)
                    self.output.see("end")

                elif event == "done":
                    self.busy = False

                    for button in self.buttons:
                        button.configure(state="normal")

                    if value == 0:
                        self.status.configure(
                            text="Операция завершена. Проверьте журнал.",
                            text_color=GREEN
                        )
                    else:
                        self.status.configure(
                            text="Ошибка выполнения",
                            text_color=RED
                        )

                    self.output.configure(state="disabled")

        except queue.Empty:
            pass

        self.after(150, self.poll_events)


if __name__ == "__main__":
    app = TelemetryApp()
    app.mainloop()
