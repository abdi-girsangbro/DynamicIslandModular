import asyncio
import datetime
import re
import threading
import requests
from PyQt6.QtCore import QObject, pyqtSignal
from PyQt6.QtGui import QColor, QImage

try:
    from winrt.windows.media.control import (
        GlobalSystemMediaTransportControlsSessionManager as MediaManager,
    )
    from winrt.windows.storage.streams import DataReader
    HAS_WINRT_MEDIA = True
except ImportError:
    HAS_WINRT_MEDIA = False


_NON_MUSIC_TITLES = {
    "instagram",
    "tiktok",
    "facebook",
    "x",
    "twitter",
    "threads",
    "whatsapp",
    "whatsapp web",
    "telegram",
    "telegram web",
    "reddit",
    "pinterest",
    "snapchat",
    "youtube shorts",
    "shorts",
    "reels",
}

_UNKNOWN_ARTISTS = {
    "",
    "unknown",
    "unknown artist",
    "artis tidak dikenal",
    "instagram",
    "tiktok",
    "facebook",
}

_DEDICATED_MUSIC_APPS = (
    "applemusic",
    "apple.music",
    "spotify",
    "tidal",
    "deezer",
    "amazonmusic",
    "youtubemusic",
    "foobar2000",
    "musicbee",
    "aimp",
    "vlc",
)


class MediaWorker(QObject):
    """Worker untuk WinRT Media Session, Album Art, Seek, & LRCLIB Synced Lyrics."""
    media_updated = pyqtSignal(str, str, bool, bool)
    thumbnail_updated = pyqtSignal(bytes)
    lyrics_updated = pyqtSignal(list)
    timeline_synced = pyqtSignal(float, float, float, bool)
    source_updated = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        self.last_track = ""
        self.last_track_had_duration = False
        self.last_thumb_bytes = b""
        self.has_valid_thumb = False
        self.thumb_retry_ticks = 0
        self.lyrics_req_id = 0
        self.art_req_id = 0
        self.art_cache: dict[str, bytes] = {}
        self.lyrics_cache: dict[str, list] = {}

        # Snapshot sesi musik terakhir agar tidak hilang saat tab Instagram/sosmed menimpa SMTC browser
        self.active_music_snapshot: dict | None = None

        self.loop = asyncio.new_event_loop()
        threading.Thread(target=self._run_loop, daemon=True).start()

    def _run_loop(self):
        asyncio.set_event_loop(self.loop)
        self.loop.run_forever()

    def poll_media(self):
        if HAS_WINRT_MEDIA:
            asyncio.run_coroutine_threadsafe(self._fetch_media(), self.loop)

    def send_command(self, cmd: str):
        if HAS_WINRT_MEDIA:
            asyncio.run_coroutine_threadsafe(self._control_media(cmd), self.loop)

    def seek_to(self, target_seconds: float):
        if HAS_WINRT_MEDIA:
            asyncio.run_coroutine_threadsafe(self._seek_media(target_seconds), self.loop)

    @staticmethod
    def _is_valid_music_session(
        app_id: str,
        raw_title: str,
        raw_artist: str,
        duration_sec: float,
    ) -> bool:
        """Menyaring tab media sosial/video pendek sambil tetap meloloskan musik di latar belakang."""
        t_low = raw_title.strip().lower()
        a_low = raw_artist.strip().lower()

        if not t_low:
            return False

        # Blokir tab media sosial eksplisit (Instagram, TikTok, Reels, Shorts, dll.)
        if t_low in _NON_MUSIC_TITLES:
            return False
        if any(
            t_low.startswith(prefix + " ") or t_low.endswith(" - " + prefix)
            for prefix in ("instagram", "tiktok")
        ):
            return False

        # Aplikasi pemutar musik khusus selalu diizinkan
        if any(k in app_id for k in _DEDICATED_MUSIC_APPS):
            return True

        # Video sangat pendek (< 35 detik) di browser dengan artis kosong dianggap klip/shorts
        if a_low in _UNKNOWN_ARTISTS and 0.0 < duration_sec < 35.0:
            return False

        return True

    async def _pick_music_session(self, sessions):
        """Memilih sesi pemutar musik yang sah di antara seluruh sesi SMTC Windows."""
        if not sessions:
            return None, None, set()

        current = sessions.get_current_session()
        all_sessions = []
        try:
            all_sessions = list(sessions.get_sessions())
        except Exception:
            if current:
                all_sessions = [current]

        if not all_sessions:
            return None, None, set()

        ordered = []
        if current:
            ordered.append(current)
        for s in all_sessions:
            if s not in ordered:
                ordered.append(s)

        active_app_ids = set()
        valid_candidates = []
        for sess in ordered:
            try:
                app_id = (getattr(sess, "source_app_user_model_id", "") or "").lower()
                if app_id:
                    active_app_ids.add(app_id)
                info = await sess.try_get_media_properties_async()
                if not info:
                    continue
                raw_title = (info.title or "").strip()
                raw_artist = (info.artist or "").strip()
                timeline = sess.get_timeline_properties()
                dur = max(0.0, timeline.end_time.total_seconds() - timeline.start_time.total_seconds())

                if not self._is_valid_music_session(app_id, raw_title, raw_artist, dur):
                    continue

                playback = sess.get_playback_info()
                is_playing = playback.playback_status.value == 4
                is_dedicated = any(k in app_id for k in _DEDICATED_MUSIC_APPS)
                is_current = (sess == current)

                prio = (100 if is_playing else 0) + (30 if is_dedicated else 0) + (10 if is_current else 0)
                valid_candidates.append((prio, sess, info))
            except Exception:
                continue

        if not valid_candidates:
            return None, None, active_app_ids

        valid_candidates.sort(key=lambda x: x[0], reverse=True)
        _, best_sess, best_info = valid_candidates[0]
        return best_sess, best_info, active_app_ids

    async def _find_target_session(self, sessions):
        """Ambil sesi musik aktif, atau fallback ke sesi browser terakhir jika sedang ketimpa tab lain."""
        target, _, _ = await self._pick_music_session(sessions)
        if target:
            return target
        if self.active_music_snapshot:
            snap_app = self.active_music_snapshot.get("app_id", "")
            try:
                for s in list(sessions.get_sessions()):
                    if (getattr(s, "source_app_user_model_id", "") or "").lower() == snap_app:
                        return s
            except Exception:
                pass
        return None

    async def _seek_media(self, target_seconds: float):
        try:
            sessions = await MediaManager.request_async()
            target = await self._find_target_session(sessions)
            if not target:
                return
            ticks = int(max(0.0, target_seconds) * 10_000_000)
            await target.try_change_playback_position_async(ticks)
            if self.active_music_snapshot:
                self.active_music_snapshot["base_pos"] = target_seconds
                self.active_music_snapshot["sync_ts"] = datetime.datetime.now(datetime.timezone.utc).timestamp()
        except Exception:
            pass

    async def _control_media(self, cmd: str):
        try:
            sessions = await MediaManager.request_async()
            target = await self._find_target_session(sessions)
            if not target:
                return
            if cmd == "play_pause":
                await target.try_toggle_play_pause_async()
                if self.active_music_snapshot:
                    now_ts = datetime.datetime.now(datetime.timezone.utc).timestamp()
                    was_playing = self.active_music_snapshot["is_playing"]
                    if was_playing:
                        elapsed = max(0.0, now_ts - self.active_music_snapshot["sync_ts"])
                        self.active_music_snapshot["base_pos"] += elapsed
                    self.active_music_snapshot["sync_ts"] = now_ts
                    self.active_music_snapshot["is_playing"] = not was_playing
            elif cmd == "next":
                await target.try_skip_next_async()
            elif cmd == "prev":
                await target.try_skip_previous_async()
        except Exception:
            pass

    @staticmethod
    def _is_browser_app_icon(raw_bytes: bytes) -> bool:
        """Deteksi ikon aplikasi browser (mis. logo singa oranye Brave dengan sudut transparan)."""
        if not raw_bytes:
            return True
        img = QImage()
        if not img.loadFromData(raw_bytes):
            return True
        w, h = img.width(), img.height()
        if w <= 96 or h <= 96:
            return True

        if img.hasAlphaChannel():
            corners = [
                QColor.fromRgba(img.pixel(2, 2)).alpha(),
                QColor.fromRgba(img.pixel(w - 3, 2)).alpha(),
                QColor.fromRgba(img.pixel(2, h - 3)).alpha(),
                QColor.fromRgba(img.pixel(w - 3, h - 3)).alpha(),
            ]
            if all(a < 30 for a in corners):
                return True

        brave_orange_hits = 0
        for sy in (0.35, 0.5, 0.65):
            for sx in (0.35, 0.5, 0.65):
                c = QColor.fromRgba(img.pixel(int(w * sx), int(h * sy)))
                if c.red() >= 215 and 55 <= c.green() <= 135 and c.blue() <= 50:
                    brave_orange_hits += 1
        if brave_orange_hits >= 5:
            return True

        return False

    @classmethod
    def _extract_clean_track_info(cls, raw_title: str, raw_artist: str) -> tuple[str, str]:
        """Menyeragamkan judul & artis dari berbagai platform (YouTube, YT Music, Spotify, Apple Music)."""
        title = raw_title.strip()
        artist = raw_artist.strip()

        artist = re.sub(r"\s*-\s*Topic$", "", artist, flags=re.IGNORECASE).strip()
        artist = re.sub(r"(?:VEVO|Official)$", "", artist, flags=re.IGNORECASE).strip()

        if " - " in title:
            parts = [p.strip() for p in title.split(" - ", 1)]
            left_norm = cls._normalize_text(parts[0])
            artist_norm = cls._normalize_text(artist)
            if (artist_norm and (left_norm in artist_norm or artist_norm in left_norm)) or artist.lower() in _UNKNOWN_ARTISTS:
                if artist.lower() in _UNKNOWN_ARTISTS:
                    artist = parts[0]
                title = parts[1]

        clean_title = cls._clean_metadata(title) or title
        clean_artist = cls._clean_metadata(artist) or artist

        if " - " in clean_artist:
            a_parts = [p.strip() for p in clean_artist.split(" - ", 1)]
            if cls._normalize_text(a_parts[0]) == cls._normalize_text(clean_title):
                clean_artist = a_parts[1]
            else:
                clean_artist = a_parts[0]

        return clean_title.strip(), clean_artist.strip()

    def _clear_media_state(self):
        self.active_music_snapshot = None
        if self.last_track != "":
            self.last_track = ""
            self.last_track_had_duration = False
            self.last_thumb_bytes = b""
            self.has_valid_thumb = False
            self.lyrics_req_id += 1
            self.art_req_id += 1
            self.thumbnail_updated.emit(b"")
        self.source_updated.emit("")
        self.media_updated.emit("", "", False, False)
        self.lyrics_updated.emit([])
        self.timeline_synced.emit(
            0.0, 0.0, datetime.datetime.now(datetime.timezone.utc).timestamp(), False
        )

    async def _fetch_media(self):
        try:
            sessions = await MediaManager.request_async()
            current, info, active_app_ids = await self._pick_music_session(sessions)

            # Jika SMTC browser tertimpa sementara oleh tab Instagram/video pendek,
            # pertahankan tampilan lagu & timeline terakhir selama proses browsernya masih ada!
            if not current or not info:
                if self.active_music_snapshot:
                    snap_app = self.active_music_snapshot.get("app_id", "")
                    if snap_app and snap_app in active_app_ids:
                        snap = self.active_music_snapshot
                        self.source_updated.emit(snap_app)
                        self.timeline_synced.emit(
                            snap["base_pos"],
                            snap["duration_sec"],
                            snap["sync_ts"],
                            snap["is_playing"],
                        )
                        self.media_updated.emit(
                            snap["title"],
                            snap["artist"],
                            snap["is_playing"],
                            True,
                        )
                        return

                self._clear_media_state()
                return

            app_id = (getattr(current, "source_app_user_model_id", "") or "").lower()
            self.source_updated.emit(app_id)

            playback = current.get_playback_info()
            timeline = current.get_timeline_properties()

            raw_title = (info.title or "").strip()
            raw_artist = (info.artist or "").strip()
            album = (getattr(info, "album_title", "") or "").strip()
            is_playing = playback.playback_status.value == 4

            if not raw_title:
                self._clear_media_state()
                return

            clean_title, clean_artist = self._extract_clean_track_info(raw_title, raw_artist)

            base_pos = timeline.position.total_seconds()
            end_pos = timeline.end_time.total_seconds()
            start_pos = timeline.start_time.total_seconds()
            duration_sec = max(0.0, end_pos - start_pos)

            last_updated = timeline.last_updated_time
            now_utc = datetime.datetime.now(datetime.timezone.utc)

            if last_updated and last_updated.year > 2000:
                sync_ts = last_updated.timestamp()
                if abs(now_utc.timestamp() - sync_ts) > max(duration_sec + 10.0, 600.0):
                    sync_ts = now_utc.timestamp()
            else:
                sync_ts = now_utc.timestamp()

            # Simpan snapshot lagu valid terakhir
            self.active_music_snapshot = {
                "app_id": app_id,
                "title": clean_title,
                "artist": clean_artist,
                "base_pos": base_pos,
                "duration_sec": duration_sec,
                "sync_ts": sync_ts,
                "is_playing": is_playing,
            }

            self.timeline_synced.emit(base_pos, duration_sec, sync_ts, is_playing)
            self.media_updated.emit(clean_title, clean_artist, is_playing, True)

            norm_key = f"{self._normalize_text(clean_title)}|{self._normalize_text(clean_artist)}"
            is_new_track = norm_key != self.last_track
            duration_just_arrived = (
                not is_new_track
                and not self.last_track_had_duration
                and duration_sec > 5.0
                and norm_key not in self.lyrics_cache
            )

            if is_new_track:
                self.last_track = norm_key
                self.last_track_had_duration = duration_sec > 5.0
                self.last_thumb_bytes = b""
                self.has_valid_thumb = False
                self.thumb_retry_ticks = 8
                self.lyrics_req_id += 1
                self.art_req_id += 1
                req_id = self.lyrics_req_id
                art_id = self.art_req_id

                if norm_key in self.lyrics_cache:
                    self.lyrics_updated.emit(self.lyrics_cache[norm_key])
                else:
                    self.lyrics_updated.emit([])
                    threading.Thread(
                        target=self._fetch_lyrics,
                        args=(clean_title, clean_artist, album, duration_sec, norm_key, req_id),
                        daemon=True,
                    ).start()

                if norm_key in self.art_cache:
                    self.has_valid_thumb = True
                    self.thumbnail_updated.emit(self.art_cache[norm_key])
                else:
                    self.thumbnail_updated.emit(b"")
                    got_smtc_art = await self._fetch_thumbnail(info, norm_key)
                    if not got_smtc_art:
                        threading.Thread(
                            target=self._fetch_online_artwork,
                            args=(clean_title, clean_artist, album, norm_key, art_id),
                            daemon=True,
                        ).start()

            elif duration_just_arrived:
                self.last_track_had_duration = True
                self.lyrics_req_id += 1
                req_id = self.lyrics_req_id
                threading.Thread(
                    target=self._fetch_lyrics,
                    args=(clean_title, clean_artist, album, duration_sec, norm_key, req_id),
                    daemon=True,
                ).start()

            if not is_new_track and not self.has_valid_thumb and self.thumb_retry_ticks > 0:
                self.thumb_retry_ticks -= 1
                await self._fetch_thumbnail(info, norm_key)

        except Exception:
            pass

    async def _fetch_thumbnail(self, info, track_key: str) -> bool:
        try:
            thumb_ref = info.thumbnail
            if not thumb_ref:
                return False
            stream = await thumb_ref.open_read_async()
            size = int(stream.size)
            if size <= 0 or size > 5_000_000:
                return False
            reader = DataReader(stream.get_input_stream_at(0))
            await reader.load_async(size)
            buf = bytearray(size)
            reader.read_bytes(buf)
            raw = bytes(buf)

            if raw == self.last_thumb_bytes:
                return self.has_valid_thumb
            self.last_thumb_bytes = raw

            if self._is_browser_app_icon(raw):
                return False

            self.has_valid_thumb = True
            self.art_cache[track_key] = raw
            self.thumbnail_updated.emit(raw)
            return True
        except Exception:
            return False

    def _fetch_online_artwork(self, title: str, artist: str, album: str, track_key: str, art_id: int):
        clean_title = self._clean_metadata(title) or title.strip()
        clean_artist = self._clean_metadata(artist) or artist.strip()
        primary_artist = re.split(r"[,&/xX×]", clean_artist)[0].strip()

        queries = []
        if clean_title and primary_artist:
            queries.append(f"{clean_title} {primary_artist}")
        if clean_title and album:
            queries.append(f"{clean_title} {self._clean_metadata(album)}")
        if clean_title:
            queries.append(clean_title)

        for q in queries:
            if art_id != self.art_req_id or self.has_valid_thumb:
                return
            try:
                res = requests.get(
                    "https://itunes.apple.com/search",
                    params={"term": q, "entity": "song", "limit": 3},
                    timeout=5,
                )
                if res.status_code == 200:
                    results = res.json().get("results", [])
                    for item in results:
                        art_url = item.get("artworkUrl100", "")
                        if art_url:
                            hd_url = art_url.replace("100x100bb", "300x300bb")
                            img_res = requests.get(hd_url, timeout=5)
                            if img_res.status_code == 200 and img_res.content:
                                if art_id == self.art_req_id and not self.has_valid_thumb:
                                    self.has_valid_thumb = True
                                    self.art_cache[track_key] = img_res.content
                                    self.thumbnail_updated.emit(img_res.content)
                                return
            except Exception:
                continue

        for q in queries[:2]:
            if art_id != self.art_req_id or self.has_valid_thumb:
                return
            try:
                res = requests.get(
                    "https://api.deezer.com/search",
                    params={"q": q, "limit": 3},
                    timeout=5,
                )
                if res.status_code == 200:
                    data = res.json().get("data", [])
                    for item in data:
                        alb = item.get("album", {})
                        cover_url = alb.get("cover_medium") or alb.get("cover_big")
                        if cover_url:
                            img_res = requests.get(cover_url, timeout=5)
                            if img_res.status_code == 200 and img_res.content:
                                if art_id == self.art_req_id and not self.has_valid_thumb:
                                    self.has_valid_thumb = True
                                    self.art_cache[track_key] = img_res.content
                                    self.thumbnail_updated.emit(img_res.content)
                                return
            except Exception:
                continue

    @staticmethod
    def _clean_metadata(text: str) -> str:
        text = re.sub(r"[\(\[].*?[\)\]]", "", text)
        text = re.sub(
            r"\s*-\s*(Remaster.*|Acoustic.*|Live.*|Radio Edit.*|Official.*|Lyrics.*|Audio.*|Video.*|Version.*|MV|HD|4K|Slowed.*|Reverb.*)$",
            "",
            text,
            flags=re.IGNORECASE,
        )
        text = re.split(r"\b(?:feat\.?|ft\.?|with|prod\.?)\b", text, flags=re.IGNORECASE)[0]
        return re.sub(r"\s+", " ", text).strip()

    @staticmethod
    def _normalize_text(text: str) -> str:
        return re.sub(r"[^a-z0-9\s]", "", text.lower()).strip()

    @staticmethod
    def _token_overlap_ratio(a: str, b: str) -> float:
        ta = set(a.split())
        tb = set(b.split())
        if not ta or not tb:
            return 0.0
        return len(ta & tb) / max(len(ta), len(tb))

    @classmethod
    def _artists_match(cls, user_artist_raw: str, item_artist_raw: str) -> tuple[bool, bool]:
        """Memvalidasi kecocokan artis pada level nama utuh."""
        u_clean = cls._clean_metadata(user_artist_raw)
        i_clean = cls._clean_metadata(item_artist_raw)
        u_norm = cls._normalize_text(u_clean)
        i_norm = cls._normalize_text(i_clean)

        if not u_norm or not i_norm:
            return False, False

        if u_norm == i_norm:
            return True, True

        u_parts = [cls._normalize_text(p) for p in re.split(r"[,&/xX×]", u_clean) if cls._normalize_text(p)]
        i_parts = [cls._normalize_text(p) for p in re.split(r"[,&/xX×]", i_clean) if cls._normalize_text(p)]

        if set(u_parts) & set(i_parts):
            return False, True

        for up in u_parts:
            if len(up) < 4:
                continue
            for ip in i_parts:
                if len(ip) < 4:
                    continue
                if re.search(rf"\b{re.escape(up)}\b", ip) or re.search(rf"\b{re.escape(ip)}\b", up):
                    return False, True

        if cls._token_overlap_ratio(u_norm, i_norm) >= 0.75:
            return False, True

        return False, False

    def _score_lrclib_item(
        self,
        item: dict,
        norm_title: str,
        raw_artist: str,
        duration_sec: float,
    ) -> int:
        """Menilai kecocokan record JSON dari LRCLIB (/api/get dan /api/search)."""
        if item.get("instrumental") is True:
            return -1

        synced = item.get("syncedLyrics")
        if not synced or not isinstance(synced, str):
            return -1

        item_title = self._normalize_text(self._clean_metadata(item.get("trackName", "")))
        item_artist_raw = item.get("artistName", "")
        item_dur = float(item.get("duration") or 0.0)

        if not item_title or not norm_title:
            return -1

        title_exact = item_title == norm_title
        title_overlap = self._token_overlap_ratio(norm_title, item_title)
        if not title_exact and title_overlap < 0.80:
            return -1

        artist_exact, artist_member_match = self._artists_match(raw_artist, item_artist_raw)
        if not (artist_exact or artist_member_match):
            return -1

        dur_diff = abs(item_dur - duration_sec) if (duration_sec > 5 and item_dur > 5) else 0.0
        max_allowed_diff = 18.0 if (title_exact and (artist_exact or artist_member_match)) else 8.0
        if duration_sec > 5 and item_dur > 5 and dur_diff > max_allowed_diff:
            return -1

        score = 0
        if title_exact:
            score += 65
        else:
            score += int(42 * title_overlap)

        if artist_exact:
            score += 60
        elif artist_member_match:
            score += 48

        if duration_sec > 5 and item_dur > 5:
            if dur_diff <= 2.0:
                score += 40
            elif dur_diff <= 5.0:
                score += 28
            elif dur_diff <= 10.0:
                score += 18
            else:
                score += 8

        return score

    def _fetch_lyrics(self, title: str, artist: str, album: str, duration_sec: float, norm_key: str, req_id: int):
        headers = {"User-Agent": "DynamicIslandWidget v1.0 (https://github.com/abdigirsang/dynamic-island)"}
        clean_title = self._clean_metadata(title) or title.strip()
        clean_artist = self._clean_metadata(artist) or artist.strip()
        primary_raw = re.split(r"[,&/xX×]", clean_artist)[0].strip()
        norm_title = self._normalize_text(clean_title)

        if not clean_title or not primary_raw:
            self.lyrics_updated.emit([])
            return

        # 1. GET /api/get (Exact match +-2 detik sesuai dokumentasi LRCLIB)
        try:
            params = {
                "track_name": clean_title,
                "artist_name": primary_raw,
            }
            if album:
                params["album_name"] = self._clean_metadata(album) or album
            if 1 <= int(round(duration_sec)) <= 3600:
                params["duration"] = int(round(duration_sec))

            res = requests.get(
                "https://lrclib.net/api/get",
                params=params,
                headers=headers,
                timeout=5,
            )
            if req_id != self.lyrics_req_id:
                return
            if res.status_code == 200:
                data = res.json()
                sc = self._score_lrclib_item(data, norm_title, clean_artist, duration_sec)
                if sc >= 100:
                    parsed = self._parse_lrc(data["syncedLyrics"])
                    if parsed and req_id == self.lyrics_req_id:
                        self.lyrics_cache[norm_key] = parsed
                        self.lyrics_updated.emit(parsed)
                        return
        except Exception:
            pass

        # 2. GET /api/search menggunakan parameter terstruktur
        candidates = []
        search_queries = [
            {"track_name": clean_title, "artist_name": primary_raw},
        ]
        if clean_artist.lower() != primary_raw.lower():
            search_queries.insert(0, {"track_name": clean_title, "artist_name": clean_artist})

        for q_params in search_queries:
            if req_id != self.lyrics_req_id:
                return
            try:
                s_res = requests.get(
                    "https://lrclib.net/api/search",
                    params=q_params,
                    headers=headers,
                    timeout=5,
                )
                if s_res.status_code == 200:
                    items = s_res.json()
                    if isinstance(items, list):
                        for item in items:
                            sc = self._score_lrclib_item(item, norm_title, clean_artist, duration_sec)
                            if sc >= 100:
                                candidates.append((sc, item["syncedLyrics"]))
                if candidates:
                    break
            except Exception:
                continue

        if req_id != self.lyrics_req_id:
            return

        if candidates:
            candidates.sort(key=lambda x: x[0], reverse=True)
            parsed = self._parse_lrc(candidates[0][1])
            if parsed:
                self.lyrics_cache[norm_key] = parsed
                self.lyrics_updated.emit(parsed)
                return

        self.lyrics_updated.emit([])

    @staticmethod
    def _parse_lrc(lrc_text: str):
        lines = []
        pattern = re.compile(r"\[(\d+):(\d+(?:\.\d+)?)\](.*)")
        for line in lrc_text.splitlines():
            match = pattern.match(line)
            if match:
                mins = int(match.group(1))
                secs = float(match.group(2))
                text = match.group(3).strip()
                if text:
                    lines.append((mins * 60 + secs, text))
        lines.sort(key=lambda x: x[0])
        return lines