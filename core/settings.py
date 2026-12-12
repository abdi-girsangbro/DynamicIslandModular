import ctypes
import json
import os
import sys

try:
    import psutil
    HAS_PSUTIL = True
except ImportError:
    HAS_PSUTIL = False

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SETTINGS_PATH = os.path.join(ROOT_DIR, "island_settings.json")

DEFAULT_SETTINGS = {
    "position": "center",          # "left", "center", "right"
    "opacity": 95,                 # 70 - 100 (%)
    "idle_mode": "empty",          # "empty" (kapsul kosong) atau "clock" (jam permanen)
    "auto_hide_edge": False,       # Sembunyi ke tepi atas jadi garis kecil saat idle
    "alert_toast": True,
    "alert_charger": True,
    "alert_network": True,
    "alert_devices": True,
    "peek_duration": 4,            # 2 - 8 detik
    "auto_collapse": True,
    "autostart_windows": False,
    "show_lyrics": True,           # Kontrol lirik di floating awal (pill) dari Settings
    "show_expanded_lyrics": True,  # Kontrol panel lirik di sebelah lagu (tombol bubble)
    "lyric_offset_sec": 0.0,       # 0.0 (Off), 0.3, 0.6, 1.0
}


def load_settings() -> dict:
    data = dict(DEFAULT_SETTINGS)
    try:
        if os.path.exists(SETTINGS_PATH):
            with open(SETTINGS_PATH, "r", encoding="utf-8") as f:
                loaded = json.load(f)
                if isinstance(loaded, dict):
                    data.update(loaded)
    except Exception:
        pass
    return data


def save_settings(data: dict):
    try:
        with open(SETTINGS_PATH, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
    except Exception:
        pass


def set_windows_autostart(enable: bool) -> bool:
    """Mengatur autostart di Windows Startup folder (tanpa butuh admin)."""
    try:
        startup_dir = os.path.join(
            os.environ.get("APPDATA", ""),
            "Microsoft",
            "Windows",
            "Start Menu",
            "Programs",
            "Startup",
        )
        bat_path = os.path.join(startup_dir, "DynamicIslandPy.bat")
        if enable:
            main_script = os.path.join(ROOT_DIR, "main.py")
            py_exe = sys.executable
            if py_exe.lower().endswith("python.exe"):
                pyw = py_exe[:-10] + "pythonw.exe"
                if os.path.exists(pyw):
                    py_exe = pyw
            with open(bat_path, "w", encoding="utf-8") as f:
                f.write(f'@echo off\ncd /d "{ROOT_DIR}"\nstart "" "{py_exe}" "{main_script}"\n')
        else:
            if os.path.exists(bat_path):
                os.remove(bat_path)
        return True
    except Exception:
        return False


def trim_windows_working_sets() -> int:
    """Membersihkan working set RAM proses user secara aman menggunakan Windows API."""
    if not HAS_PSUTIL:
        return 0
    cleaned = 0
    try:
        psapi = ctypes.windll.psapi
        kernel32 = ctypes.windll.kernel32
        PROCESS_SET_QUOTA = 0x0100
        PROCESS_QUERY_INFORMATION = 0x0400
        my_pid = os.getpid()
        for proc in psutil.process_iter(["pid"]):
            pid = proc.info["pid"]
            if pid <= 4 or pid == my_pid:
                continue
            handle = kernel32.OpenProcess(PROCESS_SET_QUOTA | PROCESS_QUERY_INFORMATION, False, pid)
            if handle:
                if psapi.EmptyWorkingSet(handle):
                    cleaned += 1
                kernel32.CloseHandle(handle)
    except Exception:
        pass
    return cleaned
