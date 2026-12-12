import subprocess
import threading
import time
from PyQt6.QtCore import QObject, pyqtSignal

try:
    import psutil
    HAS_PSUTIL = True
except ImportError:
    HAS_PSUTIL = False


class SystemWorker(QObject):
    """Worker untuk memantau CPU, RAM, GPU, Top RAM Process, dan Jaringan."""
    stats_updated = pyqtSignal(dict)

    def __init__(self):
        super().__init__()
        self.last_net = psutil.net_io_counters() if HAS_PSUTIL else None
        self.last_time = time.time()
        self.gpu_pct = 0.0
        self.gpu_name = "GPU"
        self.top_ram_app = ("—", 0.0)
        if HAS_PSUTIL:
            psutil.cpu_percent(interval=None)
        threading.Thread(target=self._gpu_and_proc_loop, daemon=True).start()

    def _gpu_and_proc_loop(self):
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
        try:
            out_name = subprocess.check_output(
                [
                    "powershell",
                    "-NoProfile",
                    "-Command",
                    "(Get-CimInstance Win32_VideoController | Select-Object -First 1 -ExpandProperty Name)",
                ],
                creationflags=creationflags,
                timeout=4,
                text=True,
            ).strip()
            if out_name:
                short_gpu = (
                    out_name.replace("Intel(R) ", "")
                    .replace("NVIDIA ", "")
                    .replace("AMD ", "")
                    .replace(" Graphics", "")
                    .strip()
                )
                self.gpu_name = short_gpu[:14] if short_gpu else "GPU"
        except Exception:
            pass

        while True:
            val = self._read_gpu_usage(creationflags)
            if val is not None:
                self.gpu_pct = max(0.0, min(100.0, val))
            if HAS_PSUTIL:
                self.top_ram_app = self._find_top_ram_process()
            time.sleep(2.5)

    @staticmethod
    def _find_top_ram_process() -> tuple[str, float]:
        best_name = "—"
        best_bytes = 0
        try:
            agg: dict[str, int] = {}
            for p in psutil.process_iter(["name", "memory_info"]):
                try:
                    name = p.info["name"]
                    mem = p.info["memory_info"]
                    if name and mem and name.lower() not in ("system idle process", "system", "registry"):
                        agg[name] = agg.get(name, 0) + mem.rss
                except Exception:
                    continue
            if agg:
                best_name, best_bytes = max(agg.items(), key=lambda kv: kv[1])
        except Exception:
            pass
        return (best_name, best_bytes / (1024**3))

    @staticmethod
    def _read_gpu_usage(creationflags: int) -> float | None:
        try:
            out = subprocess.check_output(
                ["nvidia-smi", "--query-gpu=utilization.gpu", "--format=csv,noheader,nounits"],
                creationflags=creationflags,
                stderr=subprocess.DEVNULL,
                timeout=1.5,
                text=True,
            ).strip()
            if out:
                return float(out.splitlines()[0].strip())
        except Exception:
            pass

        try:
            cmd = (
                r"(Get-Counter '\GPU Engine(*engtype_3D)\Utilization Percentage' "
                r"-ErrorAction SilentlyContinue).CounterSamples | "
                r"Measure-Object -Property CookedValue -Sum | Select-Object -ExpandProperty Sum"
            )
            out = subprocess.check_output(
                ["powershell", "-NoProfile", "-Command", cmd],
                creationflags=creationflags,
                stderr=subprocess.DEVNULL,
                timeout=2.5,
                text=True,
            ).strip()
            if out:
                return float(out.replace(",", "."))
        except Exception:
            pass
        return None

    def poll_stats(self):
        if not HAS_PSUTIL:
            self.stats_updated.emit({"available": False})
            return
        try:
            cpu = psutil.cpu_percent(interval=None)
            mem = psutil.virtual_memory()
            ram_pct = mem.percent
            ram_used = mem.used / (1024**3)
            ram_total = mem.total / (1024**3)

            now = time.time()
            dt = max(0.1, now - self.last_time)
            net = psutil.net_io_counters()
            down_bps = (net.bytes_recv - self.last_net.bytes_recv) / dt
            up_bps = (net.bytes_sent - self.last_net.bytes_sent) / dt
            self.last_net = net
            self.last_time = now

            batt = psutil.sensors_battery()
            batt_pct = int(batt.percent) if batt else -1
            batt_plug = bool(batt.power_plugged) if batt else False

            self.stats_updated.emit({
                "available": True,
                "cpu": cpu,
                "ram_pct": ram_pct,
                "ram_used": ram_used,
                "ram_total": ram_total,
                "gpu_pct": self.gpu_pct,
                "gpu_name": self.gpu_name,
                "top_ram": self.top_ram_app,
                "down_bps": down_bps,
                "up_bps": up_bps,
                "batt_pct": batt_pct,
                "batt_plug": batt_plug,
            })
        except Exception:
            pass
