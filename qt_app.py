import json
import os
import sys
import datetime as dt

from PySide6.QtCore import Qt, QSize, QDate
from PySide6.QtGui import QFont, QPainter, QPen, QColor, QTextCharFormat, QTextCharFormat
from PySide6.QtWidgets import (
    QApplication, QWidget, QHBoxLayout, QVBoxLayout, QLabel, QLineEdit, QPushButton,
    QScrollArea, QFrame, QMessageBox, QCalendarWidget, QDialog, QCheckBox
)


def get_data_file():
    """Получить путь к файлу данных, учитывая режим работы (бинарник или скрипт)"""
    if getattr(sys, 'frozen', False):
        # Работаем в бинарнике (PyInstaller)
        base_path = sys._MEIPASS
        data_dir = os.path.join(os.path.expanduser("~"), ".config", "planstracker")
        os.makedirs(data_dir, exist_ok=True)
        return os.path.join(data_dir, "tracker_data.json")
    else:
        # Работаем как скрипт
        return os.path.join(os.path.dirname(os.path.abspath(__file__)), "tracker_data.json")


DATA_FILE = get_data_file()


def iso_today() -> str:
    return dt.date.today().isoformat()


def iso_add_days(iso: str, days: int) -> str:
    d = dt.date.fromisoformat(iso)
    return (d + dt.timedelta(days=days)).isoformat()


def load_data():
    if not os.path.exists(DATA_FILE):
        t = iso_today()
        return {"current_day": t, "tasks_by_day": {t: []}, "history": []}

    with open(DATA_FILE, "r", encoding="utf-8") as f:
        data = json.load(f)

    data.setdefault("history", [])
    data.setdefault("tasks_by_day", {})
    data.setdefault("current_day", iso_today())
    data["tasks_by_day"].setdefault(data["current_day"], [])
    return data


def save_data(data):
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def calc_percent(tasks) -> float:
    if not tasks:
        return 0.0
    done = sum(1 for t in tasks if t.get("done"))
    return 100.0 * done / len(tasks)


def upsert_history(history, day: str, percent: float):
    # replace if exists, else append, keep sorted
    out = [h for h in history if h.get("day") != day]
    out.append({"day": day, "percent": percent})
    out.sort(key=lambda x: x["day"])
    return out


class CircularProgressWidget(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.percent = 0.0
        self.setMinimumSize(300, 300)
        
    def set_percent(self, value: float):
        self.percent = max(0.0, min(100.0, value))
        self.update()
        
    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        
        size = min(self.width(), self.height()) - 20
        rect_size = size - 60
        x = (self.width() - rect_size) // 2
        y = (self.height() - rect_size) // 2
        
        # Фон круга
        pen_bg = QPen(QColor("#1b1b1f"), 16, Qt.SolidLine, Qt.RoundCap)
        painter.setPen(pen_bg)
        painter.drawArc(x, y, rect_size, rect_size, 0, 360 * 16)
        
        # Прогресс - фиолетовый
        if self.percent > 0:
            pen_progress = QPen(QColor("#a855f7"), 16, Qt.SolidLine, Qt.RoundCap)
            painter.setPen(pen_progress)
            # Начинаем сверху (90 градусов = -90 * 16)
            start_angle = -90 * 16
            span_angle = int(self.percent * 3.6 * 16)  # 360 градусов = 100%
            painter.drawArc(x, y, rect_size, rect_size, start_angle, span_angle)
        
        # Текст в центре
        painter.setPen(QColor("#efefef"))
        font = QFont("Inter", 48, QFont.Bold)
        painter.setFont(font)
        text = f"{int(self.percent)}%"
        text_rect = painter.fontMetrics().boundingRect(text)
        text_x = (self.width() - text_rect.width()) // 2
        text_y = (self.height() + text_rect.height()) // 2 - 10
        painter.drawText(text_x, text_y, text)
        
        # Подпись
        font_small = QFont("Inter", 14)
        painter.setFont(font_small)
        painter.setPen(QColor("#bdbdbd"))
        label = "Today"
        label_rect = painter.fontMetrics().boundingRect(label)
        label_x = (self.width() - label_rect.width()) // 2
        label_y = text_y + 45
        painter.drawText(label_x, label_y, label)


class CalendarDialog(QDialog):
    def __init__(self, current_iso: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Select Date")
        self.setModal(True)
        self.setFixedSize(340, 300)

        layout = QVBoxLayout(self)

        self.cal = QCalendarWidget(self)
        self.cal.setGridVisible(True)
        self.cal.setVerticalHeaderFormat(QCalendarWidget.NoVerticalHeader)
        self.cal.setFirstDayOfWeek(Qt.Monday)
        self.cal.setNavigationBarVisible(True)

        d = dt.date.fromisoformat(current_iso)
        qd = QDate(d.year, d.month, d.day)
        self.cal.setSelectedDate(qd)
        
        # Выделить сегодняшнюю дату только если она в текущем месяце
        self.update_today_highlight()
        
        # Обновлять выделение при смене месяца
        self.cal.currentPageChanged.connect(self.update_today_highlight)

        btn = QPushButton("Select")
        btn.clicked.connect(self.accept)

        layout.addWidget(self.cal)
        layout.addWidget(btn)

    def update_today_highlight(self):
        """Выделить сегодняшнюю дату только если она в текущем отображаемом месяце"""
        today = dt.date.today()
        today_qdate = QDate(today.year, today.month, today.day)
        
        # Проверяем, совпадает ли месяц и год с текущим отображаемым
        current_year = self.cal.yearShown()
        current_month = self.cal.monthShown()
        
        if today.year == current_year and today.month == current_month:
            # Выделяем только если сегодняшняя дата в текущем месяце
            fmt = self.cal.dateTextFormat(today_qdate)
            if fmt is None:
                fmt = QTextCharFormat()
            fmt.setForeground(QColor("#f2f2f2"))
            fmt.setBackground(QColor("#3a3a3f"))
            self.cal.setDateTextFormat(today_qdate, fmt)
        else:
            # Убираем выделение если месяц не совпадает
            fmt = QTextCharFormat()
            self.cal.setDateTextFormat(today_qdate, fmt)
    
    def selected_iso(self) -> str:
        qd = self.cal.selectedDate()
        return dt.date(qd.year(), qd.month(), qd.day()).isoformat()


class TaskRow(QFrame):
    def __init__(self, text: str, done: bool, on_toggle, on_delete):
        super().__init__()
        self.setObjectName("TaskRow")
        self.setFrameShape(QFrame.NoFrame)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(10)

        self.cb = QCheckBox()
        self.cb.setChecked(done)
        self.cb.stateChanged.connect(lambda _: self.update_style())
        self.cb.stateChanged.connect(lambda _: on_toggle())

        self.lbl = QLabel(text)
        self.lbl.setWordWrap(True)

        self.del_btn = QPushButton("Delete")
        self.del_btn.setObjectName("GhostButton")
        self.del_btn.setFixedWidth(90)
        self.del_btn.clicked.connect(on_delete)

        layout.addWidget(self.cb, 0, Qt.AlignTop)
        layout.addWidget(self.lbl, 1)
        layout.addWidget(self.del_btn, 0, Qt.AlignTop)
        
        self.update_style()
    
    def update_style(self):
        if self.cb.isChecked():
            self.lbl.setStyleSheet("color: #888888; text-decoration: line-through;")
        else:
            self.lbl.setStyleSheet("color: #efefef;")


class App(QWidget):
    def __init__(self):
        super().__init__()
        self.data = load_data()

        self.setWindowTitle("Daily Task Tracker")
        self.resize(980, 620)

        root = QHBoxLayout(self)
        root.setContentsMargins(14, 14, 14, 14)
        root.setSpacing(14)

        # left panel
        self.left = QFrame()
        self.left.setObjectName("Panel")
        left_layout = QVBoxLayout(self.left)
        left_layout.setContentsMargins(16, 16, 16, 16)
        left_layout.setSpacing(12)

        # header row: prev / date button / next
        header = QHBoxLayout()
        header.setSpacing(10)

        self.prev_btn = QPushButton("←")
        self.prev_btn.setFixedSize(QSize(42, 38))
        self.prev_btn.setObjectName("IconButton")
        self.prev_btn.clicked.connect(lambda: self.shift_day(-1))

        self.day_btn = QPushButton("")
        self.day_btn.setObjectName("DateButton")
        self.day_btn.setFixedHeight(38)
        self.day_btn.clicked.connect(self.pick_day)

        self.next_btn = QPushButton("→")
        self.next_btn.setFixedSize(QSize(42, 38))
        self.next_btn.setObjectName("IconButton")
        self.next_btn.clicked.connect(lambda: self.shift_day(+1))

        header.addWidget(self.prev_btn)
        header.addWidget(self.day_btn, 1)
        header.addWidget(self.next_btn)

        self.progress_lbl = QLabel("")
        self.progress_lbl.setObjectName("SubtleText")

        # add task row
        add_row = QHBoxLayout()
        add_row.setSpacing(10)
        self.input = QLineEdit()
        self.input.setPlaceholderText("New task…")
        self.add_btn = QPushButton("Add")
        self.add_btn.setObjectName("PrimaryButton")
        self.add_btn.setFixedWidth(130)
        self.add_btn.clicked.connect(self.add_task)
        self.input.returnPressed.connect(self.add_task)

        add_row.addWidget(self.input, 1)
        add_row.addWidget(self.add_btn)

        # scroll for tasks
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)

        self.tasks_container = QFrame()
        self.tasks_container.setObjectName("TasksContainer")
        self.tasks_v = QVBoxLayout(self.tasks_container)
        self.tasks_v.setContentsMargins(0, 0, 0, 0)
        self.tasks_v.setSpacing(10)
        self.tasks_v.addStretch(1)

        self.scroll.setWidget(self.tasks_container)

        # bottom buttons
        bottom = QHBoxLayout()
        bottom.setSpacing(10)

        self.reset_btn = QPushButton("Reset All")
        self.reset_btn.setObjectName("DangerButton")
        self.reset_btn.clicked.connect(self.reset_all)

        bottom.addWidget(self.reset_btn, 1)

        left_layout.addLayout(header)
        left_layout.addWidget(self.progress_lbl)
        left_layout.addLayout(add_row)
        left_layout.addWidget(self.scroll, 1)
        left_layout.addLayout(bottom)

        # right panel (circular progress)
        self.right = QFrame()
        self.right.setObjectName("Panel")
        right_layout = QVBoxLayout(self.right)
        right_layout.setContentsMargins(16, 16, 16, 16)
        right_layout.setSpacing(10)

        title = QLabel("Progress")
        title.setObjectName("TitleText")

        # Круговой прогресс-индикатор
        self.circular_progress = CircularProgressWidget()
        right_layout.addWidget(self.circular_progress, 1, Qt.AlignCenter)

        root.addWidget(self.left, 1)
        root.addWidget(self.right, 1)

        self.apply_style()
        self.refresh()

    # ---------- data helpers ----------
    def current_day(self) -> str:
        return self.data["current_day"]

    def tasks_for_day(self, iso: str):
        self.data["tasks_by_day"].setdefault(iso, [])
        return self.data["tasks_by_day"][iso]

    def current_tasks(self):
        return self.tasks_for_day(self.current_day())

    def persist_current_day_percent(self):
        day = self.current_day()
        pct = calc_percent(self.current_tasks())
        self.data["history"] = upsert_history(self.data.get("history", []), day, pct)

    # ---------- UI actions ----------
    def shift_day(self, delta: int):
        # сохранить прогресс текущего дня перед уходом
        self.persist_current_day_percent()
        self.data["current_day"] = iso_add_days(self.current_day(), delta)
        self.data["tasks_by_day"].setdefault(self.current_day(), [])
        save_data(self.data)
        self.refresh()

    def pick_day(self):
        self.persist_current_day_percent()
        dlg = CalendarDialog(self.current_day(), self)
        if dlg.exec() == QDialog.Accepted:
            self.data["current_day"] = dlg.selected_iso()
            self.data["tasks_by_day"].setdefault(self.current_day(), [])
            save_data(self.data)
            self.refresh()

    def add_task(self):
        text = self.input.text().strip()
        if not text:
            return
        self.current_tasks().append({"text": text, "done": False})
        self.input.clear()
        save_data(self.data)
        self.refresh()

    def toggle_task(self, idx: int):
        tasks = self.current_tasks()
        if 0 <= idx < len(tasks):
            tasks[idx]["done"] = not bool(tasks[idx].get("done"))
        save_data(self.data)
        self.refresh()

    def delete_task(self, idx: int):
        tasks = self.current_tasks()
        if 0 <= idx < len(tasks):
            tasks.pop(idx)
        save_data(self.data)
        self.refresh()

    def reset_all(self):
        ok = QMessageBox.question(self, "Reset", "Delete all tasks and history?") == QMessageBox.Yes
        if not ok:
            return
        t = iso_today()
        self.data = {"current_day": t, "tasks_by_day": {t: []}, "history": []}
        save_data(self.data)
        self.refresh()

    # ---------- rendering ----------
    def refresh(self):
        day = self.current_day()
        today = iso_today()
        
        # Форматируем дату красиво
        d = dt.date.fromisoformat(day)
        if day == today:
            date_text = f"Today ({d.strftime('%d.%m.%Y')})"
        else:
            date_text = d.strftime('%d.%m.%Y')
        self.day_btn.setText(date_text)

        tasks = self.current_tasks()
        pct = calc_percent(tasks)
        self.progress_lbl.setText(f"Completed: {pct:.0f}%   •   Tasks: {len(tasks)}")

        # rebuild task list
        # remove all widgets except the last stretch
        while self.tasks_v.count() > 1:
            item = self.tasks_v.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()

        for i, t in enumerate(tasks):
            row = TaskRow(
                t.get("text", ""),
                bool(t.get("done")),
                on_toggle=lambda i=i: self.toggle_task(i),
                on_delete=lambda i=i: self.delete_task(i),
            )
            self.tasks_v.insertWidget(i, row)

        self.update_circular_progress()

    def update_circular_progress(self):
        # Показываем прогресс выбранного дня
        day = self.current_day()
        tasks = self.tasks_for_day(day)
        pct = calc_percent(tasks)
        self.circular_progress.set_percent(pct)

    def apply_style(self):
        # монохромный стиль: чёрный фон, серые панели, белый текст
        self.setStyleSheet("""
            QWidget {
                background: #0b0b0c;
                color: #efefef;
                font-family: Inter, SF Pro Display, Segoe UI, Arial;
                font-size: 14px;
            }
            #Panel {
                background: #111113;
                border: 1px solid #1b1b1f;
                border-radius: 18px;
            }
            #TitleText {
                font-size: 18px;
                font-weight: 700;
                color: #f2f2f2;
            }
            #SubtleText {
                color: #bdbdbd;
            }
            QLineEdit {
                background: #0f0f11;
                border: 1px solid #232327;
                border-radius: 12px;
                padding: 10px 12px;
                selection-background-color: #ffffff;
                selection-color: #000000;
            }
            QLineEdit:focus {
                border: 1px solid #3a3a3f;
            }
            QPushButton {
                background: #141416;
                border: 1px solid #232327;
                border-radius: 12px;
                padding: 10px 12px;
            }
            QPushButton:hover {
                border: 1px solid #3a3a3f;
                background: #151518;
            }
            QPushButton:pressed {
                background: #101012;
            }
            #PrimaryButton {
                background: #f2f2f2;
                color: #000000;
                border: 1px solid #f2f2f2;
                font-weight: 700;
            }
            #PrimaryButton:hover {
                background: #ffffff;
                border: 1px solid #ffffff;
            }
            #DangerButton {
                background: #1a1a1c;
                border: 1px solid #3a1f1f;
                color: #ffb4b4;
                font-weight: 600;
            }
            #DangerButton:hover {
                background: #201113;
            }
            #IconButton {
                font-weight: 700;
                border-radius: 12px;
            }
            #DateButton {
                text-align: left;
                font-weight: 700;
            }
            #GhostButton {
                background: transparent;
                border: 1px solid #232327;
                color: #cfcfcf;
            }
            #GhostButton:hover {
                border: 1px solid #3a3a3f;
                color: #ffffff;
            }
            #TaskRow {
                background: #0f0f11;
                border: 1px solid #1f1f23;
                border-radius: 14px;
            }
            QScrollArea {
                background: transparent;
            }
            QScrollBar:vertical {
                background: transparent;
                width: 10px;
                margin: 6px 4px 6px 4px;
            }
            QScrollBar::handle:vertical {
                background: #2a2a2f;
                border-radius: 5px;
                min-height: 30px;
            }
            QScrollBar::handle:vertical:hover {
                background: #3a3a40;
            }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
                height: 0px;
            }
            QCheckBox::indicator {
                width: 18px;
                height: 18px;
                border-radius: 6px;
                border: 1px solid #3a3a3f;
                background: #0b0b0c;
            }
            QCheckBox::indicator:checked {
                background: #f2f2f2;
                border: 1px solid #f2f2f2;
            }
            QCalendarWidget {
                background-color: #111113;
                border: 1px solid #1b1b1f;
                border-radius: 12px;
            }
            QCalendarWidget QTableView {
                selection-background-color: #a855f7;
                selection-color: #ffffff;
                gridline-color: #1b1b1f;
                background-color: #111113;
                alternate-background-color: #0f0f11;
            }
            QCalendarWidget QTableView:enabled {
                color: #efefef;
                background-color: #111113;
            }
            QCalendarWidget QTableView:enabled:hover {
                background-color: #151518;
            }
            QCalendarWidget QHeaderView::section {
                background-color: #0f0f11;
                color: #efefef;
                padding: 8px;
                border: none;
                font-weight: 600;
            }
            QCalendarWidget QAbstractItemView:enabled {
                color: #efefef;
                selection-background-color: #a855f7;
                selection-color: #ffffff;
            }
            QCalendarWidget QSpinBox {
                background-color: #0f0f11;
                border: 1px solid #232327;
                border-radius: 6px;
                color: #efefef;
                padding: 4px;
            }
            QCalendarWidget QToolButton {
                background-color: #141416;
                border: 1px solid #232327;
                border-radius: 6px;
                color: #efefef;
                padding: 6px;
            }
            QCalendarWidget QToolButton:hover {
                background-color: #1a1a1c;
                border: 1px solid #3a3a3f;
            }
        """)


def main():
    """Точка входа для приложения"""
    app = QApplication([])
    app.setFont(QFont("Inter", 10))
    w = App()
    w.show()
    app.exec()


if __name__ == "__main__":
    main()
