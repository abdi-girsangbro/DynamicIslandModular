import io
import math
import random
import struct
import threading
import wave
from PyQt6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QBrush, QColor, QFont, QIntValidator, QLinearGradient, QPainter, QPen
from PyQt6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from core.ui_helpers import create_vector_icon

try:
    import winsound
    HAS_WINSOUND = True
except ImportError:
    HAS_WINSOUND = False


def _build_tone_wav(notes: list[tuple[float, int]]) -> bytes:
    """Membuat buffer WAV 16-bit mono secara prosedural tanpa butuh file audio eksternal."""
    sample_rate = 22050
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        frames = bytearray()
        for freq, dur_ms in notes:
            n_samples = int(sample_rate * (dur_ms / 1000.0))
            for i in range(n_samples):
                t = i / sample_rate
                env = min(1.0, i / 220.0) * max(0.0, 1.0 - (i / max(1, n_samples)) ** 1.6)
                val = int(14000 * env * math.sin(2.0 * math.pi * freq * t))
                frames.extend(struct.pack("<h", max(-32767, min(32767, val))))
        wf.writeframes(bytes(frames))
    return buf.getvalue()


_ALARM_SOUNDS: dict[str, list[tuple[float, int]]] = {
    "Chime": [(880.0, 140), (1174.66, 220)],
    "Bell": [(1046.5, 180), (1318.5, 180), (1567.98, 280)],
    "Digital": [(987.77, 110), (0.0, 50), (987.77, 110), (0.0, 50), (1318.51, 200)],
    "Soft Pulse": [(659.25, 190), (880.0, 260)],
    "Silent": [],
}


class CircularTimerCard(QWidget):
    """Kartu kiri bergaya liquid-glass dengan cincin progres, ikon stopwatch, label mode, & waktu besar."""
    clicked = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(134, 134)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("Klik untuk atur waktu custom")
        self.progress = 1.0
        self.mode_title = "COUNTDOWN"
        self.time_text = "25:00"
        self.is_running = False

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)

    def set_state(self, time_text: str, progress: float, mode_title: str, is_running: bool):
        self.time_text = time_text
        self.progress = max(0.0, min(1.0, progress))
        self.mode_title = mode_title.upper()
        self.is_running = is_running
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        w, h = float(self.width()), float(self.height())
        card_rect = QRectF(0.5, 0.5, w - 1.0, h - 1.0)

        bg_grad = QLinearGradient(0, 0, 0, h)
        bg_grad.setColorAt(0.0, QColor(32, 35, 45, 225))
        bg_grad.setColorAt(1.0, QColor(20, 22, 30, 240))
        p.setBrush(QBrush(bg_grad))
        p.setPen(QPen(QColor(255, 255, 255, 34), 1.0))
        p.drawRoundedRect(card_rect, 16.0, 16.0)

        cx, cy = w / 2.0, h / 2.0
        ring_r = min(w, h) * 0.40
        ring_rect = QRectF(cx - ring_r, cy - ring_r, ring_r * 2.0, ring_r * 2.0)

        track_pen = QPen(QColor(255, 255, 255, 36), 3.4)
        track_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(track_pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(ring_rect)

        if self.progress > 0.005:
            arc_color = QColor(250, 204, 21, 235 if self.is_running else 120)
            arc_pen = QPen(arc_color, 3.6)
            arc_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(arc_pen)
            start_angle = 90 * 16
            span_angle = -int(round(self.progress * 360 * 16))
            p.drawArc(ring_rect, start_angle, span_angle)

        ico_y = cy - ring_r * 0.54
        ico_r = 6.2
        ico_pen = QPen(QColor(175, 182, 198, 220), 1.35)
        ico_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(ico_pen)
        p.drawEllipse(QPointF(cx, ico_y), ico_r, ico_r)
        p.drawLine(QPointF(cx - 2.0, ico_y - ico_r - 2.2), QPointF(cx + 2.0, ico_y - ico_r - 2.2))
        p.drawLine(QPointF(cx, ico_y - ico_r), QPointF(cx, ico_y - ico_r - 2.2))
        p.drawLine(QPointF(cx, ico_y), QPointF(cx + 2.4, ico_y - 2.2))

        mode_font = QFont("Segoe UI Variable", 7, QFont.Weight.DemiBold)
        mode_font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 0.9)
        p.setFont(mode_font)
        p.setPen(QColor(170, 178, 194, 210))
        mode_rect = QRectF(cx - ring_r + 6, cy - ring_r * 0.30, (ring_r - 6) * 2.0, 15.0)
        p.drawText(mode_rect, Qt.AlignmentFlag.AlignCenter, self.mode_title)

        time_font = QFont("Segoe UI Variable", 19 if len(self.time_text) <= 5 else 14, QFont.Weight.Bold)
        p.setFont(time_font)
        p.setPen(QColor("#ffffff"))
        time_rect = QRectF(cx - ring_r + 4, cy - 4.0, (ring_r - 4) * 2.0, 32.0)
        p.drawText(time_rect, Qt.AlignmentFlag.AlignCenter, self.time_text)


class TimerTab(QWidget):
    """Tab 3: Focus Timer & Stopwatch dengan Kartu Cincin Progres, Custom Duration, & Kontrol Modern."""
    timer_state_changed = pyqtSignal(bool, int)
    timer_finished = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.mode = "Countdown"
        self.total_sec = 25 * 60
        self.rem_sec = 25 * 60
        self.elapsed_sec = 0
        self.active_preset_key: int | str = 25  # 5 | 15 | 25 | "custom"
        self.is_editing_custom = False
        self.running = False
        self.selected_sound = "Chime"

        self.ticker = QTimer(self)
        self.ticker.timeout.connect(self._on_tick)

        self._setup_ui()
        self._sync_ui()

    @staticmethod
    def fmt_mmss(sec: int) -> str:
        s = max(0, int(sec))
        hrs = s // 3600
        mins = (s % 3600) // 60
        secs = s % 60
        if hrs > 0:
            return f"{hrs:02d}:{mins:02d}:{secs:02d}"
        return f"{mins:02d}:{secs:02d}"

    def _play_alarm_sound(self, sound_name: str | None = None):
        name = sound_name or self.selected_sound
        notes = _ALARM_SOUNDS.get(name, [])
        if not notes or not HAS_WINSOUND:
            return

        def _worker():
            try:
                wav_bytes = _build_tone_wav(notes)
                winsound.PlaySound(wav_bytes, winsound.SND_MEMORY)
            except Exception:
                pass

        threading.Thread(target=_worker, daemon=True).start()

    def _setup_ui(self):
        root = QHBoxLayout(self)
        root.setContentsMargins(0, 2, 0, 0)
        root.setSpacing(10)

        # --- KIRI: KARTU CINCIN PROGRES ---
        self.ring_card = CircularTimerCard()
        self.ring_card.clicked.connect(self._toggle_custom_editor)
        root.addWidget(self.ring_card)

        # --- KANAN: 3 BARIS KONTROL ---
        right_col = QVBoxLayout()
        right_col.setContentsMargins(0, 0, 0, 0)
        right_col.setSpacing(7)

        # Baris 1A: Preset Waktu (5m, 15m, 25m, Custom)
        self.preset_bar = QWidget()
        preset_row = QHBoxLayout(self.preset_bar)
        preset_row.setContentsMargins(0, 0, 0, 0)
        preset_row.setSpacing(6)
        self.preset_buttons: dict[int | str, QPushButton] = {}
        for key, label in ((5, "5m"), (15, "15m"), (25, "25m"), ("custom", "Custom")):
            btn = QPushButton(label)
            btn.setFixedHeight(32)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            if key == "custom":
                btn.clicked.connect(self._toggle_custom_editor)
            else:
                btn.clicked.connect(lambda _, m=key: self._select_preset(m))
            self.preset_buttons[key] = btn
            preset_row.addWidget(btn, 1)
        right_col.addWidget(self.preset_bar)

        # Baris 1B: Editor Waktu Custom (Input angka dengan placeholder buram Menit & Detik)
        self.custom_bar = QWidget()
        self.custom_bar.setVisible(False)
        custom_row = QHBoxLayout(self.custom_bar)
        custom_row.setContentsMargins(0, 0, 0, 0)
        custom_row.setSpacing(5)

        input_css = """
            QLineEdit {
                background-color: rgba(34, 38, 49, 240);
                color: #ffffff;
                border: 1px solid rgba(250, 204, 21, 110);
                border-radius: 10px;
                padding: 2px 6px;
                font-size: 11px;
                font-weight: 700;
            }
            QLineEdit:focus {
                border: 1px solid #facc15;
                background-color: rgba(42, 47, 60, 250);
            }
        """

        self.input_min = QLineEdit()
        self.input_min.setPlaceholderText("Menit")
        self.input_min.setValidator(QIntValidator(0, 180, self))
        self.input_min.setMaxLength(3)
        self.input_min.setFixedHeight(32)
        self.input_min.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.input_min.setStyleSheet(input_css)
        self.input_min.returnPressed.connect(self._apply_custom_duration)

        sep_lbl = QLabel(":")
        sep_lbl.setStyleSheet("color: rgba(255, 255, 255, 160); font-weight: 700; font-size: 12px;")

        self.input_sec = QLineEdit()
        self.input_sec.setPlaceholderText("Detik")
        self.input_sec.setValidator(QIntValidator(0, 59, self))
        self.input_sec.setMaxLength(2)
        self.input_sec.setFixedHeight(32)
        self.input_sec.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.input_sec.setStyleSheet(input_css)
        self.input_sec.returnPressed.connect(self._apply_custom_duration)

        self.btn_apply_custom = QPushButton("Set")
        self.btn_apply_custom.setFixedSize(44, 32)
        self.btn_apply_custom.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_apply_custom.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                    stop:0 #fde047, stop:1 #f59e0b);
                color: #111827;
                border: 1px solid #fef08a;
                border-radius: 10px;
                font-size: 10.5px;
                font-weight: 700;
            }
            QPushButton:hover {
                background: #fef08a;
            }
        """)
        self.btn_apply_custom.clicked.connect(self._apply_custom_duration)

        self.btn_cancel_custom = QPushButton("✕")
        self.btn_cancel_custom.setFixedSize(28, 32)
        self.btn_cancel_custom.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_cancel_custom.setToolTip("Batal")
        self.btn_cancel_custom.setStyleSheet("""
            QPushButton {
                background-color: rgba(34, 38, 49, 230);
                color: #cbd5e1;
                border: 1px solid rgba(255, 255, 255, 28);
                border-radius: 10px;
                font-size: 10px;
                font-weight: 700;
            }
            QPushButton:hover {
                background-color: rgba(55, 60, 76, 245);
                color: #ffffff;
            }
        """)
        self.btn_cancel_custom.clicked.connect(self._close_custom_editor)

        custom_row.addWidget(self.input_min, 1)
        custom_row.addWidget(sep_lbl, 0)
        custom_row.addWidget(self.input_sec, 1)
        custom_row.addWidget(self.btn_apply_custom, 0)
        custom_row.addWidget(self.btn_cancel_custom, 0)
        right_col.addWidget(self.custom_bar)

        # Baris 2: Dropdown Mode, Dropdown Sound, & Tombol Shuffle Nada
        opt_row = QHBoxLayout()
        opt_row.setSpacing(6)

        combo_css = """
            QComboBox {
                background-color: rgba(34, 38, 49, 230);
                color: #e2e8f0;
                border: 1px solid rgba(255, 255, 255, 28);
                border-radius: 14px;
                padding: 4px 10px;
                font-size: 10px;
                font-weight: 600;
            }
            QComboBox:hover {
                background-color: rgba(45, 50, 64, 240);
                border-color: rgba(255, 255, 255, 55);
            }
            QComboBox::drop-down {
                border: none;
                width: 18px;
            }
            QComboBox QAbstractItemView {
                background-color: #181b23;
                color: #f8fafc;
                border: 1px solid rgba(255, 255, 255, 45);
                selection-background-color: rgba(250, 204, 21, 55);
                selection-color: #facc15;
                outline: none;
            }
        """

        self.combo_mode = QComboBox()
        self.combo_mode.setFixedHeight(30)
        self.combo_mode.setCursor(Qt.CursorShape.PointingHandCursor)
        self.combo_mode.addItems(["Countdown", "Stopwatch"])
        self.combo_mode.setStyleSheet(combo_css)
        self.combo_mode.currentTextChanged.connect(self._on_mode_changed)

        self.combo_sound = QComboBox()
        self.combo_sound.setFixedHeight(30)
        self.combo_sound.setCursor(Qt.CursorShape.PointingHandCursor)
        self.combo_sound.addItems(list(_ALARM_SOUNDS.keys()))
        self.combo_sound.setStyleSheet(combo_css)
        self.combo_sound.currentTextChanged.connect(self._on_sound_changed)

        self.btn_shuffle_sound = QPushButton()
        self.btn_shuffle_sound.setFixedSize(32, 30)
        self.btn_shuffle_sound.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_shuffle_sound.setToolTip("Acak & tes nada alarm")
        self.btn_shuffle_sound.setIcon(create_vector_icon("shuffle", "#93c5fd", 14))
        self.btn_shuffle_sound.setIconSize(QSize(14, 14))
        self.btn_shuffle_sound.setStyleSheet("""
            QPushButton {
                background-color: rgba(28, 52, 74, 230);
                border: 1px solid rgba(56, 189, 248, 70);
                border-radius: 11px;
            }
            QPushButton:hover {
                background-color: rgba(36, 70, 98, 245);
                border-color: rgba(56, 189, 248, 130);
            }
        """)
        self.btn_shuffle_sound.clicked.connect(self._shuffle_sound)

        opt_row.addWidget(self.combo_mode, 1)
        opt_row.addWidget(self.combo_sound, 1)
        opt_row.addWidget(self.btn_shuffle_sound, 0)
        right_col.addLayout(opt_row)

        # Baris 3: Tombol Utama Kuning (Start / Pause) + Tombol Reset
        action_row = QHBoxLayout()
        action_row.setSpacing(7)

        self.btn_start = QPushButton("Start")
        self.btn_start.setFixedHeight(34)
        self.btn_start.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_start.clicked.connect(self._toggle_start_pause)

        self.btn_reset = QPushButton("Reset")
        self.btn_reset.setFixedSize(68, 34)
        self.btn_reset.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_reset.setStyleSheet("""
            QPushButton {
                background-color: rgba(34, 38, 49, 235);
                color: #e2e8f0;
                border: 1px solid rgba(255, 255, 255, 28);
                border-radius: 17px;
                font-size: 11px;
                font-weight: 600;
            }
            QPushButton:hover {
                background-color: rgba(48, 53, 68, 245);
                color: #ffffff;
            }
        """)
        self.btn_reset.clicked.connect(self._reset_timer)

        action_row.addWidget(self.btn_start, 1)
        action_row.addWidget(self.btn_reset, 0)
        right_col.addLayout(action_row)

        root.addLayout(right_col, 1)

    def _toggle_custom_editor(self):
        if self.mode != "Countdown":
            return
        if not self.is_editing_custom:
            self.is_editing_custom = True
            self.input_min.clear()
            self.input_sec.clear()
            self.preset_bar.setVisible(False)
            self.custom_bar.setVisible(True)
            self.input_min.setFocus()
        else:
            self._close_custom_editor()

    def _close_custom_editor(self):
        self.is_editing_custom = False
        self.custom_bar.setVisible(False)
        self.preset_bar.setVisible(True)

    def _apply_custom_duration(self):
        min_txt = self.input_min.text().strip()
        sec_txt = self.input_sec.text().strip()
        mins = int(min_txt) if min_txt.isdigit() else 0
        secs = min(59, int(sec_txt)) if sec_txt.isdigit() else 0
        new_total = mins * 60 + secs
        if new_total <= 0:
            new_total = 10
        self.ticker.stop()
        self.running = False
        self.active_preset_key = "custom"
        self.total_sec = new_total
        self.rem_sec = new_total
        self._close_custom_editor()
        self._sync_ui()
        self.timer_state_changed.emit(False, self.rem_sec)

    def _apply_preset_styles(self):
        inactive_css = """
            QPushButton {
                background-color: rgba(34, 38, 49, 230);
                color: #e2e8f0;
                border: 1px solid rgba(255, 255, 255, 26);
                border-radius: 11px;
                font-size: 10.5px;
                font-weight: 600;
            }
            QPushButton:hover {
                background-color: rgba(46, 51, 66, 240);
                color: #ffffff;
            }
            QPushButton:disabled {
                color: rgba(255, 255, 255, 70);
            }
        """
        active_css = """
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                    stop:0 #fde047, stop:1 #f59e0b);
                color: #111827;
                border: 1px solid #fef08a;
                border-radius: 11px;
                font-size: 10.5px;
                font-weight: 700;
            }
        """
        is_countdown = self.mode == "Countdown"
        for key, btn in self.preset_buttons.items():
            btn.setEnabled(is_countdown)
            if is_countdown and key == self.active_preset_key:
                btn.setStyleSheet(active_css)
            else:
                btn.setStyleSheet(inactive_css)

    def _apply_start_button_style(self):
        if self.running:
            self.btn_start.setText("Pause")
            self.btn_start.setStyleSheet("""
                QPushButton {
                    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                        stop:0 #fb923c, stop:1 #ea580c);
                    color: #ffffff;
                    border: 1px solid rgba(254, 215, 170, 150);
                    border-radius: 17px;
                    font-size: 11.5px;
                    font-weight: 700;
                }
                QPushButton:hover {
                    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                        stop:0 #fdba74, stop:1 #f97316);
                }
            """)
        else:
            self.btn_start.setText("Start")
            self.btn_start.setStyleSheet("""
                QPushButton {
                    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                        stop:0 #fde047, stop:1 #f59e0b);
                    color: #111827;
                    border: 1px solid #fef08a;
                    border-radius: 17px;
                    font-size: 11.5px;
                    font-weight: 700;
                }
                QPushButton:hover {
                    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                        stop:0 #fef08a, stop:1 #fbbf24);
                }
            """)

    def _sync_ui(self):
        self._apply_preset_styles()
        self._apply_start_button_style()
        if self.mode == "Countdown":
            prog = (self.rem_sec / self.total_sec) if self.total_sec > 0 else 0.0
            self.ring_card.set_state(self.fmt_mmss(self.rem_sec), prog, "COUNTDOWN", self.running)
        else:
            prog = (self.elapsed_sec % 60) / 60.0 if self.running or self.elapsed_sec > 0 else 1.0
            self.ring_card.set_state(self.fmt_mmss(self.elapsed_sec), prog, "STOPWATCH", self.running)

    def _select_preset(self, mins: int):
        if self.mode != "Countdown":
            return
        self.ticker.stop()
        self.running = False
        self.active_preset_key = mins
        self.total_sec = mins * 60
        self.rem_sec = self.total_sec
        self._close_custom_editor()
        self._sync_ui()
        self.timer_state_changed.emit(False, self.rem_sec)

    def _on_mode_changed(self, new_mode: str):
        self.ticker.stop()
        self.running = False
        self.mode = new_mode
        self._close_custom_editor()
        if self.mode == "Countdown":
            if isinstance(self.active_preset_key, int):
                self.total_sec = self.active_preset_key * 60
            self.rem_sec = self.total_sec
            self._sync_ui()
            self.timer_state_changed.emit(False, self.rem_sec)
        else:
            self.elapsed_sec = 0
            self._sync_ui()
            self.timer_state_changed.emit(False, 0)

    def _on_sound_changed(self, sound_name: str):
        self.selected_sound = sound_name
        self._play_alarm_sound(sound_name)

    def _shuffle_sound(self):
        choices = [s for s in _ALARM_SOUNDS.keys() if s != self.selected_sound and s != "Silent"]
        if choices:
            picked = random.choice(choices)
            self.combo_sound.setCurrentText(picked)

    def _toggle_start_pause(self):
        if self.is_editing_custom:
            self._apply_custom_duration()
        if self.running:
            self.ticker.stop()
            self.running = False
            self._sync_ui()
            disp = self.rem_sec if self.mode == "Countdown" else self.elapsed_sec
            self.timer_state_changed.emit(False, disp)
        else:
            if self.mode == "Countdown" and self.rem_sec <= 0:
                self.rem_sec = self.total_sec
            self.running = True
            self.ticker.start(1000)
            self._sync_ui()
            disp = self.rem_sec if self.mode == "Countdown" else self.elapsed_sec
            self.timer_state_changed.emit(True, disp)

    def _reset_timer(self):
        self.ticker.stop()
        self.running = False
        if self.mode == "Countdown":
            self.rem_sec = self.total_sec
            self._sync_ui()
            self.timer_state_changed.emit(False, self.rem_sec)
        else:
            self.elapsed_sec = 0
            self._sync_ui()
            self.timer_state_changed.emit(False, 0)

    def _on_tick(self):
        if self.mode == "Countdown":
            if self.rem_sec > 0:
                self.rem_sec -= 1
                self._sync_ui()
                self.timer_state_changed.emit(True, self.rem_sec)
            if self.rem_sec <= 0:
                self.ticker.stop()
                self.running = False
                self._sync_ui()
                self._play_alarm_sound()
                self.timer_state_changed.emit(False, 0)
                self.timer_finished.emit()
        else:
            self.elapsed_sec += 1
            self._sync_ui()
            self.timer_state_changed.emit(True, self.elapsed_sec)