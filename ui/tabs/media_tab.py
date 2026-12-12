import json
import os
import re
import sys
import threading
import urllib.parse
import urllib.request

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from PyQt6.QtCore import QEasingCurve, QParallelAnimationGroup, QPropertyAnimation, QSize, Qt, pyqtSignal
from PyQt6.QtGui import QImage, QPixmap
from PyQt6.QtWidgets import (
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QSlider,
    QVBoxLayout,
    QWidget,
)
from core.ui_helpers import create_default_album_art, create_vector_icon, make_rounded_pixmap


class MediaTab(QWidget):
    """Tab 0: Split Media Player (Album Art, Kontrol, Seekbar, & Panel Lirik Sinkron)."""
    command_requested = pyqtSignal(str)
    seek_requested = pyqtSignal(float)
    expanded_lyrics_toggled = pyqtSignal(bool)
    _fallback_art_ready = pyqtSignal(str, bytes)

    def __init__(self, show_expanded_lyrics: bool = True, parent=None):
        super().__init__(parent)
        self.show_expanded_lyrics = show_expanded_lyrics
        self.is_seeking_slider = False
        self.art_size = 58
        self.default_art_px = create_default_album_art(self.art_size, 12.0)

        self._current_track_key = ""
        self._has_valid_art = False
        self._art_cache: dict[str, bytes] = {}
        self._fetching_keys: set[str] = set()
        self._last_lyrics = ("", "—", "")

        self.icon_prev = create_vector_icon("prev", "#ffffff", 21)
        self.icon_next = create_vector_icon("next", "#ffffff", 21)
        self.icon_play = create_vector_icon("play", "#ffffff", 24)
        self.icon_pause = create_vector_icon("pause", "#ffffff", 24)
        self.icon_lyric_on = create_vector_icon("lyrics_bubble", "#ffffff", 20)
        self.icon_lyric_off = create_vector_icon("lyrics_bubble", "#64748b", 20)

        self._fallback_art_ready.connect(self._apply_fallback_art)
        self._setup_ui()

    def _setup_ui(self):
        self.m_split = QHBoxLayout(self)
        self.m_split.setContentsMargins(2, 2, 2, 2)
        self.m_split.setSpacing(0)

        # --- KOLOM KIRI ---
        self.media_left_widget = QWidget()
        left_col = QVBoxLayout(self.media_left_widget)
        left_col.setContentsMargins(0, 0, 10, 0)
        left_col.setSpacing(8)

        art_info_row = QHBoxLayout()
        art_info_row.setSpacing(11)

        self.lbl_album_art = QLabel()
        self.lbl_album_art.setFixedSize(self.art_size, self.art_size)
        self.lbl_album_art.setPixmap(self.default_art_px)
        self.lbl_album_art.setAlignment(Qt.AlignmentFlag.AlignCenter)

        meta_col = QVBoxLayout()
        meta_col.setSpacing(2)
        meta_col.setAlignment(Qt.AlignmentFlag.AlignVCenter)

        self.lbl_song_title = QLabel("Tidak ada musik")
        self.lbl_song_title.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.lbl_song_title.setStyleSheet("color: #ffffff; font-size: 13px; font-weight: 700;")

        self.lbl_artist = QLabel("Putar lagu favoritmu")
        self.lbl_artist.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.lbl_artist.setStyleSheet("color: rgba(255, 255, 255, 155); font-size: 11px;")

        meta_col.addWidget(self.lbl_song_title)
        meta_col.addWidget(self.lbl_artist)

        art_info_row.addWidget(self.lbl_album_art, 0, Qt.AlignmentFlag.AlignVCenter)
        art_info_row.addLayout(meta_col, 1)

        # Seekbar
        seek_row = QHBoxLayout()
        seek_row.setSpacing(7)

        self.lbl_time_cur = QLabel("00:00")
        self.lbl_time_cur.setStyleSheet("color: rgba(255, 255, 255, 210); font-size: 10.5px; font-weight: 600;")

        self.sld_seek = QSlider(Qt.Orientation.Horizontal)
        self.sld_seek.setRange(0, 1000)
        self.sld_seek.setValue(0)
        self.sld_seek.setFixedHeight(16)
        self.sld_seek.setCursor(Qt.CursorShape.PointingHandCursor)
        self.sld_seek.setStyleSheet("""
            QSlider::groove:horizontal {
                height: 4px;
                background: rgba(255, 255, 255, 48);
                border-radius: 2px;
            }
            QSlider::handle:horizontal {
                background: #ffffff;
                width: 10px;
                height: 10px;
                margin: -3px 0;
                border-radius: 5px;
            }
            QSlider::sub-page:horizontal {
                background: #ffffff;
                border-radius: 2px;
            }
        """)
        self.sld_seek.sliderPressed.connect(self._on_seek_pressed)
        self.sld_seek.sliderReleased.connect(self._on_seek_released)

        self.lbl_time_rem = QLabel("-00:00")
        self.lbl_time_rem.setStyleSheet("color: rgba(255, 255, 255, 210); font-size: 10.5px; font-weight: 600;")

        seek_row.addWidget(self.lbl_time_cur)
        seek_row.addWidget(self.sld_seek, 1)
        seek_row.addWidget(self.lbl_time_rem)

        # Kontrol Playback + Tombol Bubble Lirik
        ctrl_row = QHBoxLayout()
        ctrl_row.setSpacing(10)
        ctrl_row.setContentsMargins(2, 0, 2, 0)

        ctrl_btn_css = """
            QPushButton {
                background-color: transparent;
                border: none;
                border-radius: 17px;
            }
            QPushButton:hover {
                background-color: rgba(255, 255, 255, 26);
            }
        """

        self.btn_toggle_lyric = QPushButton()
        self.btn_toggle_lyric.setFixedSize(34, 34)
        self.btn_toggle_lyric.setIcon(
            self.icon_lyric_on if self.show_expanded_lyrics else self.icon_lyric_off
        )
        self.btn_toggle_lyric.setIconSize(QSize(20, 20))
        self.btn_toggle_lyric.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_toggle_lyric.setToolTip("Panel Lirik di sebelah lagu: ON/OFF")
        self.btn_toggle_lyric.setStyleSheet(ctrl_btn_css)
        self.btn_toggle_lyric.clicked.connect(self._toggle_lyrics_panel)

        btn_prev = QPushButton()
        btn_prev.setFixedSize(34, 34)
        btn_prev.setIcon(self.icon_prev)
        btn_prev.setIconSize(QSize(21, 21))
        btn_prev.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_prev.setStyleSheet(ctrl_btn_css)
        btn_prev.clicked.connect(lambda: self.command_requested.emit("prev"))

        self.btn_play = QPushButton()
        self.btn_play.setFixedSize(38, 36)
        self.btn_play.setIcon(self.icon_play)
        self.btn_play.setIconSize(QSize(24, 24))
        self.btn_play.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_play.setStyleSheet(ctrl_btn_css)
        self.btn_play.clicked.connect(lambda: self.command_requested.emit("play_pause"))

        btn_next = QPushButton()
        btn_next.setFixedSize(34, 34)
        btn_next.setIcon(self.icon_next)
        btn_next.setIconSize(QSize(21, 21))
        btn_next.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_next.setStyleSheet(ctrl_btn_css)
        btn_next.clicked.connect(lambda: self.command_requested.emit("next"))

        left_balance = QWidget()
        left_balance.setFixedSize(34, 34)
        left_balance.setStyleSheet("background: transparent;")

        ctrl_row.addWidget(left_balance)
        ctrl_row.addStretch(1)
        ctrl_row.addWidget(btn_prev)
        ctrl_row.addWidget(self.btn_play)
        ctrl_row.addWidget(btn_next)
        ctrl_row.addStretch(1)
        ctrl_row.addWidget(self.btn_toggle_lyric)

        left_col.addLayout(art_info_row)
        left_col.addLayout(seek_row)
        left_col.addLayout(ctrl_row)

        # --- CONTAINER KANAN: PANEL LIRIK SINKRON ---
        self.lyrics_right_container = QWidget()
        self.lyrics_right_container.setStyleSheet("background: transparent;")
        self.lyrics_panel_target_w = 192

        right_wrap = QHBoxLayout(self.lyrics_right_container)
        right_wrap.setContentsMargins(0, 6, 0, 6)
        right_wrap.setSpacing(12)

        self.v_div = QWidget()
        self.v_div.setFixedWidth(1)
        self.v_div.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)
        self.v_div.setStyleSheet("background-color: rgba(255, 255, 255, 36);")

        right_col = QVBoxLayout()
        right_col.setContentsMargins(2, 0, 2, 0)
        right_col.setSpacing(6)
        right_col.setAlignment(Qt.AlignmentFlag.AlignVCenter)

        self.lbl_lyric_prev = QLabel("")
        self.lbl_lyric_prev.setWordWrap(True)
        self.lbl_lyric_prev.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.lbl_lyric_prev.setStyleSheet("color: rgba(255, 255, 255, 115); font-size: 11.5px; font-weight: 600;")

        self.lbl_lyric_curr = QLabel("—")
        self.lbl_lyric_curr.setWordWrap(True)
        self.lbl_lyric_curr.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.lbl_lyric_curr.setStyleSheet("color: #ffffff; font-size: 13.5px; font-weight: 700;")

        self.lbl_lyric_next = QLabel("")
        self.lbl_lyric_next.setWordWrap(True)
        self.lbl_lyric_next.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.lbl_lyric_next.setStyleSheet("color: rgba(255, 255, 255, 115); font-size: 11.5px; font-weight: 600;")

        right_col.addStretch(1)
        right_col.addWidget(self.lbl_lyric_prev)
        right_col.addWidget(self.lbl_lyric_curr)
        right_col.addWidget(self.lbl_lyric_next)
        right_col.addStretch(1)

        right_wrap.addWidget(self.v_div)
        right_wrap.addLayout(right_col, 1)

        self.lyrics_panel_anim_group = QParallelAnimationGroup(self)
        self.lyrics_width_anim = QPropertyAnimation(self.lyrics_right_container, b"maximumWidth", self)
        self.lyrics_width_anim.setDuration(270)
        self.lyrics_width_anim.setEasingCurve(QEasingCurve.Type.OutCubic)

        self.lyrics_panel_anim_group.addAnimation(self.lyrics_width_anim)
        self.lyrics_panel_anim_group.finished.connect(self._on_lyrics_panel_anim_finished)

        if self.show_expanded_lyrics:
            self.lyrics_right_container.setFixedWidth(self.lyrics_panel_target_w)
            self.lyrics_right_container.setVisible(True)
        else:
            self.lyrics_right_container.setFixedWidth(0)
            self.lyrics_right_container.setVisible(False)

        self.m_split.addWidget(self.media_left_widget, 1)
        self.m_split.addWidget(self.lyrics_right_container, 0)

    def _sync_split_width(self):
        """Pastikan rasio 50:50 dan garis tengah langsung aktif tanpa delay saat melebar."""
        total_w = self.width() if self.width() > 300 else 388
        half_w = max(185, (total_w - 4) // 2)
        self.lyrics_panel_target_w = half_w

        if self.show_expanded_lyrics and self.lyrics_panel_anim_group.state() != QParallelAnimationGroup.State.Running:
            self.lyrics_right_container.setGraphicsEffect(None)
            self.lyrics_right_container.setVisible(True)
            self.lyrics_right_container.setFixedWidth(half_w)
            self.v_div.setVisible(True)
            self.m_split.activate()

    def showEvent(self, event):
        super().showEvent(event)
        self._sync_split_width()
        p, c, n = self._last_lyrics
        self.lbl_lyric_prev.setText(p)
        self.lbl_lyric_curr.setText(c)
        self.lbl_lyric_next.setText(n)
        self.lyrics_right_container.updateGeometry()
        self.update()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._sync_split_width()

    def _on_seek_pressed(self):
        self.is_seeking_slider = True

    def _on_seek_released(self):
        self.is_seeking_slider = False
        self.seek_requested.emit(self.sld_seek.value() / 1000.0)

    def _toggle_lyrics_panel(self):
        self.show_expanded_lyrics = not self.show_expanded_lyrics
        self.btn_toggle_lyric.setIcon(
            self.icon_lyric_on if self.show_expanded_lyrics else self.icon_lyric_off
        )
        self.lyrics_panel_anim_group.stop()
        self.lyrics_right_container.setMinimumWidth(0)
        self.lyrics_right_container.setMaximumWidth(16777215)

        eff = QGraphicsOpacityEffect(self.lyrics_right_container)
        self.lyrics_right_container.setGraphicsEffect(eff)
        fade_anim = QPropertyAnimation(eff, b"opacity", self)
        fade_anim.setDuration(240)
        fade_anim.setEasingCurve(QEasingCurve.Type.OutQuad)

        while self.lyrics_panel_anim_group.animationCount() > 1:
            self.lyrics_panel_anim_group.takeAnimation(1)
        self.lyrics_panel_anim_group.addAnimation(fade_anim)

        if self.show_expanded_lyrics:
            self._sync_split_width()
            self.lyrics_right_container.setMinimumWidth(0)
            self.lyrics_right_container.setMaximumWidth(16777215)
            self.lyrics_right_container.setVisible(True)
            self.lyrics_width_anim.setStartValue(0)
            self.lyrics_width_anim.setEndValue(self.lyrics_panel_target_w)
            fade_anim.setStartValue(0.0)
            fade_anim.setEndValue(1.0)
        else:
            self.lyrics_width_anim.setStartValue(self.lyrics_right_container.width())
            self.lyrics_width_anim.setEndValue(0)
            fade_anim.setStartValue(1.0)
            fade_anim.setEndValue(0.0)

        self.lyrics_panel_anim_group.start()
        self.expanded_lyrics_toggled.emit(self.show_expanded_lyrics)

    def _on_lyrics_panel_anim_finished(self):
        self.lyrics_right_container.setGraphicsEffect(None)
        if self.show_expanded_lyrics:
            self.lyrics_right_container.setFixedWidth(self.lyrics_panel_target_w)
            self.v_div.setVisible(True)
        else:
            self.lyrics_right_container.setVisible(False)
            self.lyrics_right_container.setFixedWidth(0)

    def _is_likely_browser_icon(self, img: QImage) -> bool:
        return img.width() <= 96 or img.height() <= 96

    def update_thumbnail(self, raw_bytes: bytes):
        if not raw_bytes:
            if not self._has_valid_art:
                self.lbl_album_art.setPixmap(self.default_art_px)
            return

        img = QImage()
        if img.loadFromData(raw_bytes):
            if self._is_likely_browser_icon(img):
                return

            self._has_valid_art = True
            if self._current_track_key:
                self._art_cache[self._current_track_key] = raw_bytes
            px = QPixmap.fromImage(img)
            self.lbl_album_art.setPixmap(make_rounded_pixmap(px, self.art_size, 12.0))
        elif not self._has_valid_art:
            self.lbl_album_art.setPixmap(self.default_art_px)

    def _fetch_fallback_artwork(self, track_key: str, title: str, artist: str):
        if not title or track_key in self._fetching_keys:
            return
        self._fetching_keys.add(track_key)

        def _worker():
            try:
                clean_title = re.sub(r"\(.*?\)|\[.*?\]", "", title).strip()
                clean_artist = artist.split(",")[0].split("&")[0].strip() if artist else ""
                query = f"{clean_title} {clean_artist}".strip()
                url = (
                    "https://itunes.apple.com/search?term="
                    + urllib.parse.quote(query)
                    + "&entity=song&limit=1"
                )
                req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
                with urllib.request.urlopen(req, timeout=4) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                    results = data.get("results", [])
                    if results:
                        art_url = results[0].get("artworkUrl100", "").replace("100x100bb", "300x300bb")
                        if art_url:
                            with urllib.request.urlopen(art_url, timeout=4) as img_resp:
                                img_bytes = img_resp.read()
                                if img_bytes:
                                    self._fallback_art_ready.emit(track_key, img_bytes)
            except Exception:
                pass
            finally:
                self._fetching_keys.discard(track_key)

        threading.Thread(target=_worker, daemon=True).start()

    def _apply_fallback_art(self, track_key: str, img_bytes: bytes):
        self._art_cache[track_key] = img_bytes
        if track_key == self._current_track_key and not self._has_valid_art:
            img = QImage()
            if img.loadFromData(img_bytes):
                self._has_valid_art = True
                px = QPixmap.fromImage(img)
                self.lbl_album_art.setPixmap(make_rounded_pixmap(px, self.art_size, 12.0))

    def update_title_layout(self, title: str):
        max_len = 20 if self.show_expanded_lyrics else 40
        display = title if len(title) <= max_len else title[: max_len - 2] + "…"
        self.lbl_song_title.setText(display)
        self.lbl_song_title.setToolTip(title)

    def update_media_info(self, title: str, artist: str, is_playing: bool, has_session: bool):
        if has_session:
            track_key = f"{title.strip().lower()}|{artist.strip().lower()}"
            if track_key != self._current_track_key:
                self._current_track_key = track_key
                self._has_valid_art = False
                if track_key in self._art_cache:
                    self.update_thumbnail(self._art_cache[track_key])
                else:
                    self.lbl_album_art.setPixmap(self.default_art_px)
                    self._fetch_fallback_artwork(track_key, title, artist)

            self.update_title_layout(title)
            max_art_len = 24 if self.show_expanded_lyrics else 44
            short_artist = artist if len(artist) <= max_art_len else artist[: max_art_len - 2] + "…"
            self.lbl_artist.setText(short_artist or "Unknown Artist")
            self.lbl_artist.setToolTip(artist)
        else:
            self._current_track_key = ""
            self._has_valid_art = False
            self.lbl_album_art.setPixmap(self.default_art_px)
            self.update_title_layout("Tidak ada musik")
            self.lbl_artist.setText("Putar lagu favoritmu")
            self.set_lyrics_lines("", "—", "")
            self.sld_seek.setValue(0)
            self.lbl_time_cur.setText("00:00")
            self.lbl_time_rem.setText("-00:00")

        self.btn_play.setIcon(self.icon_pause if is_playing else self.icon_play)

    def set_lyrics_lines(self, prev_txt: str, curr_txt: str, next_txt: str):
        self._last_lyrics = (prev_txt, curr_txt, next_txt)
        self.lbl_lyric_prev.setText(prev_txt)
        self.lbl_lyric_curr.setText(curr_txt)
        self.lbl_lyric_next.setText(next_txt)

    def update_seekbar(self, cur_text: str, rem_text: str, slider_val: int):
        if not self.is_seeking_slider:
            self.lbl_time_cur.setText(cur_text)
            self.lbl_time_rem.setText(rem_text)
            self.sld_seek.setValue(slider_val)