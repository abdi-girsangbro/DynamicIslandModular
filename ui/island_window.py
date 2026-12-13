import ctypes
import datetime
import os
import sys
from PyQt6.QtCore import QEasingCurve, QPropertyAnimation, QRect, QRectF, QSize, Qt, QTimer, QVariantAnimation
from PyQt6.QtGui import QBrush, QColor, QFont, QFontMetrics, QLinearGradient, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import (
    QApplication,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from core.settings import load_settings, save_settings
from core.ui_helpers import AnimatedTabBar, MiniEqualizerWidget, create_vector_icon
from ui.tabs.media_tab import MediaTab
from ui.tabs.settings_tab import SettingsTab
from ui.tabs.shelf_tab import ShelfTab
from ui.tabs.system_tab import SystemTab
from ui.tabs.timer_tab import TimerTab
from workers.device_watcher import DeviceAndNotifWatcher
from workers.media_worker import MediaWorker
from workers.system_worker import SystemWorker


class DynamicIsland(QWidget):
    """Jendela Utama Dynamic Island (Orchestrator & Animasi Kapsul)."""

    def __init__(self):
        super().__init__()
        self.settings = load_settings()

        # Dimensi Kapsul & Edge-Hide Notch
        self.idle_empty_w = 122
        self.min_active_w = 148
        self.max_pill_w = 540
        self.collapsed_h = 32
        self.alert_pill_h = 36
        self.edge_notch_w = 84
        self.edge_notch_h = 6
        self.current_pill_w = self.idle_empty_w

        # Dimensi Expanded Ramping & Padat (5 Tab)
        self.expanded_w, self.expanded_h = 416, 224
        self.top_margin = 12

        self.is_expanded = False
        self.is_peeking = False
        self.is_clock_peeking = False
        self.is_edge_hidden = False
        self.is_hovered = False
        self.is_dragging_out = False
        self.peek_accent = QColor(56, 189, 248)

        # Media & Timer State
        self.lyrics_data = []
        self.base_pos = 0.0
        self.media_duration = 0.0
        self.sync_ts = 0.0
        self.is_playing = False
        self.has_media = False
        self.show_pill_lyrics = self.settings.get("show_lyrics", True)
        self.current_title = ""
        self.current_pill_lyric = ""
        self.media_source_app = ""

        self.timer_running = False
        self.timer_rem_sec = 25 * 60

        self.icon_clock = create_vector_icon("clock", "#e2e8f0", 14)
        self.icon_timer = create_vector_icon("timer", "#fbbf24", 14)
        self.icon_snip = create_vector_icon("snip", "#38bdf8", 13)
        self.icon_hide = create_vector_icon("hide_up", "#e2e8f0", 13)

        self._setup_window()
        self._setup_ui()
        self._setup_animations()
        self._setup_workers()

        if self.settings.get("auto_hide_edge", False):
            self.hide_to_top_edge(instant=True)

        QApplication.instance().applicationStateChanged.connect(self._on_app_state_changed)

    def _force_win32_topmost(self):
        """Mengunci jendela di lapisan HWND_TOPMOST Windows tanpa mencuri fokus aplikasi lain."""
        if sys.platform != "win32":
            return
        try:
            hwnd = int(self.winId())
            if not hwnd:
                return
            HWND_TOPMOST = -1
            SWP_NOMOVE = 0x0002
            SWP_NOSIZE = 0x0001
            SWP_NOACTIVATE = 0x0010
            SWP_NOOWNERZORDER = 0x0200
            flags = SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_NOOWNERZORDER
            ctypes.windll.user32.SetWindowPos(hwnd, HWND_TOPMOST, 0, 0, 0, 0, flags)
        except Exception:
            pass

    def showEvent(self, event):
        super().showEvent(event)
        self._force_win32_topmost()

    def _compute_target_x(self, width: int) -> int:
        screen = QApplication.primaryScreen().geometry()
        pos = self.settings.get("position", "center")
        if pos == "left":
            return screen.x() + 24
        elif pos == "right":
            return screen.x() + screen.width() - width - 24
        return screen.x() + (screen.width() - width) // 2

    def _on_app_state_changed(self, state):
        if state != Qt.ApplicationState.ApplicationActive:
            if not self.is_dragging_out and self.settings.get("auto_collapse", True):
                self.collapse_island()
            QTimer.singleShot(40, self._force_win32_topmost)
            QTimer.singleShot(250, self._force_win32_topmost)

    def _setup_window(self):
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setMouseTracking(True)
        self.setAcceptDrops(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        x = self._compute_target_x(self.current_pill_w)
        self.setGeometry(x, self.top_margin, self.current_pill_w, self.collapsed_h)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
        painter.fillRect(self.rect(), Qt.GlobalColor.transparent)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)

        op_scale = max(0.70, min(1.0, self.settings.get("opacity", 95) / 100.0))

        if self.is_edge_hidden and not self.is_expanded and not self.is_peeking:
            rect = QRectF(0.5, -3.0, self.width() - 1.0, self.height() + 2.5)
            path = QPainterPath()
            path.addRoundedRect(rect, 4.0, 4.0)

            painter.fillPath(path, QBrush(QColor(10, 10, 13, 245)))
            painter.setPen(QPen(QColor(255, 255, 255, 26), 0.8))
            painter.drawPath(path)
            return

        rect = QRectF(0.75, 0.75, self.width() - 1.5, self.height() - 1.5)
        radius = 24.0 if self.is_expanded else (rect.height() / 2.0)

        path = QPainterPath()
        path.addRoundedRect(rect, radius, radius)

        grad = QLinearGradient(0, 0, 0, self.height())
        if self.is_expanded:
            grad.setColorAt(0.0, QColor(24, 25, 31, int(248 * op_scale)))
            grad.setColorAt(0.55, QColor(15, 16, 21, int(252 * op_scale)))
            grad.setColorAt(1.0, QColor(10, 11, 14, int(254 * op_scale)))
        elif self.is_peeking:
            grad.setColorAt(0.0, QColor(26, 30, 39, int(248 * op_scale)))
            grad.setColorAt(1.0, QColor(13, 15, 20, int(253 * op_scale)))
        else:
            grad.setColorAt(0.0, QColor(21, 21, 25, int(248 * op_scale)))
            grad.setColorAt(1.0, QColor(10, 10, 13, int(254 * op_scale)))

        painter.fillPath(path, QBrush(grad))

        gloss_grad = QLinearGradient(0, 0, 0, self.height() * 0.38)
        gloss_grad.setColorAt(0.0, QColor(255, 255, 255, 22 if self.is_expanded else 16))
        gloss_grad.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.fillPath(path, QBrush(gloss_grad))

        border_grad = QLinearGradient(0, 0, 0, self.height())
        if self.is_peeking:
            c1 = QColor(self.peek_accent)
            c1.setAlpha(230)
            c2 = QColor(self.peek_accent)
            c2.setAlpha(100)
            border_grad.setColorAt(0.0, c1)
            border_grad.setColorAt(1.0, c2)
        else:
            border_grad.setColorAt(0.0, QColor(255, 255, 255, 80 if self.is_expanded else 50))
            border_grad.setColorAt(0.5, QColor(255, 255, 255, 30))
            border_grad.setColorAt(1.0, QColor(255, 255, 255, 50))

        pen = QPen(QBrush(border_grad), 1.3 if self.is_peeking else 1.05)
        painter.setPen(pen)
        painter.drawPath(path)

    def _setup_ui(self):
        self.container = QWidget(self)
        self.container.setStyleSheet("""
            QLabel {
                font-family: 'Segoe UI Variable', 'Segoe UI', sans-serif;
                background: transparent;
            }
        """)

        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.addWidget(self.container)

        self.inner_layout = QVBoxLayout(self.container)
        self.inner_layout.setContentsMargins(13, 4, 13, 4)
        self.inner_layout.setSpacing(6)

        # --- BARIS ATAS ---
        top_bar = QHBoxLayout()
        top_bar.setContentsMargins(0, 0, 0, 0)
        top_bar.setSpacing(6)

        header_btn_css = """
            QPushButton {
                background-color: rgba(255, 255, 255, 22);
                border: none;
                border-radius: 10px;
            }
            QPushButton:hover {
                background-color: rgba(255, 255, 255, 48);
            }
        """

        self.btn_hide_top = QPushButton()
        self.btn_hide_top.setIcon(self.icon_hide)
        self.btn_hide_top.setIconSize(QSize(12, 12))
        self.btn_hide_top.setFixedSize(20, 20)
        self.btn_hide_top.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_hide_top.setToolTip("Sembunyikan ke atas layar")
        self.btn_hide_top.setStyleSheet(header_btn_css)
        self.btn_hide_top.clicked.connect(lambda: self.hide_to_top_edge(instant=False))
        self.btn_hide_top.setVisible(False)

        self.pill_eq = MiniEqualizerWidget()
        self.pill_eq.setVisible(False)

        self.pill_icon = QLabel()
        self.pill_icon.setFixedSize(16, 16)
        self.pill_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.pill_icon.setVisible(False)

        self.pill_font = QFont("Segoe UI Variable", 9, QFont.Weight.DemiBold)
        self.pill_clock_font = QFont("Segoe UI Variable", 10, QFont.Weight.Bold)
        self.pill_label = QLabel("")
        self.pill_label.setFont(self.pill_font)
        self.pill_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.pill_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.pill_label.setStyleSheet("color: rgba(255, 255, 255, 240);")
        self.pill_label.setVisible(False)

        self.pill_timer_badge = QLabel("")
        self.pill_timer_badge.setStyleSheet("""
            QLabel {
                background-color: rgba(251, 191, 36, 45);
                color: #fbbf24;
                border: 1px solid rgba(251, 191, 36, 95);
                border-radius: 8px;
                padding: 1px 5px;
                font-size: 8.5px;
                font-weight: 700;
            }
        """)
        self.pill_timer_badge.setVisible(False)

        self.btn_snip = QPushButton()
        self.btn_snip.setIcon(self.icon_snip)
        self.btn_snip.setIconSize(QSize(12, 12))
        self.btn_snip.setFixedSize(20, 20)
        self.btn_snip.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_snip.setToolTip("Ambil Screenshot (otomatis masuk Drop Shelf)")
        self.btn_snip.setStyleSheet(header_btn_css)
        self.btn_snip.clicked.connect(self._trigger_screenshot)
        self.btn_snip.setVisible(False)

        self.btn_close_exp = QPushButton("✕")
        self.btn_close_exp.setFixedSize(20, 20)
        self.btn_close_exp.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_close_exp.setToolTip("Kecilkan")
        self.btn_close_exp.setStyleSheet("""
            QPushButton {
                background-color: rgba(255, 255, 255, 22);
                color: rgba(255, 255, 255, 200);
                border: none;
                border-radius: 10px;
                font-size: 9.5px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: rgba(255, 255, 255, 48);
                color: #ffffff;
            }
        """)
        self.btn_close_exp.clicked.connect(self.collapse_island)
        self.btn_close_exp.setVisible(False)

        top_bar.addWidget(self.btn_hide_top, 0, Qt.AlignmentFlag.AlignLeft)
        top_bar.addWidget(self.pill_eq, 0, Qt.AlignmentFlag.AlignVCenter)
        top_bar.addWidget(self.pill_icon, 0, Qt.AlignmentFlag.AlignVCenter)
        top_bar.addWidget(self.pill_label, 1)
        top_bar.addWidget(self.pill_timer_badge, 0, Qt.AlignmentFlag.AlignVCenter)
        top_bar.addWidget(self.btn_snip, 0, Qt.AlignmentFlag.AlignRight)
        top_bar.addWidget(self.btn_close_exp, 0, Qt.AlignmentFlag.AlignRight)
        self.inner_layout.addLayout(top_bar)

        # --- AREA KONTEN EXPANDED (5 TAB MODULAR) ---
        self.expanded_area = QWidget()
        self.expanded_area.setVisible(False)
        exp_layout = QVBoxLayout(self.expanded_area)
        exp_layout.setContentsMargins(0, 0, 0, 0)
        exp_layout.setSpacing(6)

        self.tab_bar = AnimatedTabBar(["Media", "Shelf & Clip", "Timer", "System", "Settings"])
        self.tab_bar.tab_changed.connect(self._switch_tab)
        exp_layout.addWidget(self.tab_bar)

        self.stack = QStackedWidget()
        self.stack_opacity = QGraphicsOpacityEffect(self.stack)
        self.stack.setGraphicsEffect(self.stack_opacity)
        self.tab_fade_anim = QPropertyAnimation(self.stack_opacity, b"opacity", self)
        self.tab_fade_anim.setDuration(140)
        self.tab_fade_anim.setEasingCurve(QEasingCurve.Type.OutCubic)

        # Inisialisasi setiap tab dari modulnya masing-masing
        self.media_tab = MediaTab(show_expanded_lyrics=self.settings.get("show_expanded_lyrics", True))
        self.media_tab.seek_requested.connect(self._on_media_seek_requested)
        self.media_tab.expanded_lyrics_toggled.connect(self._on_expanded_lyrics_toggled)

        self.shelf_tab = ShelfTab()
        self.shelf_tab.drag_state_changed.connect(self._on_shelf_drag_state)

        self.timer_tab = TimerTab()
        self.timer_tab.timer_state_changed.connect(self._on_timer_state_changed)
        self.timer_tab.timer_finished.connect(
            lambda: self._show_pill_alert("toast", "timer", "Timer Selesai!", "#fbbf24")
        )

        self.system_tab = SystemTab()

        self.settings_tab = SettingsTab(self.settings)
        self.settings_tab.setting_changed.connect(self._on_setting_changed)
        self.settings_tab.hide_requested.connect(lambda: self.hide_to_top_edge(instant=False))

        self.stack.addWidget(self.media_tab)
        self.stack.addWidget(self.shelf_tab)
        self.stack.addWidget(self.timer_tab)
        self.stack.addWidget(self.system_tab)
        self.stack.addWidget(self.settings_tab)
        exp_layout.addWidget(self.stack)

        self.inner_layout.addWidget(self.expanded_area)
        self._switch_tab(0)

    def _setup_animations(self):
        self.anim = QVariantAnimation(self)

        self.peek_timer = QTimer(self)
        self.peek_timer.setSingleShot(True)
        self.peek_timer.timeout.connect(self._end_peek)

        self.clock_hide_timer = QTimer(self)
        self.clock_hide_timer.setSingleShot(True)
        self.clock_hide_timer.timeout.connect(self._hide_idle_clock)

        self.edge_hide_timer = QTimer(self)
        self.edge_hide_timer.setSingleShot(True)
        self.edge_hide_timer.timeout.connect(self._auto_return_to_edge)

        self.clock_tick_timer = QTimer(self)
        self.clock_tick_timer.timeout.connect(self._refresh_clock_text)
        self.clock_tick_timer.start(1000)

    def _setup_workers(self):
        self.media_worker = MediaWorker()
        self.media_worker.media_updated.connect(self._on_media_updated)
        self.media_worker.thumbnail_updated.connect(self.media_tab.update_thumbnail)
        self.media_worker.lyrics_updated.connect(self._on_lyrics_updated)
        self.media_worker.timeline_synced.connect(self._on_timeline_synced)
        self.media_worker.source_updated.connect(self._on_media_source_updated)

        self.media_tab.command_requested.connect(self.media_worker.send_command)

        self.poll_timer = QTimer(self)
        self.poll_timer.timeout.connect(self.media_worker.poll_media)
        self.poll_timer.start(500)
        self.media_worker.poll_media()
        QTimer.singleShot(250, self.media_worker.poll_media)

        self.lyric_timer = QTimer(self)
        self.lyric_timer.timeout.connect(self._tick_lyrics_and_seek)
        self.lyric_timer.start(80)

        self.sys_worker = SystemWorker()
        self.sys_worker.stats_updated.connect(self.system_tab.update_stats)
        self.sys_timer = QTimer(self)
        self.sys_timer.timeout.connect(self.sys_worker.poll_stats)
        self.sys_timer.start(1500)
        self.sys_worker.poll_stats()

        self.watcher = DeviceAndNotifWatcher()
        self.watcher.pill_alert.connect(self._show_pill_alert)
        self.watcher.screenshot_captured.connect(self.shelf_tab.file_list.add_local_path)

    # --- EVENT HANDLERS ANTAR-MODUL ---
    def _on_media_source_updated(self, app_id: str):
        self.media_source_app = app_id

    def _on_media_seek_requested(self, ratio: float):
        if self.media_duration > 0:
            target_sec = ratio * self.media_duration
            self.base_pos = target_sec
            self.sync_ts = datetime.datetime.now(datetime.timezone.utc).timestamp()
            self.media_worker.seek_to(target_sec)

    def _on_expanded_lyrics_toggled(self, enabled: bool):
        self.settings["show_expanded_lyrics"] = enabled
        save_settings(self.settings)
        if self.has_media and self.current_title:
            self.media_tab.update_title_layout(self.current_title)

    def _on_shelf_drag_state(self, active: bool):
        self.is_dragging_out = active

    def _on_timer_state_changed(self, running: bool, rem_sec: int):
        prev_running = self.timer_running
        self.timer_running = running
        self.timer_rem_sec = rem_sec
        self.pill_timer_badge.setText(TimerTab.fmt_mmss(rem_sec))
        if not self.is_expanded and not self.is_edge_hidden and not self.is_peeking:
            self._sync_pill_content(force_resize=(prev_running != running))

    def _on_setting_changed(self, key: str, value):
        self.settings[key] = value
        save_settings(self.settings)

        if key == "auto_hide_edge":
            if not value and self.is_edge_hidden:
                self.reveal_from_top_edge()
        elif key == "position":
            target_x = self._compute_target_x(self.width())
            self.move(target_x, self.y())
        elif key == "idle_mode":
            if not self.is_expanded and not self.is_edge_hidden:
                self._sync_pill_content(force_resize=True)
        elif key == "opacity":
            self.update()
        elif key == "show_lyrics":
            self.show_pill_lyrics = bool(value)
            if not self.is_edge_hidden:
                self._sync_pill_content()
        elif key == "lyric_offset_sec":
            self._tick_lyrics_and_seek()

    def _trigger_screenshot(self):
        self.collapse_island()
        QTimer.singleShot(250, lambda: os.startfile("ms-screenclip:"))

    def _sync_media_tab_immediately(self):
        """Paksa layout, garis pemisah, dan lirik tab Media sinkron instan tanpa delay."""
        if hasattr(self.media_tab, "_sync_split_width"):
            self.media_tab._sync_split_width()
        self._tick_lyrics_and_seek()
        self.media_tab.updateGeometry()
        self.media_tab.update()

    def _switch_tab(self, index: int):
        if self.stack.currentIndex() != index:
            self.stack.setCurrentIndex(index)
            self.tab_fade_anim.stop()
            self.tab_fade_anim.setStartValue(0.65)
            self.tab_fade_anim.setEndValue(1.0)
            self.tab_fade_anim.start()
        self.tab_bar.set_current_index(index, emit=False)
        if index == 0:
            self._sync_media_tab_immediately()
            QTimer.singleShot(0, self._sync_media_tab_immediately)
        elif index == 4:
            self.settings_tab.sync_offset_indicator()

    # --- ANIMASI & EDGE-HIDE ---
    def _animate_to_rect(self, target_rect: QRect, duration: int = 250, vertical_first: bool = False):
        self.anim.stop()
        start_rect = self.geometry()
        start_cx = start_rect.x() + start_rect.width() / 2.0
        end_cx = target_rect.x() + target_rect.width() / 2.0

        self.anim.setDuration(duration)
        self.anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.anim.setStartValue(0.0)
        self.anim.setEndValue(1.0)

        try:
            self.anim.valueChanged.disconnect()
        except Exception:
            pass
        try:
            self.anim.finished.disconnect()
        except Exception:
            pass

        def _on_step(progress: float):
            if vertical_first:
                w_prog = min(1.0, progress * 1.65)
                w_eased = 1.0 - (1.0 - w_prog) ** 3
                h_eased = progress
            else:
                w_eased = progress
                h_eased = progress

            cx = start_cx + (end_cx - start_cx) * w_eased
            y = int(round(start_rect.y() + (target_rect.y() - start_rect.y()) * h_eased))
            w = int(round(start_rect.width() + (target_rect.width() - start_rect.width()) * w_eased))
            h = int(round(start_rect.height() + (target_rect.height() - start_rect.height()) * h_eased))
            x = int(round(cx - w / 2.0))
            self.setGeometry(x, y, w, h)
            self.update()

        self.anim.valueChanged.connect(_on_step)
        self.anim.start()

    def hide_to_top_edge(self, instant: bool = False):
        if self.is_dragging_out:
            return
        self.peek_timer.stop()
        self.clock_hide_timer.stop()
        self.edge_hide_timer.stop()

        self.is_expanded = False
        self.is_peeking = False
        self.is_clock_peeking = False
        self.is_edge_hidden = True

        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_close_exp.setVisible(False)
        self.btn_hide_top.setVisible(False)
        self.btn_snip.setVisible(False)
        self.expanded_area.setVisible(False)
        self.pill_eq.setVisible(False)
        self.pill_icon.setVisible(False)
        self.pill_label.setVisible(False)
        self.pill_timer_badge.setVisible(False)
        self.inner_layout.setContentsMargins(0, 0, 0, 0)
        self.update()

        target_x = self._compute_target_x(self.edge_notch_w)
        target_rect = QRect(target_x, 0, self.edge_notch_w, self.edge_notch_h)

        self.anim.stop()
        if instant:
            self.setGeometry(target_rect)
        else:
            self._animate_to_rect(target_rect, duration=220, vertical_first=True)

    def reveal_from_top_edge(self):
        if not self.is_edge_hidden:
            return
        self.is_edge_hidden = False
        self.inner_layout.setContentsMargins(13, 4, 13, 4)
        self.update()
        self._sync_pill_content(force_resize=True)

    # --- HOVER & INTERACTION ---
    def enterEvent(self, event):
        self.is_hovered = True
        self.edge_hide_timer.stop()

        if self.is_edge_hidden:
            self.reveal_from_top_edge()
            if not self.has_media and not self.timer_running and self.settings.get("idle_mode", "empty") == "empty":
                self._trigger_idle_clock()
            super().enterEvent(event)
            return

        if (
            not self.is_expanded
            and not self.has_media
            and not self.timer_running
            and not self.is_peeking
            and self.settings.get("idle_mode", "empty") == "empty"
        ):
            self._trigger_idle_clock()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.is_hovered = False
        if self.is_clock_peeking and not self.is_expanded:
            self.clock_hide_timer.start(3000)
        if (
            self.settings.get("auto_hide_edge", False)
            and not self.is_expanded
            and not self.is_peeking
            and not self.is_edge_hidden
        ):
            self.edge_hide_timer.start(2200)
        super().leaveEvent(event)

    def _auto_return_to_edge(self):
        if (
            not self.is_hovered
            and not self.is_expanded
            and not self.is_peeking
            and self.settings.get("auto_hide_edge", False)
        ):
            self.hide_to_top_edge(instant=False)

    @staticmethod
    def _format_clock_label() -> str:
        now = datetime.datetime.now()
        hari_id = ["Sen", "Sel", "Rab", "Kam", "Jum", "Sab", "Min"][now.weekday()]
        bulan_id = [
            "Jan", "Feb", "Mar", "Apr", "Mei", "Jun",
            "Jul", "Agu", "Sep", "Okt", "Nov", "Des",
        ][now.month - 1]
        return f"{now.strftime('%H:%M:%S')}  •  {hari_id}, {now.day} {bulan_id} {now.year}"

    @staticmethod
    def _format_pill_clock_only() -> str:
        return datetime.datetime.now().strftime("%H:%M")

    def _trigger_idle_clock(self):
        self.clock_hide_timer.stop()
        self.is_clock_peeking = True
        self._sync_pill_content(force_resize=False)
        if not self.is_hovered:
            self.clock_hide_timer.start(3000)

    def _hide_idle_clock(self):
        if self.is_hovered:
            self.clock_hide_timer.start(2200)
            return
        self.is_clock_peeking = False
        if not self.is_expanded and not self.has_media and not self.is_peeking and not self.is_edge_hidden:
            self._sync_pill_content(force_resize=False)

    def _refresh_clock_text(self):
        self._force_win32_topmost()
        if self.is_peeking or self.is_edge_hidden:
            return
        if self.is_expanded:
            self.pill_label.setText(self._format_clock_label())
            return
        is_perm_clock = (
            not self.has_media
            and not self.timer_running
            and self.settings.get("idle_mode", "empty") == "clock"
        )
        if is_perm_clock or (self.is_clock_peeking and not self.has_media and not self.timer_running):
            self.pill_label.setText(self._format_pill_clock_only())

    # --- NOTIFIKASI POP-UP ---
    def _show_pill_alert(self, category: str, icon_kind: str, text: str, accent_hex: str):
        if self.is_expanded:
            return

        cat_map = {
            "toast": "alert_toast",
            "charger": "alert_charger",
            "network": "alert_network",
            "devices": "alert_devices",
        }
        setting_key = cat_map.get(category)
        if setting_key and not self.settings.get(setting_key, True):
            return

        if self.is_edge_hidden:
            self.is_edge_hidden = False
            self.inner_layout.setContentsMargins(13, 4, 13, 4)

        self.is_peeking = True
        self.is_clock_peeking = False
        self.clock_hide_timer.stop()
        self.edge_hide_timer.stop()
        self.peek_accent = QColor(accent_hex)

        self.pill_eq.setVisible(False)
        self.pill_timer_badge.setVisible(False)

        short_msg = text if len(text) <= 46 else text[:44] + "…"
        icon = create_vector_icon(icon_kind, accent_hex, 16)
        self.pill_icon.setPixmap(icon.pixmap(16, 16))
        self.pill_icon.setVisible(True)

        alert_font = QFont("Segoe UI Variable", 10, QFont.Weight.DemiBold)
        self.pill_label.setFont(alert_font)
        self.pill_label.setText(short_msg)
        self.pill_label.setStyleSheet("color: #ffffff; font-weight: 600;")
        self.pill_label.setVisible(True)
        self._force_win32_topmost()
        self.update()

        fm = QFontMetrics(alert_font)
        target_w = max(290, min(450, fm.horizontalAdvance(short_msg) + 66))
        target_x = self._compute_target_x(target_w)

        self._animate_to_rect(
            QRect(target_x, self.top_margin, target_w, self.alert_pill_h),
            duration=230,
            vertical_first=False,
        )

        dur_ms = int(self.settings.get("peek_duration", 4)) * 1000
        self.peek_timer.start(dur_ms)

    def _end_peek(self):
        if not self.is_peeking or self.is_expanded:
            return
        self.is_peeking = False
        self.pill_icon.setVisible(False)
        self.pill_label.setFont(self.pill_font)
        self.update()

        if self.settings.get("auto_hide_edge", False) and not self.is_hovered:
            self.hide_to_top_edge(instant=False)
        else:
            self._sync_pill_content(force_resize=True)

    # --- SINKRONISASI KAPSUL ---
    def _sync_pill_content(self, force_resize: bool = False):
        if self.is_peeking or self.is_edge_hidden:
            return

        self.pill_label.setFont(self.pill_font)

        if self.is_expanded:
            self.pill_eq.setVisible(False)
            self.pill_icon.setVisible(False)
            self.pill_timer_badge.setVisible(False)
            self.pill_label.setText(self._format_clock_label())
            self.pill_label.setStyleSheet("color: rgba(255, 255, 255, 240);")
            self.pill_label.setVisible(True)
            return

        fm = QFontMetrics(self.pill_font)

        if not self.has_media and self.timer_running:
            self.pill_eq.setVisible(False)
            self.pill_timer_badge.setVisible(False)
            self.pill_icon.setPixmap(self.icon_timer.pixmap(14, 14))
            self.pill_icon.setVisible(True)
            t_str = f"Focus  •  {TimerTab.fmt_mmss(self.timer_rem_sec)}"
            self.pill_label.setText(t_str)
            self.pill_label.setStyleSheet("color: #fbbf24; font-weight: 700;")
            self.pill_label.setVisible(True)
            target_w = max(165, fm.horizontalAdvance(t_str) + 48)

        elif not self.has_media:
            self.pill_eq.setVisible(False)
            self.pill_timer_badge.setVisible(False)
            show_clock = (
                self.is_clock_peeking
                or self.settings.get("idle_mode", "empty") == "clock"
            )
            if show_clock:
                clock_str = self._format_pill_clock_only()
                self.pill_icon.setPixmap(self.icon_clock.pixmap(14, 14))
                self.pill_icon.setVisible(True)
                self.pill_label.setFont(self.pill_clock_font)
                self.pill_label.setText(clock_str)
                self.pill_label.setStyleSheet(
                    "color: #f8fafc; font-weight: 700; letter-spacing: 0.4px;"
                )
                self.pill_label.setVisible(True)
            else:
                self.pill_icon.setVisible(False)
                self.pill_label.setVisible(False)
                self.pill_label.setText("")
            # Tetap mempertahankan lebar asli kapsul tanpa melebar saat diarahkan kursor
            target_w = self.idle_empty_w

        else:
            self.pill_icon.setVisible(False)
            self.pill_eq.setVisible(True)
            self.pill_eq.set_playing(self.is_playing)

            extra_timer_w = 0
            if self.timer_running:
                self.pill_timer_badge.setText(TimerTab.fmt_mmss(self.timer_rem_sec))
                self.pill_timer_badge.setVisible(True)
                extra_timer_w = 44
            else:
                self.pill_timer_badge.setVisible(False)

            if self.is_playing and self.show_pill_lyrics and self.current_pill_lyric:
                self.pill_label.setText(self.current_pill_lyric)
                self.pill_label.setStyleSheet("color: rgba(255, 255, 255, 245);")
                self.pill_label.setVisible(True)
                text_w = fm.horizontalAdvance(self.current_pill_lyric) + 50 + extra_timer_w
                target_w = max(self.min_active_w, min(self.max_pill_w, text_w))
            else:
                short_title = (
                    self.current_title
                    if len(self.current_title) <= 20
                    else self.current_title[:18] + "…"
                )
                self.pill_label.setText(short_title)
                self.pill_label.setStyleSheet("color: rgba(255, 255, 255, 240);")
                self.pill_label.setVisible(True)
                text_w = fm.horizontalAdvance(short_title) + 50 + extra_timer_w
                target_w = max(self.min_active_w, min(255, text_w))

        self.current_pill_w = target_w
        if force_resize or abs(self.width() - target_w) > 2 or self.height() != self.collapsed_h:
            target_x = self._compute_target_x(target_w)
            self._animate_to_rect(
                QRect(target_x, self.top_margin, target_w, self.collapsed_h),
                duration=230,
                vertical_first=(self.height() > self.collapsed_h + 10),
            )

    def _on_media_updated(self, title: str, artist: str, is_playing: bool, has_session: bool):
        self.has_media = has_session
        self.current_title = title
        self.is_playing = is_playing

        if has_session:
            self.is_clock_peeking = False
            self.clock_hide_timer.stop()
        else:
            self.current_pill_lyric = ""

        self.media_tab.update_media_info(title, artist, is_playing, has_session)

        if self.is_edge_hidden:
            self.update()
        else:
            self._sync_pill_content()

    def _on_lyrics_updated(self, lyrics: list):
        self.lyrics_data = lyrics
        if not lyrics:
            self.current_pill_lyric = ""
            curr_msg = "Lirik sinkron tidak tersedia" if self.has_media else "—"
            self.media_tab.set_lyrics_lines("", curr_msg, "")
            if not self.is_edge_hidden:
                self._sync_pill_content()
        else:
            self._tick_lyrics_and_seek()

    def _on_timeline_synced(self, base_pos: float, duration_sec: float, sync_ts: float, is_playing: bool):
        self.base_pos = base_pos
        self.media_duration = duration_sec
        self.sync_ts = sync_ts
        self.is_playing = is_playing

    @staticmethod
    def _fmt_sec_pad(sec: float) -> str:
        s = max(0, int(sec))
        return f"{s // 60:02d}:{s % 60:02d}"

    def _tick_lyrics_and_seek(self):
        if not self.has_media:
            return
        now_ts = datetime.datetime.now(datetime.timezone.utc).timestamp()
        elapsed = max(0.0, now_ts - self.sync_ts) if self.is_playing else 0.0
        current_sec = self.base_pos + elapsed
        if self.media_duration > 0:
            current_sec = min(current_sec, self.media_duration)

        if self.media_duration > 0:
            rem_sec = max(0.0, self.media_duration - current_sec)
            val = max(0, min(1000, int((current_sec / self.media_duration) * 1000)))
            self.media_tab.update_seekbar(
                self._fmt_sec_pad(current_sec),
                f"-{self._fmt_sec_pad(rem_sec)}",
                val,
            )

        if not self.lyrics_data:
            return

        user_offset = float(self.settings.get("lyric_offset_sec", 0.0))
        platform_offset = (
            0.65
            if ("applemusic" in self.media_source_app or "apple.music" in self.media_source_app)
            else 0.15
        )
        lyric_lookup_sec = current_sec + user_offset + platform_offset

        curr_idx = 0
        for i, (t, _) in enumerate(self.lyrics_data):
            if lyric_lookup_sec >= t:
                curr_idx = i
            else:
                break

        prev_text = self.lyrics_data[curr_idx - 1][1] if curr_idx > 0 else ""
        curr_text = self.lyrics_data[curr_idx][1]
        next_text = (
            self.lyrics_data[curr_idx + 1][1]
            if curr_idx + 1 < len(self.lyrics_data)
            else ""
        )

        self.media_tab.set_lyrics_lines(prev_text, curr_text, next_text)

        if curr_text != self.current_pill_lyric:
            self.current_pill_lyric = curr_text
            if not self.is_edge_hidden:
                self._sync_pill_content()

    # --- EXPAND / COLLAPSE / MOUSE / DRAG-DROP ---
    def expand_island(self, target_tab: int | None = None):
        if target_tab is not None:
            self._switch_tab(target_tab)
        if self.is_peeking:
            self.peek_timer.stop()
            self.is_peeking = False
            self.pill_icon.setVisible(False)
        if self.is_clock_peeking:
            self.clock_hide_timer.stop()
            self.is_clock_peeking = False
            self.pill_icon.setVisible(False)
        if self.is_edge_hidden:
            self.is_edge_hidden = False
        self.edge_hide_timer.stop()

        if self.is_expanded:
            return
        self.is_expanded = True
        self.setCursor(Qt.CursorShape.ArrowCursor)
        self.btn_hide_top.setVisible(True)
        self.btn_snip.setVisible(True)
        self.btn_close_exp.setVisible(True)
        self.inner_layout.setContentsMargins(14, 6, 14, 10)
        self.expanded_area.setVisible(True)
        self._sync_pill_content()
        if self.stack.currentIndex() == 0:
            self._sync_media_tab_immediately()
        self._force_win32_topmost()
        self.activateWindow()
        self.update()

        target_x = self._compute_target_x(self.expanded_w)
        self._animate_to_rect(
            QRect(target_x, self.top_margin, self.expanded_w, self.expanded_h),
            duration=260,
            vertical_first=True,
        )
        QTimer.singleShot(
            20,
            lambda: self.tab_bar.set_current_index(self.stack.currentIndex(), instant=True),
        )

    def collapse_island(self):
        if not self.is_expanded or self.is_dragging_out:
            return
        self.is_expanded = False
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_hide_top.setVisible(False)
        self.btn_snip.setVisible(False)
        self.btn_close_exp.setVisible(False)
        self.expanded_area.setVisible(False)
        self.inner_layout.setContentsMargins(13, 4, 13, 4)
        self.update()

        if self.settings.get("auto_hide_edge", False) and not self.is_hovered:
            self.hide_to_top_edge(instant=False)
        else:
            self._sync_pill_content(force_resize=True)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            if self.is_edge_hidden:
                self.reveal_from_top_edge()
            elif not self.is_expanded:
                self.expand_island()
            elif event.position().y() <= 30:
                self.collapse_island()
        super().mousePressEvent(event)

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            self.expand_island(target_tab=1)
            self.shelf_tab.switch_sub_tab(0)
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()

    def dragMoveEvent(self, event):
        if event.mimeData().hasUrls():
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()

    def dropEvent(self, event):
        if event.mimeData().hasUrls():
            self._switch_tab(1)
            self.shelf_tab.switch_sub_tab(0)
            self.shelf_tab.file_list.add_urls(event.mimeData().urls())
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()