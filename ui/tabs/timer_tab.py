import io
import math
import struct
import threading
import wave

try:
    import winsound
    HAS_WINSOUND = True
except ImportError:
    HAS_WINSOUND = False

from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QFont, QIntValidator
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget


def _build_chime_wav() -> bytes:
    """Membuat audio WAV chime harmonis 4 nada (C5-E5-G5-C6) di memori tanpa file eksternal."""
    sample_rate = 44100
    notes = [
        (523.25, 0.14),   # C5
        (659.25, 0.14),   # E5
        (783.99, 0.14),   # G5
        (1046.50, 0.36),  # C6
    ]
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)

        frames = bytearray()
        for freq, dur in notes:
            total_samples = int(sample_rate * dur)
            for i in range(total_samples):
                t = i / sample_rate
                attack = min(1.0, t / 0.012)
                decay = math.exp(-4.8 * t)
                env = attack * decay

                val = 0.78 * math.sin(2.0 * math.pi * freq * t) + 0.22 * math.sin(2.0 * math.pi * (freq * 2.0) * t)
                sample = int(max(-32767, min(32767, val * env * 24000)))
                frames.extend(struct.pack("<h", sample))

        wf.writeframes(bytes(frames))
    return buf.getvalue()


_CHIME_WAV_BYTES = _build_chime_wav()


class TimerTab(QWidget):
    """Tab 2: Focus Timer / Pomodoro dengan preset, durasi kustom, & alarm selesai."""
    timer_state_changed = pyqtSignal(bool, int)  # (is_running, remaining_seconds)
    timer_finished = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.timer_total_sec = 25 * 60
        self.timer_rem_sec = 25 * 60
        self.timer_running = False
        self._stop_alarm_event = threading.Event()

        self.timer_tick = QTimer(self)
        self.timer_tick.timeout.connect(self._on_timer_second)

        self._setup_ui()

    @staticmethod
    def fmt_mmss(total_sec: int) -> str:
        m = max(0, total_sec) // 60
        s = max(0, total_sec) % 60
        return f"{m:02d}:{s:02d}"

    def _play_finish_sound(self):
        """Memutar bunyi chime 2x di background thread saat timer mencapai 00:00."""
        self._stop_alarm_event.clear()

        def _worker():
            if not HAS_WINSOUND:
                return
            for _ in range(2):
                if self._stop_alarm_event.is_set():
                    break
                try:
                    winsound.PlaySound(_CHIME_WAV_BYTES, winsound.SND_MEMORY)
                except Exception:
                    break
                if self._stop_alarm_event.wait(0.25):
                    break

        threading.Thread(target=_worker, daemon=True).start()

    def _stop_finish_sound(self):
        self._stop_alarm_event.set()
        if HAS_WINSOUND:
            try:
                winsound.PlaySound(None, 0)
            except Exception:
                pass

    def _setup_ui(self):
        t_layout = QHBoxLayout(self)
        t_layout.setContentsMargins(2, 2, 2, 2)
        t_layout.setSpacing(8)

        timer_card = QFrame()
        timer_card.setStyleSheet("""
            QFrame {
                background-color: rgba(255, 255, 255, 18);
                border: 1px solid rgba(255, 255, 255, 30);
                border-radius: 13px;
            }
        """)
        tc_v = QVBoxLayout(timer_card)
        tc_v.setContentsMargins(10, 6, 10, 6)
        tc_v.setSpacing(2)
        tc_v.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.lbl_timer_status = QLabel("FOCUS TIMER")
        self.lbl_timer_status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_timer_status.setStyleSheet("color: rgba(255, 255, 255, 160); font-size: 8.5px; font-weight: 700; border: none;")

        self.lbl_timer_big = QLabel("25:00")
        self.lbl_timer_big.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_timer_big.setFont(QFont("Segoe UI Variable", 22, QFont.Weight.Bold))
        self.lbl_timer_big.setStyleSheet("color: #ffffff; border: none;")

        tc_v.addWidget(self.lbl_timer_status)
        tc_v.addWidget(self.lbl_timer_big)

        timer_right = QVBoxLayout()
        timer_right.setSpacing(5)

        presets_row = QHBoxLayout()
        presets_row.setSpacing(4)
        for mins in (5, 15, 25, 45):
            b_pre = QPushButton(f"{mins}m")
            b_pre.setCursor(Qt.CursorShape.PointingHandCursor)
            b_pre.setStyleSheet("""
                QPushButton {
                    background-color: rgba(255, 255, 255, 20);
                    color: rgba(255, 255, 255, 235);
                    border: 1px solid rgba(255, 255, 255, 32);
                    border-radius: 7px;
                    padding: 3px;
                    font-size: 9.5px;
                    font-weight: 600;
                }
                QPushButton:hover {
                    background-color: rgba(251, 191, 36, 70);
                    border: 1px solid rgba(251, 191, 36, 130);
                    color: #ffffff;
                }
            """)
            b_pre.clicked.connect(lambda checked, m=mins: self.set_duration(m, 0))
            presets_row.addWidget(b_pre)

        custom_row = QHBoxLayout()
        custom_row.setSpacing(4)

        input_css = """
            QLineEdit {
                background-color: rgba(255, 255, 255, 20);
                color: #ffffff;
                border: 1px solid rgba(255, 255, 255, 36);
                border-radius: 7px;
                padding: 3px 6px;
                font-size: 10px;
                font-weight: 600;
            }
            QLineEdit:focus {
                background-color: rgba(255, 255, 255, 30);
                border: 1px solid rgba(56, 189, 248, 150);
            }
        """

        self.inp_custom_min = QLineEdit()
        self.inp_custom_min.setPlaceholderText("Menit")
        self.inp_custom_min.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.inp_custom_min.setValidator(QIntValidator(0, 180, self))
        self.inp_custom_min.setMaxLength(3)
        self.inp_custom_min.setStyleSheet(input_css)
        self.inp_custom_min.returnPressed.connect(self._apply_custom_timer)

        self.inp_custom_sec = QLineEdit()
        self.inp_custom_sec.setPlaceholderText("Detik")
        self.inp_custom_sec.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.inp_custom_sec.setValidator(QIntValidator(0, 59, self))
        self.inp_custom_sec.setMaxLength(2)
        self.inp_custom_sec.setStyleSheet(input_css)
        self.inp_custom_sec.returnPressed.connect(self._apply_custom_timer)

        btn_apply_custom = QPushButton("Set")
        btn_apply_custom.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_apply_custom.setStyleSheet("""
            QPushButton {
                background-color: rgba(56, 189, 248, 60);
                color: #e0f2fe;
                border: 1px solid rgba(56, 189, 248, 110);
                border-radius: 7px;
                padding: 3px 9px;
                font-size: 9.5px;
                font-weight: 700;
            }
            QPushButton:hover {
                background-color: rgba(56, 189, 248, 105);
                color: #ffffff;
            }
        """)
        btn_apply_custom.clicked.connect(self._apply_custom_timer)

        custom_row.addWidget(self.inp_custom_min, 1)
        custom_row.addWidget(self.inp_custom_sec, 1)
        custom_row.addWidget(btn_apply_custom)

        t_ctrl_row = QHBoxLayout()
        t_ctrl_row.setSpacing(6)
        self.btn_timer_toggle = QPushButton("Start")
        self.btn_timer_toggle.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_timer_toggle.setStyleSheet("""
            QPushButton {
                background-color: #fbbf24;
                color: #111115;
                border: none;
                border-radius: 9px;
                padding: 5px 10px;
                font-size: 10px;
                font-weight: 700;
            }
            QPushButton:hover {
                background-color: #fcd34d;
            }
        """)
        self.btn_timer_toggle.clicked.connect(self.toggle_timer)

        btn_timer_reset = QPushButton("Reset")
        btn_timer_reset.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_timer_reset.setStyleSheet("""
            QPushButton {
                background-color: rgba(255, 255, 255, 20);
                color: rgba(255, 255, 255, 230);
                border: 1px solid rgba(255, 255, 255, 34);
                border-radius: 9px;
                padding: 5px 10px;
                font-size: 10px;
                font-weight: 600;
            }
            QPushButton:hover {
                background-color: rgba(255, 255, 255, 42);
            }
        """)
        btn_timer_reset.clicked.connect(self.reset_timer)

        t_ctrl_row.addWidget(self.btn_timer_toggle, 2)
        t_ctrl_row.addWidget(btn_timer_reset, 1)

        timer_right.addLayout(presets_row)
        timer_right.addLayout(custom_row)
        timer_right.addLayout(t_ctrl_row)

        t_layout.addWidget(timer_card, 5)
        t_layout.addLayout(timer_right, 6)

    def set_duration(self, mins: int, secs: int = 0):
        self._stop_finish_sound()
        total = max(1, mins * 60 + secs)
        self.timer_running = False
        self.timer_tick.stop()
        self.timer_total_sec = total
        self.timer_rem_sec = total
        self.lbl_timer_big.setText(self.fmt_mmss(self.timer_rem_sec))
        if mins > 0 and secs > 0:
            self.lbl_timer_status.setText(f"SET {mins}M {secs}S")
        elif secs > 0:
            self.lbl_timer_status.setText(f"SET {secs} DETIK")
        else:
            self.lbl_timer_status.setText(f"SET {mins} MENIT")
        self.btn_timer_toggle.setText("Start")
        self.timer_state_changed.emit(False, self.timer_rem_sec)

    def _apply_custom_timer(self):
        min_txt = self.inp_custom_min.text().strip()
        sec_txt = self.inp_custom_sec.text().strip()
        if not min_txt and not sec_txt:
            return
        mins = int(min_txt) if min_txt else 0
        secs = min(59, int(sec_txt)) if sec_txt else 0
        if mins == 0 and secs == 0:
            return
        self.set_duration(mins, secs)
        self.inp_custom_min.clear()
        self.inp_custom_sec.clear()
        self.inp_custom_min.clearFocus()
        self.inp_custom_sec.clearFocus()

    def toggle_timer(self):
        self._stop_finish_sound()
        if self.timer_running:
            self.timer_running = False
            self.timer_tick.stop()
            self.btn_timer_toggle.setText("Resume")
            self.lbl_timer_status.setText("PAUSED")
        else:
            if self.timer_rem_sec <= 0:
                self.timer_rem_sec = self.timer_total_sec
            self.timer_running = True
            self.timer_tick.start(1000)
            self.btn_timer_toggle.setText("Pause")
            self.lbl_timer_status.setText("RUNNING")
        self.timer_state_changed.emit(self.timer_running, self.timer_rem_sec)

    def reset_timer(self):
        self._stop_finish_sound()
        self.timer_running = False
        self.timer_tick.stop()
        self.timer_rem_sec = self.timer_total_sec
        self.lbl_timer_big.setText(self.fmt_mmss(self.timer_rem_sec))
        self.lbl_timer_status.setText("FOCUS TIMER")
        self.btn_timer_toggle.setText("Start")
        self.timer_state_changed.emit(False, self.timer_rem_sec)

    def _on_timer_second(self):
        if not self.timer_running:
            return
        self.timer_rem_sec -= 1
        txt = self.fmt_mmss(self.timer_rem_sec)
        self.lbl_timer_big.setText(txt)

        if self.timer_rem_sec <= 0:
            self.timer_running = False
            self.timer_tick.stop()
            self.btn_timer_toggle.setText("Start")
            self.lbl_timer_status.setText("SELESAI!")
            self._play_finish_sound()
            self.timer_state_changed.emit(False, 0)
            self.timer_finished.emit()
        else:
            self.timer_state_changed.emit(True, self.timer_rem_sec)