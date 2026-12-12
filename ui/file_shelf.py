import os
from PyQt6.QtCore import QEvent, QMimeData, QSize, Qt, QUrl, pyqtSignal
from PyQt6.QtGui import QDrag
from PyQt6.QtWidgets import QAbstractItemView, QListView, QListWidget, QListWidgetItem
from core.ui_helpers import create_file_format_icon, format_short_filename


class FileShelfList(QListWidget):
    """Icon Grid Shelf yang mendukung drag file masuk & seret keluar ke aplikasi lain."""
    drag_state_changed = pyqtSignal(bool)

    def __init__(self):
        super().__init__()
        self.setAcceptDrops(True)
        self.setDragEnabled(True)
        self.setDropIndicatorShown(False)
        self.setDragDropMode(QAbstractItemView.DragDropMode.DragDrop)
        self.setDefaultDropAction(Qt.DropAction.CopyAction)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)

        self.setViewMode(QListView.ViewMode.IconMode)
        self.setFlow(QListView.Flow.LeftToRight)
        self.setWrapping(True)
        self.setResizeMode(QListView.ResizeMode.Adjust)
        self.setMovement(QListView.Movement.Snap)
        self.setIconSize(QSize(38, 38))
        self.setGridSize(QSize(76, 62))
        self.setWordWrap(False)
        self.setTextElideMode(Qt.TextElideMode.ElideNone)

        self.viewport().setAcceptDrops(True)
        self.viewport().installEventFilter(self)

        self.setStyleSheet("""
            QListWidget {
                background-color: rgba(255, 255, 255, 14);
                border: 1px dashed rgba(255, 255, 255, 45);
                border-radius: 12px;
                color: rgba(255, 255, 255, 235);
                padding: 4px;
                font-size: 9.5px;
                font-family: 'Segoe UI Variable', 'Segoe UI', sans-serif;
            }
            QListWidget::item {
                padding: 3px 2px;
                border-radius: 8px;
                border: 1px solid transparent;
            }
            QListWidget::item:hover {
                background-color: rgba(255, 255, 255, 26);
                border: 1px solid rgba(255, 255, 255, 40);
            }
            QListWidget::item:selected {
                background-color: rgba(255, 255, 255, 42);
                border: 1px solid rgba(255, 255, 255, 70);
                color: #ffffff;
            }
        """)

    def add_local_path(self, path: str):
        if path and os.path.exists(path):
            existing = [
                self.item(i).data(Qt.ItemDataRole.UserRole)
                for i in range(self.count())
            ]
            if path not in existing:
                filename = os.path.basename(path)
                display_name = format_short_filename(filename, max_chars=11)
                item = QListWidgetItem(display_name)
                item.setIcon(create_file_format_icon(path, 38))
                item.setData(Qt.ItemDataRole.UserRole, path)
                item.setToolTip(f"{filename}\n{path}")
                item.setTextAlignment(
                    Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter
                )
                self.addItem(item)

    def add_urls(self, urls):
        for url in urls:
            self.add_local_path(url.toLocalFile())

    def eventFilter(self, source, event):
        if source is self.viewport():
            if event.type() in (QEvent.Type.DragEnter, QEvent.Type.DragMove):
                if event.source() is self:
                    event.ignore()
                    return True
                if event.mimeData().hasUrls():
                    event.setDropAction(Qt.DropAction.CopyAction)
                    event.accept()
                    return True
            elif event.type() == QEvent.Type.Drop:
                if event.source() is self:
                    event.ignore()
                    return True
                if event.mimeData().hasUrls():
                    self.add_urls(event.mimeData().urls())
                    event.setDropAction(Qt.DropAction.CopyAction)
                    event.accept()
                    return True
        return super().eventFilter(source, event)

    def dragEnterEvent(self, event):
        if event.source() is self:
            event.ignore()
            return
        if event.mimeData().hasUrls():
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()

    def dragMoveEvent(self, event):
        if event.source() is self:
            event.ignore()
            return
        if event.mimeData().hasUrls():
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()

    def dropEvent(self, event):
        if event.source() is self:
            event.ignore()
            return
        if event.mimeData().hasUrls():
            self.add_urls(event.mimeData().urls())
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()

    def startDrag(self, supportedActions):
        items = self.selectedItems()
        if not items:
            return
        urls = [
            QUrl.fromLocalFile(item.data(Qt.ItemDataRole.UserRole)) for item in items
        ]
        mime = QMimeData()
        mime.setUrls(urls)

        drag = QDrag(self)
        drag.setMimeData(mime)

        first_icon = items[0].icon()
        if not first_icon.isNull():
            drag.setPixmap(first_icon.pixmap(38, 38))
            drag.setHotSpot(first_icon.pixmap(38, 38).rect().center())

        self.drag_state_changed.emit(True)
        try:
            drag.exec(Qt.DropAction.CopyAction)
        finally:
            self.drag_state_changed.emit(False)
