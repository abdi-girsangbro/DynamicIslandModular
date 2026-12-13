import os
from PyQt6.QtCore import QEasingCurve, QPropertyAnimation, QRect, QRectF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QBrush, QColor, QFont, QIcon, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QPushButton, QWidget


def make_rounded_pixmap(src: QPixmap, size: int = 48, radius: float = 10.0) -> QPixmap:
    dpr = 2
    out = QPixmap(size * dpr, size * dpr)
    out.fill(Qt.GlobalColor.transparent)
    p = QPainter(out)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
    p.scale(dpr, dpr)

    path = QPainterPath()
    path.addRoundedRect(QRectF(0, 0, size, size), radius, radius)
    p.setClipPath(path)

    scaled = src.scaled(
        size * dpr,
        size * dpr,
        Qt.AspectRatioMode.KeepAspectRatioByExpanding,
        Qt.TransformationMode.SmoothTransformation,
    )
    sx = (scaled.width() - size * dpr) // 2
    sy = (scaled.height() - size * dpr) // 2
    p.drawPixmap(QRect(0, 0, size, size), scaled, QRect(sx, sy, size * dpr, size * dpr))

    p.setClipping(False)
    p.setPen(QPen(QColor(255, 255, 255, 42), 0.8))
    p.drawPath(path)
    p.end()
    out.setDevicePixelRatio(dpr)
    return out


def create_default_album_art(size: int = 48, radius: float = 10.0) -> QPixmap:
    dpr = 2
    out = QPixmap(size * dpr, size * dpr)
    out.fill(Qt.GlobalColor.transparent)
    p = QPainter(out)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.scale(dpr, dpr)

    path = QPainterPath()
    path.addRoundedRect(QRectF(0, 0, size, size), radius, radius)
    grad = QLinearGradient(0, 0, size, size)
    grad.setColorAt(0.0, QColor("#334155"))
    grad.setColorAt(1.0, QColor("#1e293b"))
    p.fillPath(path, QBrush(grad))
    p.setPen(QPen(QColor(255, 255, 255, 38), 0.8))
    p.drawPath(path)

    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QBrush(QColor(255, 255, 255, 195)))
    cx, cy = size / 2.0, size / 2.0
    p.drawEllipse(QRectF(cx - 8, cy + 3, 6.5, 5.2))
    p.drawEllipse(QRectF(cx + 2, cy + 1, 6.5, 5.2))
    p.drawRect(QRectF(cx - 3.2, cy - 9, 1.8, 14))
    p.drawRect(QRectF(cx + 6.8, cy - 11, 1.8, 14))
    beam = QPainterPath()
    beam.moveTo(cx - 3.2, cy - 9)
    beam.lineTo(cx + 8.6, cy - 11)
    beam.lineTo(cx + 8.6, cy - 8.2)
    beam.lineTo(cx - 3.2, cy - 6.2)
    beam.closeSubpath()
    p.drawPath(beam)

    p.end()
    out.setDevicePixelRatio(dpr)
    return out


def create_vector_icon(kind: str, color: str = "#ffffff", size: int = 20) -> QIcon:
    """Menggambar ikon vektor tajam tanpa emoji Windows."""
    dpr = 2
    px = QPixmap(size * dpr, size * dpr)
    px.fill(Qt.GlobalColor.transparent)

    p = QPainter(px)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.scale(dpr, dpr)

    c = QColor(color)
    p.setBrush(QBrush(c))
    p.setPen(Qt.PenStyle.NoPen)

    if kind == "play":
        path = QPainterPath()
        path.moveTo(6.5, 4.0)
        path.lineTo(16.0, 10.0)
        path.lineTo(6.5, 16.0)
        path.closeSubpath()
        p.drawPath(path)

    elif kind == "pause":
        p.drawRoundedRect(QRectF(5.5, 4.2, 3.2, 11.6), 1.5, 1.5)
        p.drawRoundedRect(QRectF(11.3, 4.2, 3.2, 11.6), 1.5, 1.5)

    elif kind == "next":
        path1 = QPainterPath()
        path1.moveTo(4.0, 5.2)
        path1.lineTo(11.2, 10.0)
        path1.lineTo(4.0, 14.8)
        path1.closeSubpath()
        p.drawPath(path1)

        path2 = QPainterPath()
        path2.moveTo(10.5, 5.2)
        path2.lineTo(17.2, 10.0)
        path2.lineTo(10.5, 14.8)
        path2.closeSubpath()
        p.drawPath(path2)

    elif kind == "prev":
        path1 = QPainterPath()
        path1.moveTo(16.0, 5.2)
        path1.lineTo(8.8, 10.0)
        path1.lineTo(16.0, 14.8)
        path1.closeSubpath()
        p.drawPath(path1)

        path2 = QPainterPath()
        path2.moveTo(9.5, 5.2)
        path2.lineTo(2.8, 10.0)
        path2.lineTo(9.5, 14.8)
        path2.closeSubpath()
        p.drawPath(path2)

    elif kind == "lyrics_bubble":
        bubble = QPainterPath()
        bubble.addRoundedRect(QRectF(3.0, 3.5, 14.0, 10.5), 3.0, 3.0)
        tail = QPainterPath()
        tail.moveTo(6.5, 14.0)
        tail.lineTo(5.2, 17.0)
        tail.lineTo(10.2, 14.0)
        tail.closeSubpath()
        p.drawPath(bubble)
        p.drawPath(tail)

        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Clear)
        p.drawEllipse(QRectF(6.5, 7.6, 2.2, 2.2))
        p.drawEllipse(QRectF(11.2, 7.6, 2.2, 2.2))
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)

    elif kind == "bell":
        bell = QPainterPath()
        bell.moveTo(10.0, 2.8)
        bell.quadTo(14.5, 3.2, 14.8, 8.2)
        bell.lineTo(15.8, 13.0)
        bell.lineTo(4.2, 13.0)
        bell.lineTo(5.2, 8.2)
        bell.quadTo(5.5, 3.2, 10.0, 2.8)
        bell.closeSubpath()
        p.drawPath(bell)
        p.drawEllipse(QRectF(8.0, 14.2, 4.0, 2.8))

    elif kind == "bolt":
        bolt = QPainterPath()
        bolt.moveTo(11.5, 2.5)
        bolt.lineTo(5.5, 11.0)
        bolt.lineTo(9.8, 11.0)
        bolt.lineTo(8.5, 17.5)
        bolt.lineTo(14.5, 9.0)
        bolt.lineTo(10.2, 9.0)
        bolt.closeSubpath()
        p.drawPath(bolt)

    elif kind == "bluetooth":
        pen = QPen(
            c, 1.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin
        )
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        bt = QPainterPath()
        bt.moveTo(6.5, 6.5)
        bt.lineTo(13.5, 13.5)
        bt.lineTo(10.0, 16.8)
        bt.lineTo(10.0, 3.2)
        bt.lineTo(13.5, 6.5)
        bt.lineTo(6.5, 13.5)
        p.drawPath(bt)

    elif kind == "usb":
        pen = QPen(c, 1.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        p.drawLine(10, 16, 10, 4)
        p.drawLine(7, 6, 10, 3)
        p.drawLine(13, 6, 10, 3)
        p.drawLine(10, 12, 6, 9)
        p.drawLine(10, 10, 14, 7)
        p.setBrush(QBrush(c))
        p.drawEllipse(QRectF(8.2, 14.5, 3.6, 3.6))

    elif kind == "wifi":
        pen = QPen(c, 1.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawArc(QRectF(3.0, 5.0, 14.0, 14.0), 45 * 16, 90 * 16)
        p.drawArc(QRectF(5.8, 8.0, 8.4, 8.4), 45 * 16, 90 * 16)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(c))
        p.drawEllipse(QRectF(8.7, 13.5, 2.6, 2.6))

    elif kind == "clock":
        # Ikon jam minimalis (lingkaran + jarum jam & menit)
        pen = QPen(QColor(color), 1.65)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)

        # Lingkaran jam
        p.drawEllipse(QRectF(2.2, 2.2, 11.6, 11.6))
        # Jarum jam & menit
        hands = QPainterPath()
        hands.moveTo(8.0, 4.6)
        hands.lineTo(8.0, 8.0)
        hands.lineTo(10.5, 9.5)
        p.drawPath(hands)

    elif kind == "timer":
        pen = QPen(c, 1.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawLine(8, 2, 12, 2)
        p.drawEllipse(QRectF(4.0, 4.5, 12.0, 12.0))
        p.drawLine(10, 7, 10, 10)
        p.drawLine(10, 10, 12, 12)

    elif kind == "snip":
        # Ikon kamera minimalis (bodi rounded + tonjolan viewfinder atas + lensa bulat)
        pen = QPen(QColor(color), 1.55)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)

        # Bodi kamera utama
        p.drawRoundedRect(QRectF(2.2, 5.2, 11.6, 8.2), 2.2, 2.2)
        # Tonjolan viewfinder di atas
        vf = QPainterPath()
        vf.moveTo(5.3, 5.2)
        vf.lineTo(6.2, 3.3)
        vf.lineTo(9.8, 3.3)
        vf.lineTo(10.7, 5.2)
        p.drawPath(vf)
        # Lensa di tengah
        p.drawEllipse(QRectF(5.9, 7.2, 4.2, 4.2))

    elif kind == "hide_up":
        # Ikon double chevron ke atas (simbol dock/sembunyikan ke tepi atas yang tegas)
        pen = QPen(QColor(color), 1.75)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)

        # Chevron atas
        p1 = QPainterPath()
        p1.moveTo(4.2, 7.2)
        p1.lineTo(8.0, 3.6)
        p1.lineTo(11.8, 7.2)
        p.drawPath(p1)

        # Chevron bawah
        p2 = QPainterPath()
        p2.moveTo(4.2, 11.8)
        p2.lineTo(8.0, 8.2)
        p2.lineTo(11.8, 11.8)
        p.drawPath(p2)
        
    elif kind == "shuffle":
        pen = QPen(QColor(color), 1.55)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)

        # Garis silang atas-ke-bawah & bawah-ke-atas
        p1 = QPainterPath()
        p1.moveTo(2.4, 4.8)
        p1.lineTo(5.6, 4.8)
        p1.lineTo(10.4, 11.2)
        p1.lineTo(13.4, 11.2)
        p.drawPath(p1)

        p2 = QPainterPath()
        p2.moveTo(2.4, 11.2)
        p2.lineTo(5.6, 11.2)
        p2.lineTo(10.4, 4.8)
        p2.lineTo(13.4, 4.8)
        p.drawPath(p2)

        # Ujung panah kanan atas & bawah
        a1 = QPainterPath()
        a1.moveTo(11.6, 3.2)
        a1.lineTo(13.6, 4.8)
        a1.lineTo(11.6, 6.4)
        p.drawPath(a1)

        a2 = QPainterPath()
        a2.moveTo(11.6, 9.6)
        a2.lineTo(13.6, 11.2)
        a2.lineTo(11.6, 12.8)
        p.drawPath(a2)

    p.end()
    return QIcon(px)


def create_file_format_icon(path: str, size: int = 38) -> QIcon:
    """Membuat ikon dokumen/folder modern dengan label ekstensi format file."""
    dpr = 2
    px = QPixmap(size * dpr, size * dpr)
    px.fill(Qt.GlobalColor.transparent)

    p = QPainter(px)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.scale(dpr, dpr)

    is_dir = os.path.isdir(path)
    ext = "DIR" if is_dir else os.path.splitext(path)[1].lstrip(".").upper()
    if not ext:
        ext = "FILE"
    if len(ext) > 4:
        ext = ext[:4]

    color_map = {
        "DIR": ("#f59e0b", "#d97706"),
        "PNG": ("#06b6d4", "#0284c7"),
        "JPG": ("#06b6d4", "#0284c7"),
        "JPEG": ("#06b6d4", "#0284c7"),
        "WEBP": ("#06b6d4", "#0284c7"),
        "SVG": ("#14b8a6", "#0d9488"),
        "DOC": ("#3b82f6", "#1d4ed8"),
        "DOCX": ("#3b82f6", "#1d4ed8"),
        "PDF": ("#ef4444", "#b91c1c"),
        "XLS": ("#10b981", "#047857"),
        "XLSX": ("#10b981", "#047857"),
        "CSV": ("#10b981", "#047857"),
        "PPT": ("#f97316", "#c2410c"),
        "PPTX": ("#f97316", "#c2410c"),
        "ZIP": ("#a855f7", "#7e22ce"),
        "RAR": ("#a855f7", "#7e22ce"),
        "7Z": ("#a855f7", "#7e22ce"),
        "MP3": ("#ec4899", "#be185d"),
        "FLAC": ("#ec4899", "#be185d"),
        "WAV": ("#ec4899", "#be185d"),
        "MP4": ("#8b5cf6", "#6d28d9"),
        "MKV": ("#8b5cf6", "#6d28d9"),
        "PY": ("#eab308", "#ca8a04"),
        "JS": ("#eab308", "#ca8a04"),
        "HTML": ("#f97316", "#ea580c"),
        "CSS": ("#38bdf8", "#0284c7"),
        "TXT": ("#94a3b8", "#64748b"),
    }
    c_top, c_bot = color_map.get(ext, ("#64748b", "#475569"))

    if is_dir:
        tab_path = QPainterPath()
        tab_path.addRoundedRect(QRectF(4, 7, 14, 9), 2.5, 2.5)
        p.fillPath(tab_path, QColor(c_bot))

        body_path = QPainterPath()
        body_path.addRoundedRect(QRectF(4, 10, 30, 21), 4.5, 4.5)
        grad = QLinearGradient(0, 10, 0, 31)
        grad.setColorAt(0.0, QColor(c_top))
        grad.setColorAt(1.0, QColor(c_bot))
        p.fillPath(body_path, QBrush(grad))

        p.setPen(QPen(QColor(255, 255, 255, 70), 0.8))
        p.drawPath(body_path)
    else:
        doc_path = QPainterPath()
        x, y, w, h, r, fold = 7.0, 3.0, 24.0, 32.0, 4.5, 7.0
        doc_path.moveTo(x + r, y)
        doc_path.lineTo(x + w - fold, y)
        doc_path.lineTo(x + w, y + fold)
        doc_path.lineTo(x + w, y + h - r)
        doc_path.quadTo(x + w, y + h, x + w - r, y + h)
        doc_path.lineTo(x + r, y + h)
        doc_path.quadTo(x, y + h, x, y + h - r)
        doc_path.lineTo(x, y + r)
        doc_path.quadTo(x, y, x + r, y)
        doc_path.closeSubpath()

        doc_grad = QLinearGradient(0, y, 0, y + h)
        doc_grad.setColorAt(0.0, QColor(48, 48, 56, 245))
        doc_grad.setColorAt(1.0, QColor(30, 30, 36, 250))
        p.fillPath(doc_path, QBrush(doc_grad))

        p.setPen(QPen(QColor(255, 255, 255, 55), 0.85))
        p.drawPath(doc_path)

        fold_path = QPainterPath()
        fold_path.moveTo(x + w - fold, y)
        fold_path.lineTo(x + w - fold, y + fold)
        fold_path.lineTo(x + w, y + fold)
        fold_path.closeSubpath()
        p.fillPath(fold_path, QColor(255, 255, 255, 45))

        badge_rect = QRectF(4.0, 19.0, 30.0, 12.5)
        badge_grad = QLinearGradient(0, 19, 0, 31.5)
        badge_grad.setColorAt(0.0, QColor(c_top))
        badge_grad.setColorAt(1.0, QColor(c_bot))

        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(badge_grad))
        p.drawRoundedRect(badge_rect, 3.5, 3.5)

        p.setPen(QColor("#ffffff"))
        font = QFont("Segoe UI Variable", 6, QFont.Weight.Bold)
        p.setFont(font)
        p.drawText(badge_rect, Qt.AlignmentFlag.AlignCenter, ext)

    p.end()
    return QIcon(px)


def format_short_filename(filename: str, max_chars: int = 11) -> str:
    """Menyingkat nama file menjadi 1 baris rapi: awal..ekstensi."""
    if len(filename) <= max_chars:
        return filename
    stem, ext = os.path.splitext(filename)
    if not ext:
        return filename[: max_chars - 2] + ".."
    keep_stem = max(3, max_chars - len(ext) - 2)
    return f"{stem[:keep_stem]}..{ext}"


def progress_bar_css(hex_color: str) -> str:
    return f"""
        QProgressBar {{
            background-color: rgba(255, 255, 255, 24);
            border-radius: 2px;
            border: none;
        }}
        QProgressBar::chunk {{
            background-color: {hex_color};
            border-radius: 2px;
        }}
    """


class MiniEqualizerWidget(QWidget):
    """4 batang equalizer halus ala Apple Music saat lagu diputar."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(18, 16)
        self.active = False
        self.phase = 0
        self.bars = [0.35, 0.75, 0.50, 0.85]
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._step)

    def set_playing(self, playing: bool):
        self.active = playing
        if playing:
            if not self.timer.isActive():
                self.timer.start(130)
        else:
            self.timer.stop()
            self.bars = [0.28, 0.42, 0.32, 0.25]
            self.update()

    def _step(self):
        self.phase = (self.phase + 1) % 8
        patterns = [
            [0.35, 0.85, 0.50, 0.70],
            [0.75, 0.45, 0.90, 0.40],
            [0.50, 0.95, 0.35, 0.80],
            [0.90, 0.55, 0.75, 0.45],
            [0.40, 0.70, 0.95, 0.60],
            [0.80, 0.35, 0.60, 0.90],
            [0.60, 0.85, 0.45, 0.55],
            [0.45, 0.60, 0.80, 0.95],
        ]
        self.bars = patterns[self.phase]
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        color = QColor("#38bdf8") if self.active else QColor(255, 255, 255, 110)
        p.setBrush(QBrush(color))
        p.setPen(Qt.PenStyle.NoPen)

        bar_w = 2.6
        gap = 2.0
        max_h = 13.0
        for i, ratio in enumerate(self.bars):
            h = max(3.0, max_h * ratio)
            x = 1.0 + i * (bar_w + gap)
            y = (self.height() - h) / 2.0
            p.drawRoundedRect(QRectF(x, y, bar_w, h), 1.3, 1.3)


class AnimatedTabBar(QFrame):
    """Tab bar bergaya Apple Segmented Control dengan indikator kapsul yang meluncur mulus."""
    tab_changed = pyqtSignal(int)

    def __init__(self, labels: list[str], parent=None):
        super().__init__(parent)
        self.setStyleSheet("""
            QFrame {
                background-color: rgba(255, 255, 255, 16);
                border: 1px solid rgba(255, 255, 255, 26);
                border-radius: 9px;
            }
        """)
        self.setFixedHeight(25)
        self.current_idx = 0
        self.buttons: list[QPushButton] = []

        self.indicator = QFrame(self)
        self.indicator.setStyleSheet("""
            QFrame {
                background-color: rgba(255, 255, 255, 44);
                border: 1px solid rgba(255, 255, 255, 70);
                border-radius: 7px;
            }
        """)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(2, 2, 2, 2)
        layout.setSpacing(2)

        for idx, text in enumerate(labels):
            btn = QPushButton(text)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setStyleSheet("""
                QPushButton {
                    background: transparent;
                    color: rgba(255, 255, 255, 165);
                    border: none;
                    font-size: 9.5px;
                    font-weight: 500;
                    padding: 1px 3px;
                }
                QPushButton:hover {
                    color: #ffffff;
                }
            """)
            btn.clicked.connect(lambda checked, i=idx: self.set_current_index(i, emit=True))
            layout.addWidget(btn, 1)
            self.buttons.append(btn)

        self.slide_anim = QPropertyAnimation(self.indicator, b"geometry", self)
        self.slide_anim.setDuration(200)
        self.slide_anim.setEasingCurve(QEasingCurve.Type.OutCubic)

    def set_current_index(self, idx: int, emit: bool = False, instant: bool = False):
        if idx < 0 or idx >= len(self.buttons):
            return
        self.current_idx = idx
        for i, btn in enumerate(self.buttons):
            if i == idx:
                btn.setStyleSheet("""
                    QPushButton {
                        background: transparent;
                        color: #ffffff;
                        border: none;
                        font-size: 9.5px;
                        font-weight: 700;
                        padding: 1px 3px;
                    }
                """)
            else:
                btn.setStyleSheet("""
                    QPushButton {
                        background: transparent;
                        color: rgba(255, 255, 255, 160);
                        border: none;
                        font-size: 9.5px;
                        font-weight: 500;
                        padding: 1px 3px;
                    }
                    QPushButton:hover { color: #ffffff; }
                """)

        target_geom = self.buttons[idx].geometry()
        if target_geom.width() > 0:
            self.slide_anim.stop()
            if instant:
                self.indicator.setGeometry(target_geom)
            else:
                self.slide_anim.setStartValue(self.indicator.geometry())
                self.slide_anim.setEndValue(target_geom)
                self.slide_anim.start()

        if emit:
            self.tab_changed.emit(idx)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.buttons:
            self.indicator.setGeometry(self.buttons[self.current_idx].geometry())
