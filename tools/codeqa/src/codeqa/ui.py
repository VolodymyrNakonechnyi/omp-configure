"""Desktop interface (PyQt6): repository URL in, grade, recommendations and risky files out."""
from __future__ import annotations

import sys
import webbrowser
from pathlib import Path

from PyQt6.QtCore import QThread, pyqtSignal
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QMainWindow,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from .agents.decision import ACTIONS
from .config import load_config
from .coordinator import Coordinator
from .report import LEVEL_COLOR, LEVEL_UA, write_html, write_json

EXAMPLES = ["https://github.com/psf/requests", "https://github.com/pallets/click", "https://github.com/encode/httpx"]


class Worker(QThread):
    progress = pyqtSignal(str)
    done = pyqtSignal(object)
    failed = pyqtSignal(str)

    def __init__(self, source: str, at: str | None):
        super().__init__()
        self.source, self.at = source, at

    def run(self) -> None:
        try:
            board = Coordinator(load_config(), at=self.at, progress=lambda a, s: self.progress.emit(f"[{a}] {s}")).run(self.source)
            self.done.emit(board)
        except Exception as exc:
            self.failed.emit(f"{type(exc).__name__}: {exc}")


class Window(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Аналіз якості коду GitHub-проєктів")
        self.resize(1200, 760)
        self.source = QLineEdit(EXAMPLES[0])
        self.at = QLineEdit()
        self.at.setPlaceholderText("дата знімка, напр. 2024-06-01 (порожньо – остання версія)")
        self.run_button = QPushButton("Аналізувати")
        self.open_button = QPushButton("Відкрити HTML-звіт")
        self.open_button.setEnabled(False)
        self.summary = QLabel("Вкажіть URL GitHub-репозиторію або локальну теку і натисніть «Аналізувати».")
        self.summary.setWordWrap(True)
        self.recommendations = QListWidget()
        self.recommendations.setWordWrap(True)
        self.table = QTableWidget(0, 8)
        self.table.setHorizontalHeaderLabels(["Файл", "Ризик", "Оцінка", "SLOC", "CC max", "MI", "Комітів за рік", "Дії"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(7, QHeaderView.ResizeMode.Stretch)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumHeight(140)
        top = QHBoxLayout()
        top.addWidget(QLabel("Репозиторій:"))
        top.addWidget(self.source, 3)
        top.addWidget(self.at, 2)
        top.addWidget(self.run_button)
        top.addWidget(self.open_button)
        split = QSplitter()
        left = QWidget()
        lv = QVBoxLayout(left)
        lv.addWidget(QLabel("Рекомендації агента рішення"))
        lv.addWidget(self.recommendations)
        split.addWidget(left)
        split.addWidget(self.table)
        split.setSizes([380, 820])
        root = QWidget()
        layout = QVBoxLayout(root)
        layout.addLayout(top)
        layout.addWidget(self.summary)
        layout.addWidget(split, 1)
        layout.addWidget(QLabel("Журнал агентів"))
        layout.addWidget(self.log)
        self.setCentralWidget(root)
        self.run_button.clicked.connect(self.start)
        self.open_button.clicked.connect(lambda: webbrowser.open(self.report.resolve().as_uri()))
        self.report = Path("artifacts/analysis/ui/report.html")

    def start(self) -> None:
        self.run_button.setEnabled(False)
        self.log.clear()
        self.summary.setText("Аналіз триває…")
        self.worker = Worker(self.source.text().strip(), self.at.text().strip() or None)
        self.worker.progress.connect(self.log.appendPlainText)
        self.worker.done.connect(self.show_board)
        self.worker.failed.connect(self.show_error)
        self.worker.start()

    def show_error(self, text: str) -> None:
        self.run_button.setEnabled(True)
        self.summary.setText(f"Помилка: {text}")

    def show_board(self, board) -> None:
        self.run_button.setEnabled(True)
        rm = board.repo_metrics
        self.summary.setText(
            f"<b>Оцінка {rm['grade']}</b> · індекс якості {rm['quality_index']:.1f}/100 · файлів {int(rm['source_files'])} · "
            f"SLOC {int(rm['sloc'])} · MI {rm.get('mi_weighted', 0):.1f} · вразливостей {int(rm.get('security_issues', 0))} · "
            f"дублювання {rm.get('dup_ratio', 0):.1%} · модулів з тестами {rm.get('modules_with_tests', 0):.0%} · знімок {str(board.snapshot)[:10]}"
        )
        self.recommendations.clear()
        for r in board.recommendations:
            self.recommendations.addItem(f"{r['title']}: {len(r['files'])} файл(ів)\n   " + ", ".join(r["files"][:4]) + (" …" if len(r["files"]) > 4 else ""))
        files = sorted(board.files.values(), key=lambda r: r.risk, reverse=True)
        self.table.setRowCount(len(files))
        for row, rec in enumerate(files):
            m = rec.metrics
            values = [rec.path, LEVEL_UA[rec.risk_level], f"{rec.risk:.2f}", str(int(m.get("sloc", 0))), str(int(m.get("cc_max", 0))),
                      f"{m.get('mi', 0):.0f}", str(int(m.get("commits", 0))), "; ".join(ACTIONS[a] for a in rec.actions)]
            for col, value in enumerate(values):
                item = QTableWidgetItem(value)
                if col == 1:
                    item.setForeground(QColor(LEVEL_COLOR[rec.risk_level]))
                self.table.setItem(row, col, item)
        write_json(board, self.report.with_suffix(".json"))
        write_html(board, self.report)
        self.open_button.setEnabled(True)


def main() -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    window = Window()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
