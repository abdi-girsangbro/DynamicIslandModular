from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)
from ui.file_shelf import FileShelfList


class ShelfTab(QWidget):
    """Tab 1: File Drop Shelf & Clipboard History."""
    drag_state_changed = pyqtSignal(bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.clip_history: list[str] = []
        self._ignore_next_clip = False

        self._setup_ui()
        self._setup_clipboard_monitor()

    def _setup_ui(self):
        s_layout = QVBoxLayout(self)
        s_layout.setContentsMargins(0, 0, 0, 0)
        s_layout.setSpacing(5)

        sub_bar = QHBoxLayout()
        sub_bar.setSpacing(5)
        self.btn_sub_files = QPushButton("Files Grid")
        self.btn_sub_clip = QPushButton("Clipboard (0)")
        for b_idx, b in enumerate([self.btn_sub_files, self.btn_sub_clip]):
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setFixedHeight(21)
            b.clicked.connect(lambda checked, i=b_idx: self.switch_sub_tab(i))
            sub_bar.addWidget(b)

        self.shelf_stack = QStackedWidget()

        # Sub-tab 0: Files Grid
        files_box = QWidget()
        fb_l = QVBoxLayout(files_box)
        fb_l.setContentsMargins(0, 0, 0, 0)
        fb_l.setSpacing(4)

        self.file_list = FileShelfList()
        self.file_list.drag_state_changed.connect(self.drag_state_changed.emit)

        btn_clear = QPushButton("Clear Files")
        btn_clear.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_clear.setStyleSheet("""
            QPushButton {
                background-color: rgba(255, 255, 255, 22);
                color: rgba(255, 255, 255, 230);
                border-radius: 8px;
                padding: 3px;
                font-size: 9.5px;
                font-weight: 600;
            }
            QPushButton:hover {
                background-color: rgba(255, 80, 80, 115);
                color: #ffffff;
            }
        """)
        btn_clear.clicked.connect(self.file_list.clear)
        fb_l.addWidget(self.file_list)
        fb_l.addWidget(btn_clear)

        # Sub-tab 1: Clipboard History
        clip_box = QWidget()
        cb_l = QVBoxLayout(clip_box)
        cb_l.setContentsMargins(0, 0, 0, 0)
        cb_l.setSpacing(4)

        self.clip_list = QListWidget()
        self.clip_list.setStyleSheet("""
            QListWidget {
                background-color: rgba(255, 255, 255, 14);
                border: 1px solid rgba(255, 255, 255, 30);
                border-radius: 10px;
                color: rgba(255, 255, 255, 240);
                padding: 3px;
                font-size: 9.5px;
            }
            QListWidget::item {
                padding: 4px 7px;
                border-radius: 6px;
                border-bottom: 1px solid rgba(255, 255, 255, 14);
            }
            QListWidget::item:hover {
                background-color: rgba(56, 189, 248, 65);
                color: #ffffff;
            }
        """)
        self.clip_list.itemClicked.connect(self._on_clip_item_clicked)

        btn_clear_clip = QPushButton("Clear Clipboard History")
        btn_clear_clip.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_clear_clip.setStyleSheet("""
            QPushButton {
                background-color: rgba(255, 255, 255, 22);
                color: rgba(255, 255, 255, 230);
                border-radius: 8px;
                padding: 3px;
                font-size: 9.5px;
                font-weight: 600;
            }
            QPushButton:hover {
                background-color: rgba(255, 80, 80, 115);
                color: #ffffff;
            }
        """)
        btn_clear_clip.clicked.connect(self._clear_clip_history)
        cb_l.addWidget(self.clip_list)
        cb_l.addWidget(btn_clear_clip)

        self.shelf_stack.addWidget(files_box)
        self.shelf_stack.addWidget(clip_box)
        self.switch_sub_tab(0)

        s_layout.addLayout(sub_bar)
        s_layout.addWidget(self.shelf_stack)

    def switch_sub_tab(self, idx: int):
        self.shelf_stack.setCurrentIndex(idx)
        on_css = """
            QPushButton {
                background-color: rgba(56, 189, 248, 65);
                color: #ffffff;
                border: 1px solid rgba(56, 189, 248, 110);
                border-radius: 6px;
                font-size: 9.5px;
                font-weight: 600;
            }
        """
        off_css = """
            QPushButton {
                background-color: rgba(255, 255, 255, 14);
                color: rgba(255, 255, 255, 170);
                border: 1px solid rgba(255, 255, 255, 24);
                border-radius: 6px;
                font-size: 9.5px;
            }
            QPushButton:hover { color: #ffffff; }
        """
        self.btn_sub_files.setStyleSheet(on_css if idx == 0 else off_css)
        self.btn_sub_clip.setStyleSheet(on_css if idx == 1 else off_css)

    def _setup_clipboard_monitor(self):
        self.clipboard = QApplication.clipboard()
        self.clipboard.dataChanged.connect(self._on_clipboard_changed)

    def _on_clipboard_changed(self):
        if self._ignore_next_clip:
            self._ignore_next_clip = False
            return
        text = (self.clipboard.text() or "").strip()
        if not text:
            return
        if text in self.clip_history:
            self.clip_history.remove(text)
        self.clip_history.insert(0, text)
        self.clip_history = self.clip_history[:12]
        self._refresh_clip_list()

    def _refresh_clip_list(self):
        self.clip_list.clear()
        for entry in self.clip_history:
            one_line = " ".join(entry.split())
            disp = one_line if len(one_line) <= 50 else one_line[:48] + "…"
            item = QListWidgetItem(disp)
            item.setData(Qt.ItemDataRole.UserRole, entry)
            item.setToolTip(entry[:300])
            self.clip_list.addItem(item)
        self.btn_sub_clip.setText(f"Clipboard ({len(self.clip_history)})")

    def _on_clip_item_clicked(self, item: QListWidgetItem):
        full_text = item.data(Qt.ItemDataRole.UserRole)
        if full_text:
            self._ignore_next_clip = True
            self.clipboard.setText(full_text)
            item.setText("✓ Tersalin ulang ke Clipboard!")
            QTimer.singleShot(900, self._refresh_clip_list)

    def _clear_clip_history(self):
        self.clip_history.clear()
        self._refresh_clip_list()
