import os
import re
import shutil
import sqlite3
import subprocess
import tempfile
import threading
import time
import xml.etree.ElementTree as ET
from PyQt6.QtCore import QObject, pyqtSignal

try:
    import psutil
    HAS_PSUTIL = True
except ImportError:
    HAS_PSUTIL = False


class DeviceAndNotifWatcher(QObject):
    """Worker pemantau Charger, Wi-Fi, Bluetooth, USB, Windows Toast, & Screenshot."""
    pill_alert = pyqtSignal(str, str, str, str)
    screenshot_captured = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        self.last_plugged = None
        self.last_bt_devices = None
        self.last_usb_devices = None
        self.last_net_state = None
        self.last_toast_id = None
        self.screenshot_dir = self._detect_screenshot_dir()
        self.known_shots = self._scan_screenshots()
        threading.Thread(target=self._watch_loop, daemon=True).start()

    @staticmethod
    def _detect_screenshot_dir() -> str:
        user_profile = os.environ.get("USERPROFILE", "")
        candidates = [
            os.path.join(user_profile, "Pictures", "Screenshots"),
            os.path.join(user_profile, "OneDrive", "Pictures", "Screenshots"),
        ]
        for c in candidates:
            if os.path.isdir(c):
                return c
        return candidates[0]

    def _scan_screenshots(self) -> set[str]:
        if not os.path.isdir(self.screenshot_dir):
            return set()
        try:
            return {
                os.path.join(self.screenshot_dir, fn)
                for fn in os.listdir(self.screenshot_dir)
                if fn.lower().endswith((".png", ".jpg", ".jpeg"))
            }
        except Exception:
            return set()

    def _watch_loop(self):
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)

        try:
            if HAS_PSUTIL:
                batt = psutil.sensors_battery()
                if batt is not None:
                    self.last_plugged = bool(batt.power_plugged)
        except Exception:
            pass

        self.last_net_state = self._get_network_info(creationflags)
        self.last_bt_devices = self._get_connected_bt(creationflags)
        self.last_usb_devices = self._get_usb_devices(creationflags)
        self.last_toast_id = self._get_latest_windows_toast(return_only_id=True)

        while True:
            try:
                shots_now = self._scan_screenshots()
                new_shots = shots_now - self.known_shots
                if new_shots:
                    latest_shot = max(new_shots, key=lambda p: os.path.getmtime(p) if os.path.exists(p) else 0)
                    if os.path.exists(latest_shot) and os.path.getsize(latest_shot) > 0:
                        self.screenshot_captured.emit(latest_shot)
                        self.pill_alert.emit("toast", "snip", "Screenshot masuk ke Drop Shelf", "#38bdf8")
                self.known_shots = shots_now

                if HAS_PSUTIL:
                    try:
                        batt = psutil.sensors_battery()
                        if batt is not None:
                            plugged = bool(batt.power_plugged)
                            if self.last_plugged is not None and plugged != self.last_plugged:
                                pct = int(batt.percent)
                                if plugged:
                                    self.pill_alert.emit(
                                        "charger", "bolt", f"Charger Terhubung ({pct}%)", "#34d399"
                                    )
                                else:
                                    self.pill_alert.emit(
                                        "charger", "bolt", f"Charger Dilepas ({pct}%)", "#fbbf24"
                                    )
                            self.last_plugged = plugged
                    except Exception:
                        pass

                net_now = self._get_network_info(creationflags)
                if net_now is not None:
                    if self.last_net_state is not None and net_now != self.last_net_state:
                        up_now, name_now = net_now
                        up_prev, name_prev = self.last_net_state
                        if up_now:
                            label = f"Terhubung: {name_now}" if name_now else "Jaringan Tersambung"
                            self.pill_alert.emit("network", "wifi", label, "#38bdf8")
                        elif up_prev:
                            label = f"Terputus: {name_prev}" if name_prev else "Jaringan Terputus"
                            self.pill_alert.emit("network", "wifi", label, "#f87171")
                    self.last_net_state = net_now

                bt_now = self._get_connected_bt(creationflags)
                if bt_now is not None:
                    if self.last_bt_devices is not None:
                        added_bt = bt_now - self.last_bt_devices
                        removed_bt = self.last_bt_devices - bt_now
                        for dev in added_bt:
                            self.pill_alert.emit("devices", "bluetooth", f"Bluetooth: {dev}", "#60a5fa")
                        for dev in removed_bt:
                            self.pill_alert.emit("devices", "bluetooth", f"Terputus: {dev}", "#94a3b8")
                    self.last_bt_devices = bt_now

                usb_now = self._get_usb_devices(creationflags)
                if usb_now is not None:
                    if self.last_usb_devices is not None:
                        added_usb = usb_now - self.last_usb_devices
                        removed_usb = self.last_usb_devices - usb_now
                        for dev in added_usb:
                            self.pill_alert.emit("devices", "usb", f"Perangkat: {dev}", "#c084fc")
                        for dev in removed_usb:
                            self.pill_alert.emit("devices", "usb", f"Dilepas: {dev}", "#94a3b8")
                    self.last_usb_devices = usb_now

                toast_info = self._get_latest_windows_toast(return_only_id=False)
                if toast_info:
                    tid, label = toast_info
                    if self.last_toast_id is None:
                        self.last_toast_id = tid
                    elif tid != self.last_toast_id:
                        self.last_toast_id = tid
                        self.pill_alert.emit("toast", "bell", label, "#38bdf8")
            except Exception:
                pass

            time.sleep(1.5)

    @staticmethod
    def _clean_network_name(raw_name: str) -> str:
        cleaned = raw_name.strip()
        if not cleaned:
            return ""
        cleaned = re.sub(r"^(.+?)\s+\d{1,4}$", r"\1", cleaned).strip()
        return cleaned

    @staticmethod
    def _get_network_info(creationflags: int) -> tuple[bool, str] | None:
        is_up = False
        if HAS_PSUTIL:
            try:
                stats = psutil.net_if_stats()
                for name, st in stats.items():
                    if st.isup and not name.lower().startswith(
                        ("loopback", "vethernet", "bluetooth", "isatap", "teredo")
                    ):
                        is_up = True
                        break
            except Exception:
                pass

        try:
            out = subprocess.check_output(
                ["netsh", "wlan", "show", "interfaces"],
                creationflags=creationflags,
                stderr=subprocess.DEVNULL,
                timeout=2,
                text=True,
                errors="ignore",
            )
            ssid_name = ""
            profile_name = ""
            for line in out.splitlines():
                line_s = line.strip()
                if re.match(r"^SSID\s*:", line_s, re.IGNORECASE) and not re.match(
                    r"^BSSID\s*:", line_s, re.IGNORECASE
                ):
                    ssid_name = line_s.split(":", 1)[1].strip()
                elif re.match(r"^(Profile|Profil)\s*:", line_s, re.IGNORECASE):
                    profile_name = line_s.split(":", 1)[1].strip()

            chosen_wifi = ssid_name or profile_name
            if chosen_wifi:
                return (True, DeviceAndNotifWatcher._clean_network_name(chosen_wifi))
        except Exception:
            pass

        if not is_up:
            return (False, "")

        try:
            cmd = (
                "Get-NetConnectionProfile -ErrorAction SilentlyContinue | "
                "Where-Object { $_.IPv4Connectivity -ne 'Disconnected' -or $_.IPv6Connectivity -ne 'Disconnected' } | "
                "Select-Object -First 1 -ExpandProperty Name"
            )
            prof = subprocess.check_output(
                ["powershell", "-NoProfile", "-Command", cmd],
                creationflags=creationflags,
                stderr=subprocess.DEVNULL,
                timeout=3,
                text=True,
            ).strip()
            return (True, DeviceAndNotifWatcher._clean_network_name(prof))
        except Exception:
            return (True, "")

    @staticmethod
    def _get_connected_bt(creationflags: int) -> set | None:
        try:
            cmd = (
                r"$out = @(); "
                r"$devs = Get-PnpDevice -Class Bluetooth -ErrorAction SilentlyContinue; "
                r"foreach ($d in $devs) { "
                r"  if ($d.InstanceId -match '^(BTHENUM|BTHLE)\\DEV_') { "
                r"    $p = Get-PnpDeviceProperty -InstanceId $d.InstanceId -KeyName '{83DA6326-97A6-4088-9453-A1923F573B29} 15' -ErrorAction SilentlyContinue; "
                r"    if ($p -and $p.Data -eq $true) { $out += $d.FriendlyName } "
                r"  } "
                r"}; "
                r"$out | Select-Object -Unique"
            )
            out = subprocess.check_output(
                ["powershell", "-NoProfile", "-Command", cmd],
                creationflags=creationflags,
                stderr=subprocess.DEVNULL,
                timeout=6,
                text=True,
            )
            devices = set()
            ignore_re = re.compile(
                r"^(BT SPEAKER|Bluetooth Device|Headset|Headphones|Adapter|Enumerator|RFCOMM|Transport|Protocol|Service)$",
                re.IGNORECASE,
            )
            for line in out.splitlines():
                name = line.strip()
                if not name:
                    continue
                name = re.sub(
                    r"\s+(Stereo|Hands-Free.*|Avrcp.*|Audio|LE)$", "", name, flags=re.IGNORECASE
                ).strip()
                if name and not ignore_re.match(name):
                    devices.add(name)
            return devices
        except Exception:
            return None

    @staticmethod
    def _get_usb_devices(creationflags: int) -> set | None:
        try:
            cmd = (
                r"Get-PnpDevice -PresentOnly -ErrorAction SilentlyContinue | "
                r"Where-Object { $_.InstanceId -match '^USB\\VID_' -and $_.FriendlyName -notmatch 'Root Hub|Composite|Host Controller' } | "
                r"Select-Object -ExpandProperty FriendlyName"
            )
            out = subprocess.check_output(
                ["powershell", "-NoProfile", "-Command", cmd],
                creationflags=creationflags,
                stderr=subprocess.DEVNULL,
                timeout=4,
                text=True,
            )
            return {line.strip() for line in out.splitlines() if line.strip()}
        except Exception:
            return None

    @staticmethod
    def _get_latest_windows_toast(return_only_id: bool = False):
        db_path = os.path.join(
            os.environ.get("LOCALAPPDATA", ""),
            "Microsoft",
            "Windows",
            "Notifications",
            "wpndatabase.db",
        )
        if not os.path.exists(db_path):
            return None

        tmp_dir = tempfile.mkdtemp(prefix="di_notif_")
        tmp_db = os.path.join(tmp_dir, "wpn.db")
        try:
            shutil.copy2(db_path, tmp_db)
            for ext in ("-wal", "-shm"):
                if os.path.exists(db_path + ext):
                    shutil.copy2(db_path + ext, tmp_db + ext)

            conn = sqlite3.connect(tmp_db)
            cur = conn.cursor()
            cur.execute(
                """
                SELECT n.Id, h.PrimaryId, n.Payload
                FROM Notification n
                LEFT JOIN NotificationHandler h ON n.HandlerId = h.RecordId
                WHERE n.Type = 'toast'
                ORDER BY n.Id DESC LIMIT 1
                """
            )
            row = cur.fetchone()
            conn.close()
            if not row:
                return None

            nid, primary_id, payload = row
            if return_only_id:
                return nid

            app_label = "Notifikasi Baru"
            if primary_id:
                clean_app = str(primary_id).split("!")[-1].split(".")[-1]
                clean_app = re.sub(r"([a-z])([A-Z])", r"\1 \2", clean_app).strip()
                if clean_app and len(clean_app) <= 24:
                    app_label = f"Notifikasi • {clean_app}"

            if payload:
                try:
                    xml_str = (
                        payload.decode("utf-8", errors="ignore")
                        if isinstance(payload, bytes)
                        else str(payload)
                    )
                    root = ET.fromstring(xml_str)
                    texts = [
                        t.text.strip()
                        for t in root.iter("text")
                        if t.text and t.text.strip()
                    ]
                    if texts:
                        snippet = texts[0]
                        app_label = (
                            f"{app_label.replace('Notifikasi • ', '')}: {snippet}"
                            if "Notifikasi • " in app_label
                            else snippet
                        )
                except Exception:
                    pass

            return (nid, app_label)
        except Exception:
            return None
        finally:
            shutil.rmtree(tmp_dir, ignore_errors=True)
