import os
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import QApplication, QFrame, QHBoxLayout, QLabel, QProgressBar, QPushButton, QVBoxLayout, QWidget
from core.settings import trim_windows_working_sets
from core.ui_helpers import progress_bar_css


class SystemTab(QWidget):
    """Tab 3: System Performance Monitor (CPU, RAM, GPU, Top RAM + Free RAM, Net & Battery)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._setup_ui()

    def _setup_ui(self):
        sys_layout = QVBoxLayout(self)
        sys_layout.setContentsMargins(2, 2, 2, 2)
        sys_layout.setSpacing(5)

        cards_row = QHBoxLayout()
        cards_row.setSpacing(6)

        card_css = """
            QFrame {
                background-color: rgba(255, 255, 255, 18);
                border: 1px solid rgba(255, 255, 255, 30);
                border-radius: 11px;
            }
        """

        # CPU Card
        cpu_card = QFrame()
        cpu_card.setStyleSheet(card_css)
        cpu_v = QVBoxLayout(cpu_card)
        cpu_v.setContentsMargins(8, 5, 8, 5)
        cpu_v.setSpacing(2)

        lbl_cpu_hdr = QLabel("CPU")
        lbl_cpu_hdr.setStyleSheet("color: rgba(255, 255, 255, 155); font-size: 8.5px; font-weight: 700; border: none;")
        self.lbl_cpu_val = QLabel("0%")
        self.lbl_cpu_val.setFont(QFont("Segoe UI Variable", 12, QFont.Weight.Bold))
        self.lbl_cpu_val.setStyleSheet("color: #ffffff; border: none;")

        self.bar_cpu = QProgressBar()
        self.bar_cpu.setRange(0, 100)
        self.bar_cpu.setTextVisible(False)
        self.bar_cpu.setFixedHeight(4)
        self.bar_cpu.setStyleSheet(progress_bar_css("#38bdf8"))

        self.lbl_cpu_sub = QLabel(f"{os.cpu_count() or 4} Cores")
        self.lbl_cpu_sub.setStyleSheet("color: rgba(255, 255, 255, 145); font-size: 8.5px; border: none;")

        cpu_v.addWidget(lbl_cpu_hdr)
        cpu_v.addWidget(self.lbl_cpu_val)
        cpu_v.addWidget(self.bar_cpu)
        cpu_v.addWidget(self.lbl_cpu_sub)

        # RAM Card
        ram_card = QFrame()
        ram_card.setStyleSheet(card_css)
        ram_v = QVBoxLayout(ram_card)
        ram_v.setContentsMargins(8, 5, 8, 5)
        ram_v.setSpacing(2)

        lbl_ram_hdr = QLabel("RAM")
        lbl_ram_hdr.setStyleSheet("color: rgba(255, 255, 255, 155); font-size: 8.5px; font-weight: 700; border: none;")
        self.lbl_ram_val = QLabel("0%")
        self.lbl_ram_val.setFont(QFont("Segoe UI Variable", 12, QFont.Weight.Bold))
        self.lbl_ram_val.setStyleSheet("color: #ffffff; border: none;")

        self.bar_ram = QProgressBar()
        self.bar_ram.setRange(0, 100)
        self.bar_ram.setTextVisible(False)
        self.bar_ram.setFixedHeight(4)
        self.bar_ram.setStyleSheet(progress_bar_css("#a855f7"))

        self.lbl_ram_sub = QLabel("0.0 / 0.0 GB")
        self.lbl_ram_sub.setStyleSheet("color: rgba(255, 255, 255, 145); font-size: 8.5px; border: none;")

        ram_v.addWidget(lbl_ram_hdr)
        ram_v.addWidget(self.lbl_ram_val)
        ram_v.addWidget(self.bar_ram)
        ram_v.addWidget(self.lbl_ram_sub)

        # GPU Card
        gpu_card = QFrame()
        gpu_card.setStyleSheet(card_css)
        gpu_v = QVBoxLayout(gpu_card)
        gpu_v.setContentsMargins(8, 5, 8, 5)
        gpu_v.setSpacing(2)

        lbl_gpu_hdr = QLabel("GPU")
        lbl_gpu_hdr.setStyleSheet("color: rgba(255, 255, 255, 155); font-size: 8.5px; font-weight: 700; border: none;")
        self.lbl_gpu_val = QLabel("0%")
        self.lbl_gpu_val.setFont(QFont("Segoe UI Variable", 12, QFont.Weight.Bold))
        self.lbl_gpu_val.setStyleSheet("color: #ffffff; border: none;")

        self.bar_gpu = QProgressBar()
        self.bar_gpu.setRange(0, 100)
        self.bar_gpu.setTextVisible(False)
        self.bar_gpu.setFixedHeight(4)
        self.bar_gpu.setStyleSheet(progress_bar_css("#10b981"))

        self.lbl_gpu_sub = QLabel("Graphics")
        self.lbl_gpu_sub.setStyleSheet("color: rgba(255, 255, 255, 145); font-size: 8.5px; border: none;")

        gpu_v.addWidget(lbl_gpu_hdr)
        gpu_v.addWidget(self.lbl_gpu_val)
        gpu_v.addWidget(self.bar_gpu)
        gpu_v.addWidget(self.lbl_gpu_sub)

        cards_row.addWidget(cpu_card)
        cards_row.addWidget(ram_card)
        cards_row.addWidget(gpu_card)

        # Top RAM + Free RAM Bar
        ram_bar = QFrame()
        ram_bar.setStyleSheet("""
            QFrame {
                background-color: rgba(255, 255, 255, 16);
                border: 1px solid rgba(255, 255, 255, 26);
                border-radius: 9px;
            }
        """)
        rb_h = QHBoxLayout(ram_bar)
        rb_h.setContentsMargins(8, 3, 6, 3)

        self.lbl_top_ram = QLabel("Top RAM: —")
        self.lbl_top_ram.setStyleSheet("color: rgba(255, 255, 255, 230); font-size: 9.5px; font-weight: 600; border: none;")

        self.btn_trim_ram = QPushButton("Free RAM")
        self.btn_trim_ram.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_trim_ram.setStyleSheet("""
            QPushButton {
                background-color: rgba(168, 85, 247, 65);
                color: #f3e8ff;
                border: 1px solid rgba(168, 85, 247, 115);
                border-radius: 6px;
                padding: 2px 7px;
                font-size: 8.5px;
                font-weight: 700;
            }
            QPushButton:hover {
                background-color: rgba(168, 85, 247, 125);
                color: #ffffff;
            }
        """)
        self.btn_trim_ram.clicked.connect(self._on_trim_ram_clicked)

        rb_h.addWidget(self.lbl_top_ram, 1)
        rb_h.addWidget(self.btn_trim_ram)

        # Network & Battery Bar
        bottom_sys = QFrame()
        bottom_sys.setStyleSheet("""
            QFrame {
                background-color: rgba(255, 255, 255, 16);
                border: 1px solid rgba(255, 255, 255, 26);
                border-radius: 9px;
            }
        """)
        b_sys_h = QHBoxLayout(bottom_sys)
        b_sys_h.setContentsMargins(9, 4, 9, 4)

        self.lbl_net_stat = QLabel("↓ 0 KB/s   ↑ 0 KB/s")
        self.lbl_net_stat.setStyleSheet("color: rgba(255, 255, 255, 235); font-size: 9.5px; font-weight: 600; border: none;")

        self.lbl_batt_stat = QLabel("Battery: --%")
        self.lbl_batt_stat.setStyleSheet("color: #34d399; font-size: 9.5px; font-weight: 600; border: none;")

        b_sys_h.addWidget(self.lbl_net_stat)
        b_sys_h.addStretch(1)
        b_sys_h.addWidget(self.lbl_batt_stat)

        sys_layout.addLayout(cards_row)
        sys_layout.addWidget(ram_bar)
        sys_layout.addWidget(bottom_sys)

    def update_stats(self, data: dict):
        if not data.get("available"):
            self.lbl_cpu_val.setText("N/A")
            self.lbl_ram_val.setText("N/A")
            self.lbl_gpu_val.setText("N/A")
            return

        cpu = int(round(data["cpu"]))
        ram = int(round(data["ram_pct"]))
        gpu = int(round(data["gpu_pct"]))

        self.lbl_cpu_val.setText(f"{cpu}%")
        self.bar_cpu.setValue(cpu)
        self.bar_cpu.setStyleSheet(progress_bar_css("#f87171" if cpu >= 85 else "#38bdf8"))

        self.lbl_ram_val.setText(f"{ram}%")
        self.bar_ram.setValue(ram)
        self.bar_ram.setStyleSheet(progress_bar_css("#f87171" if ram >= 88 else "#a855f7"))
        self.lbl_ram_sub.setText(f"{data['ram_used']:.1f} / {data['ram_total']:.1f} GB")

        self.lbl_gpu_val.setText(f"{gpu}%")
        self.bar_gpu.setValue(gpu)
        self.bar_gpu.setStyleSheet(progress_bar_css("#f87171" if gpu >= 88 else "#10b981"))
        self.lbl_gpu_sub.setText(data.get("gpu_name", "Graphics"))

        top_name, top_gb = data.get("top_ram", ("—", 0.0))
        if top_gb > 0:
            short_proc = top_name if len(top_name) <= 16 else top_name[:14] + "…"
            self.lbl_top_ram.setText(f"Top RAM: {short_proc} ({top_gb:.1f} GB)")
        else:
            self.lbl_top_ram.setText("Top RAM: —")

        def fmt_speed(bps):
            if bps >= 1024 * 1024:
                return f"{bps / (1024 * 1024):.1f} MB/s"
            return f"{bps / 1024:.0f} KB/s"

        self.lbl_net_stat.setText(
            f"↓ {fmt_speed(data['down_bps'])}   ↑ {fmt_speed(data['up_bps'])}"
        )

        if data["batt_pct"] >= 0:
            plug_txt = " ⚡" if data["batt_plug"] else ""
            self.lbl_batt_stat.setText(f"Battery: {data['batt_pct']}%{plug_txt}")
        else:
            self.lbl_batt_stat.setText("AC Power")

    def _on_trim_ram_clicked(self):
        self.btn_trim_ram.setText("Cleaning...")
        QApplication.processEvents()
        count = trim_windows_working_sets()
        self.btn_trim_ram.setText(f"Cleaned ({count})")
        QTimer.singleShot(1600, lambda: self.btn_trim_ram.setText("Free RAM"))
