import os
import sys

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from PyQt6.QtCore import QEasingCurve, QPropertyAnimation, QRectF, Qt, QTimer, pyqtProperty, pyqtSignal
from PyQt6.QtGui import QBrush, QColor, QPainter
from PyQt6.QtWidgets import (
    QAbstractButton,
    QApplication,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSlider,
    QVBoxLayout,
    QWidget,
)
from core.settings import set_windows_autostart
from core.ui_helpers import AnimatedTabBar


class NoWheelSlider(QSlider):
    """QSlider yang mengabaikan scroll wheel mouse agar tidak tergeser tidak sengaja."""

    def wheelEvent(self, event):
        event.ignore()


class ModernToggle(QAbstractButton):
    """Switch ON/OFF modern bergaya iOS/macOS dengan animasi knob halus."""

    def __init__(self, checked: bool = False, active_color: str = "#38bdf8", parent=None):
        super().__init__(parent)
        self._active_color = QColor(active_color)
        self._knob_pos = 1.0 if checked else 0.0
        self._hovered = False

        self._anim = QPropertyAnimation(self, b"knob_pos", self)
        self._anim.setDuration(180)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)

        self.setCheckable(True)
        self.setChecked(checked)
        self.setFixedSize(40, 22)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        self.toggled.connect(self._animate_toggle)

    def _get_knob_pos(self) -> float:
        return self._knob_pos

    def _set_knob_pos(self, val: float):
        self._knob_pos = val
        self.update()

    knob_pos = pyqtProperty(float, fget=_get_knob_pos, fset=_set_knob_pos)

    def _animate_toggle(self, checked: bool):
        self._anim.stop()
        self._anim.setStartValue(self._knob_pos)
        self._anim.setEndValue(1.0 if checked else 0.0)
        self._anim.start()

    def setChecked(self, checked: bool):
        super().setChecked(checked)
        if self._anim.state() != QPropertyAnimation.State.Running:
            self._knob_pos = 1.0 if checked else 0.0
            self.update()

    def enterEvent(self, event):
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        rect = QRectF(0.5, 0.5, self.width() - 1.0, self.height() - 1.0)
        radius = rect.height() / 2.0

        off_c = QColor(255, 255, 255, 48 if self._hovered else 34)
        on_c = QColor(self._active_color)
        if self._hovered:
            on_c = on_c.lighter(110)

        t = self._knob_pos
        track_color = QColor(
            int(off_c.red() + (on_c.red() - off_c.red()) * t),
            int(off_c.green() + (on_c.green() - off_c.green()) * t),
            int(off_c.blue() + (on_c.blue() - off_c.blue()) * t),
            int(off_c.alpha() + (on_c.alpha() - off_c.alpha()) * t),
        )

        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(track_color))
        p.drawRoundedRect(rect, radius, radius)

        pad = 3.0
        knob_d = self.height() - (pad * 2)
        travel = self.width() - knob_d - (pad * 2)
        knob_x = pad + (travel * t)
        knob_rect = QRectF(knob_x, pad, knob_d, knob_d)

        p.setBrush(QBrush(QColor(255, 255, 255, 250)))
        p.drawEllipse(knob_rect)


class SettingItemRow(QFrame):
    """Baris pengaturan interaktif dengan efek hover halus dan klik langsung."""

    def __init__(
        self,
        title: str,
        subtitle: str = "",
        control: QWidget | None = None,
        clickable_toggle: ModernToggle | None = None,
        parent=None,
    ):
        super().__init__(parent)
        self._toggle = clickable_toggle
        if self._toggle is not None:
            self.setCursor(Qt.CursorShape.PointingHandCursor)

        self.setStyleSheet("""
            SettingItemRow {
                background-color: rgba(255, 255, 255, 8);
                border: 1px solid rgba(255, 255, 255, 14);
                border-radius: 10px;
            }
            SettingItemRow:hover {
                background-color: rgba(255, 255, 255, 18);
                border: 1px solid rgba(255, 255, 255, 28);
            }
        """)

        row = QHBoxLayout(self)
        row.setContentsMargins(11, 8, 11, 8)
        row.setSpacing(10)

        text_col = QVBoxLayout()
        text_col.setSpacing(2)

        lbl_title = QLabel(title)
        lbl_title.setStyleSheet("color: #ffffff; font-size: 11.5px; font-weight: 600; border: none; background: transparent;")
        text_col.addWidget(lbl_title)

        if subtitle:
            lbl_sub = QLabel(subtitle)
            lbl_sub.setWordWrap(True)
            lbl_sub.setStyleSheet("color: rgba(255, 255, 255, 140); font-size: 9.5px; border: none; background: transparent;")
            text_col.addWidget(lbl_sub)

        row.addLayout(text_col, 1)
        if control is not None:
            row.addWidget(control, 0, Qt.AlignmentFlag.AlignVCenter)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self._toggle is not None:
            self._toggle.toggle()
        super().mousePressEvent(event)


class SettingsTab(QScrollArea):
    """Tab 4: Pengaturan Tampilan, Lirik Floating Pill, Smart Alerts, & Perilaku."""
    setting_changed = pyqtSignal(str, object)
    hide_requested = pyqtSignal()

    def __init__(self, settings: dict, parent=None):
        super().__init__(parent)
        self.settings = settings
        self._lyric_offset_vals = [-0.6, -0.3, 0.0, 0.3, 0.6]
        self._setup_ui()

    def _setup_ui(self):
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setStyleSheet("""
            QScrollArea { background: transparent; border: none; }
            QScrollBar:vertical {
                background: rgba(255, 255, 255, 10);
                width: 5px;
                margin: 4px 0 4px 0;
                border-radius: 2.5px;
            }
            QScrollBar::handle:vertical {
                background: rgba(255, 255, 255, 70);
                min-height: 24px;
                border-radius: 2.5px;
            }
            QScrollBar::handle:vertical:hover {
                background: rgba(255, 255, 255, 115);
            }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }
        """)

        body = QWidget()
        body.setStyleSheet("background: transparent;")
        v = QVBoxLayout(body)
        v.setContentsMargins(4, 4, 8, 8)
        v.setSpacing(12)

        def make_section(title_text: str) -> tuple[QFrame, QVBoxLayout]:
            wrap = QFrame()
            wrap.setStyleSheet("""
                QFrame#SettingsCard {
                    background-color: rgba(255, 255, 255, 12);
                    border: 1px solid rgba(255, 255, 255, 22);
                    border-radius: 13px;
                }
            """)
            wrap.setObjectName("SettingsCard")
            ly = QVBoxLayout(wrap)
            ly.setContentsMargins(10, 10, 10, 10)
            ly.setSpacing(8)

            hdr = QLabel(title_text)
            hdr.setStyleSheet(
                "color: #38bdf8; font-size: 10px; font-weight: 700; "
                "letter-spacing: 0.6px; padding-left: 2px; border: none; background: transparent;"
            )
            ly.addWidget(hdr)
            return wrap, ly

        # --- SEKSI 1: TAMPILAN & POSISI ---
        c_disp, l_disp = make_section("TAMPILAN & POSISI")

        pos_box = QFrame()
        pos_box.setStyleSheet("""
            QFrame {
                background-color: rgba(255, 255, 255, 8);
                border: 1px solid rgba(255, 255, 255, 14);
                border-radius: 10px;
            }
        """)
        pos_ly = QVBoxLayout(pos_box)
        pos_ly.setContentsMargins(11, 8, 11, 9)
        pos_ly.setSpacing(6)

        lbl_pos_title = QLabel("Posisi di Layar")
        lbl_pos_title.setStyleSheet("color: #ffffff; font-size: 11.5px; font-weight: 600; border: none; background: transparent;")
        pos_ly.addWidget(lbl_pos_title)

        self.pos_bar = AnimatedTabBar(["Kiri", "Tengah", "Kanan"])
        pos_map = {"left": 0, "center": 1, "right": 2}
        pos_list = ["left", "center", "right"]
        self.pos_bar.set_current_index(pos_map.get(self.settings.get("position", "center"), 1), emit=False, instant=True)
        self.pos_bar.tab_changed.connect(lambda idx: self.setting_changed.emit("position", pos_list[idx]))
        pos_ly.addWidget(self.pos_bar)
        l_disp.addWidget(pos_box)

        idle_box = QFrame()
        idle_box.setStyleSheet("""
            QFrame {
                background-color: rgba(255, 255, 255, 8);
                border: 1px solid rgba(255, 255, 255, 14);
                border-radius: 10px;
            }
        """)
        idle_ly = QVBoxLayout(idle_box)
        idle_ly.setContentsMargins(11, 8, 11, 9)
        idle_ly.setSpacing(6)

        lbl_idle_title = QLabel("Tampilan Saat Idle")
        lbl_idle_title.setStyleSheet("color: #ffffff; font-size: 11.5px; font-weight: 600; border: none; background: transparent;")
        idle_ly.addWidget(lbl_idle_title)

        self.idle_bar = AnimatedTabBar(["Kapsul Kosong", "Jam Permanen"])
        self.idle_bar.set_current_index(1 if self.settings.get("idle_mode") == "clock" else 0, emit=False, instant=True)
        self.idle_bar.tab_changed.connect(
            lambda idx: self.setting_changed.emit("idle_mode", "clock" if idx == 1 else "empty")
        )
        idle_ly.addWidget(self.idle_bar)
        l_disp.addWidget(idle_box)

        self.tgl_edge_hide = ModernToggle(self.settings.get("auto_hide_edge", False))
        self.tgl_edge_hide.toggled.connect(lambda val: self.setting_changed.emit("auto_hide_edge", val))
        l_disp.addWidget(
            SettingItemRow(
                "Auto-Hide ke Tepi Atas",
                "Mengecil menjadi garis tipis di atas layar saat tidak aktif",
                control=self.tgl_edge_hide,
                clickable_toggle=self.tgl_edge_hide,
            )
        )

        op_box = QFrame()
        op_box.setStyleSheet("""
            QFrame {
                background-color: rgba(255, 255, 255, 8);
                border: 1px solid rgba(255, 255, 255, 14);
                border-radius: 10px;
            }
        """)
        op_ly = QVBoxLayout(op_box)
        op_ly.setContentsMargins(11, 8, 11, 9)
        op_ly.setSpacing(6)

        op_top = QHBoxLayout()
        lbl_op = QLabel("Opasitas Latar")
        lbl_op.setStyleSheet("color: #ffffff; font-size: 11.5px; font-weight: 600; border: none; background: transparent;")
        self.lbl_op_val = QLabel(f"{int(self.settings.get('opacity', 95))}%")
        self.lbl_op_val.setStyleSheet("color: #38bdf8; font-size: 11px; font-weight: 700; border: none; background: transparent;")
        op_top.addWidget(lbl_op)
        op_top.addStretch(1)
        op_top.addWidget(self.lbl_op_val)
        op_ly.addLayout(op_top)

        self.sld_opacity = NoWheelSlider(Qt.Orientation.Horizontal)
        self.sld_opacity.setRange(70, 100)
        self.sld_opacity.setValue(int(self.settings.get("opacity", 95)))
        self.sld_opacity.setCursor(Qt.CursorShape.PointingHandCursor)
        self.sld_opacity.setStyleSheet("""
            QSlider::groove:horizontal { height: 5px; background: rgba(255,255,255,34); border-radius: 2.5px; }
            QSlider::handle:horizontal { background: #ffffff; width: 13px; height: 13px; margin: -4px 0; border-radius: 6.5px; }
            QSlider::sub-page:horizontal { background: #38bdf8; border-radius: 2.5px; }
        """)
        self.sld_opacity.valueChanged.connect(self._on_opacity_slider)
        op_ly.addWidget(self.sld_opacity)
        l_disp.addWidget(op_box)

        v.addWidget(c_disp)

        # --- SEKSI 2: LIRIK SINKRON ---
        c_lyr, l_lyr = make_section("LIRIK SINKRON")

        self.tgl_show_lyrics = ModernToggle(self.settings.get("show_lyrics", True), active_color="#22c55e")
        self.tgl_show_lyrics.toggled.connect(lambda val: self.setting_changed.emit("show_lyrics", val))
        l_lyr.addWidget(
            SettingItemRow(
                "Tampilkan Lirik di Kapsul",
                "Menampilkan lirik berjalan saat island dalam mode ringkas",
                control=self.tgl_show_lyrics,
                clickable_toggle=self.tgl_show_lyrics,
            )
        )

        off_box = QFrame()
        off_box.setStyleSheet("""
            QFrame {
                background-color: rgba(255, 255, 255, 8);
                border: 1px solid rgba(255, 255, 255, 14);
                border-radius: 10px;
            }
        """)
        off_ly = QVBoxLayout(off_box)
        off_ly.setContentsMargins(11, 8, 11, 9)
        off_ly.setSpacing(6)

        lbl_le_title = QLabel("Sinkronisasi Waktu Lirik")
        lbl_le_title.setStyleSheet("color: #ffffff; font-size: 11.5px; font-weight: 600; border: none; background: transparent;")
        lbl_le_sub = QLabel("Geser minus jika lirik terlalu cepat, atau plus jika tertinggal")
        lbl_le_sub.setStyleSheet("color: rgba(255, 255, 255, 140); font-size: 9.5px; border: none; background: transparent;")
        off_ly.addWidget(lbl_le_title)
        off_ly.addWidget(lbl_le_sub)

        self.lyric_offset_bar = AnimatedTabBar(["-0.6s", "-0.3s", "Normal", "+0.3s", "+0.6s"])
        saved_off = float(self.settings.get("lyric_offset_sec", 0.0))
        init_off_idx = min(
            range(len(self._lyric_offset_vals)),
            key=lambda i: abs(self._lyric_offset_vals[i] - saved_off),
        )
        self.lyric_offset_bar.set_current_index(init_off_idx, emit=False, instant=True)
        self.lyric_offset_bar.tab_changed.connect(
            lambda idx: self.setting_changed.emit("lyric_offset_sec", self._lyric_offset_vals[idx])
        )
        off_ly.addWidget(self.lyric_offset_bar)
        l_lyr.addWidget(off_box)

        v.addWidget(c_lyr)

        # --- SEKSI 3: NOTIFIKASI & POP-UP ---
        c_al, l_al = make_section("NOTIFIKASI & POP-UP")

        all_alerts_on = any(
            self.settings.get(k, True)
            for k in ("alert_toast", "alert_charger", "alert_network", "alert_devices")
        )
        self.tgl_all_alerts = ModernToggle(all_alerts_on, active_color="#38bdf8")
        self.tgl_all_alerts.toggled.connect(self._on_all_alerts_toggled)
        l_al.addWidget(
            SettingItemRow(
                "Tampilkan Notifikasi",
                "Aktifkan pop-up notifikasi sistem, charger, jaringan, dan perangkat",
                control=self.tgl_all_alerts,
                clickable_toggle=self.tgl_all_alerts,
            )
        )

        self.cmb_dur = QComboBox()
        self.cmb_dur.addItems(["2 Detik", "4 Detik", "6 Detik", "8 Detik"])
        dur_vals = [2, 4, 6, 8]
        cur_dur = int(self.settings.get("peek_duration", 4))
        self.cmb_dur.setCurrentIndex(dur_vals.index(cur_dur) if cur_dur in dur_vals else 1)
        self.cmb_dur.setCursor(Qt.CursorShape.PointingHandCursor)
        self.cmb_dur.setStyleSheet("""
            QComboBox {
                background-color: rgba(255, 255, 255, 24);
                color: #ffffff;
                border: 1px solid rgba(255, 255, 255, 42);
                border-radius: 8px;
                padding: 4px 10px;
                font-size: 10.5px;
                font-weight: 600;
            }
            QComboBox:hover {
                background-color: rgba(255, 255, 255, 36);
            }
            QComboBox::drop-down { border: none; width: 16px; }
            QComboBox QAbstractItemView {
                background-color: #1e1e24;
                color: #ffffff;
                selection-background-color: rgba(56, 189, 248, 120);
                border: 1px solid rgba(255, 255, 255, 48);
            }
        """)
        self.cmb_dur.currentIndexChanged.connect(
            lambda idx: self.setting_changed.emit("peek_duration", dur_vals[idx])
        )
        l_al.addWidget(
            SettingItemRow(
                "Durasi Pop-up",
                "Lama notifikasi tampil di kapsul",
                control=self.cmb_dur,
            )
        )

        v.addWidget(c_al)

        # --- SEKSI 4: PERILAKU & SISTEM ---
        c_beh, l_beh = make_section("PERILAKU & SISTEM")

        self.tgl_autocollapse = ModernToggle(self.settings.get("auto_collapse", True))
        self.tgl_autocollapse.toggled.connect(lambda val: self.setting_changed.emit("auto_collapse", val))
        l_beh.addWidget(
            SettingItemRow(
                "Auto-Collapse Otomatis",
                "Kecilkan island saat mengklik jendela lain",
                control=self.tgl_autocollapse,
                clickable_toggle=self.tgl_autocollapse,
            )
        )

        self.tgl_autostart = ModernToggle(self.settings.get("autostart_windows", False))
        self.tgl_autostart.toggled.connect(self._on_autostart_toggled)
        l_beh.addWidget(
            SettingItemRow(
                "Jalankan Saat Startup",
                "Buka otomatis ketika Windows dinyalakan",
                control=self.tgl_autostart,
                clickable_toggle=self.tgl_autostart,
            )
        )

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)

        btn_hide_now = QPushButton("Sembunyikan ke Atas")
        btn_hide_now.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_hide_now.setStyleSheet("""
            QPushButton {
                background-color: rgba(56, 189, 248, 45);
                color: #e0f2fe;
                border: 1px solid rgba(56, 189, 248, 95);
                border-radius: 9px;
                padding: 7px 12px;
                font-size: 11px;
                font-weight: 600;
            }
            QPushButton:hover {
                background-color: rgba(56, 189, 248, 85);
                color: #ffffff;
            }
        """)
        btn_hide_now.clicked.connect(self.hide_requested.emit)

        btn_quit = QPushButton("Keluar")
        btn_quit.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_quit.setStyleSheet("""
            QPushButton {
                background-color: rgba(239, 68, 68, 45);
                color: #fecaca;
                border: 1px solid rgba(239, 68, 68, 95);
                border-radius: 9px;
                padding: 7px 14px;
                font-size: 11px;
                font-weight: 600;
            }
            QPushButton:hover {
                background-color: rgba(239, 68, 68, 110);
                color: #ffffff;
            }
        """)
        btn_quit.clicked.connect(QApplication.instance().quit)

        btn_row.addWidget(btn_hide_now, 1)
        btn_row.addWidget(btn_quit)
        l_beh.addLayout(btn_row)

        v.addWidget(c_beh)
        self.setWidget(body)

    def _on_all_alerts_toggled(self, checked: bool):
        for key in ("alert_toast", "alert_charger", "alert_network", "alert_devices"):
            self.setting_changed.emit(key, checked)

    def _on_opacity_slider(self, val: int):
        self.lbl_op_val.setText(f"{val}%")
        self.setting_changed.emit("opacity", val)

    def _on_autostart_toggled(self, checked: bool):
        if set_windows_autostart(checked):
            self.setting_changed.emit("autostart_windows", checked)

    def sync_offset_indicator(self):
        def _sync_all():
            self.pos_bar.set_current_index(self.pos_bar.current_idx, emit=False, instant=True)
            self.idle_bar.set_current_index(self.idle_bar.current_idx, emit=False, instant=True)
            self.lyric_offset_bar.set_current_index(self.lyric_offset_bar.current_idx, emit=False, instant=True)

        QTimer.singleShot(10, _sync_all)