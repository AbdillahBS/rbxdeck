import atexit
import ctypes
from ctypes import wintypes
from datetime import datetime
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import threading
import time
from typing import Callable, Dict, List, Optional, Tuple
import winreg

import psutil

from audio_sessions import AudioMuteKeeper


# Win32 Job Object CPU Rate Control (untuk Batas CPU % nyata per proses Roblox)
class JOBOBJECT_CPU_RATE_CONTROL_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("ControlFlags", wintypes.DWORD),
        ("CpuRate", wintypes.DWORD),
    ]


JobObjectCpuRateControlInformation = 15
JOB_OBJECT_CPU_RATE_CONTROL_ENABLE = 0x1
JOB_OBJECT_CPU_RATE_CONTROL_HARD_CAP = 0x4


class SystemOptimizer:
    """Mengelola Profil FPS, Mode Ultimate, Batas CPU JobObject, Mute Audio, Pagefile & Pendingin."""

    # Sejak allowlist FFlag Roblox (29 Sept 2025), FFlag FPS (DFIntTaskSchedulerTargetFps), bayangan,
    # PostFx & tekstur OTA DITOLAK client ("Denied local configuration" di log Roblox). Batas FPS kini
    # lewat setelan resmi "Maximum Frame Rate" (FramerateCap di GlobalBasicSettings_13.xml) dan
    # grafik lewat FFlag yang masih diizinkan. Grafik hanya pernah DITURUNKAN (level 1 / tekstur 0),
    # jadi profil hemat tidak mungkin lebih berat dari setelan grafik pengguna sendiri.
    _LOW_GFX = {
        "DFIntDebugFRMQualityLevelOverride": 1,
        "DFFlagTextureQualityOverrideEnabled": True,
        "DFIntTextureQualityOverride": 0,
    }
    FPS_PROFILES = {
        "standar": {"label": "Biasa (60 FPS)", "fps": 60, "fflags": {}},
        "ringan": {"label": "Ringan (30 FPS)", "fps": 30, "fflags": dict(_LOW_GFX)},
        "hemat": {"label": "Hemat (15 FPS)", "fps": 15, "fflags": dict(_LOW_GFX)},
        "kentang": {"label": "Super Kentang (8 FPS)", "fps": 8, "fflags": dict(_LOW_GFX)},
        "ultimate": {"label": "Mode Ultimate (10 FPS + Grafik Level 1 + Bisukan Total)", "fps": 10, "fflags": dict(_LOW_GFX)},
    }
    # (Batas CPU 35%, Bisukan) per profil; berlaku langsung ke Roblox yang sedang jalan
    PROFILE_RUNTIME = {
        "standar": (False, False),
        "ringan": (False, False),
        "hemat": (True, False),
        "kentang": (True, True),
        "ultimate": (True, True),
    }
    STATE_FILE = "rbxdeck_hemat.json"
    NORMAL_FPS = 60

    def __init__(self, launcher):
        self.launcher = launcher
        # Launcher memanggil ini sebelum membuka akun: Akun Utama dibuka dengan FPS normal
        launcher.pre_launch_hook = self.prepare_launch_flags
        self._psapi = ctypes.WinDLL("psapi", use_last_error=True)
        self._kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        self._user32 = ctypes.WinDLL("user32", use_last_error=True)
        self._shell32 = ctypes.WinDLL("shell32", use_last_error=True)

        self._psapi.EmptyWorkingSet.argtypes = [wintypes.HANDLE]
        self._psapi.EmptyWorkingSet.restype = wintypes.BOOL
        self._kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        self._kernel32.OpenProcess.restype = wintypes.HANDLE
        self._kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        self._kernel32.CreateJobObjectW.argtypes = [wintypes.LPVOID, wintypes.LPCWSTR]
        self._kernel32.CreateJobObjectW.restype = wintypes.HANDLE
        self._kernel32.SetInformationJobObject.argtypes = [
            wintypes.HANDLE,
            ctypes.c_int,
            wintypes.LPVOID,
            wintypes.DWORD,
        ]
        self._kernel32.SetInformationJobObject.restype = wintypes.BOOL
        self._kernel32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
        self._kernel32.AssignProcessToJobObject.restype = wintypes.BOOL

        self._auto_trim_thread: Optional[threading.Thread] = None
        self._stop_trim_event = threading.Event()
        self.auto_trim_active = False
        self.auto_trim_threshold = 80  # % RAM laptop terpakai; di bawah ini RAM Roblox tidak diganggu
        self._last_auto_trim = 0.0
        self.auto_junk_enabled = True  # dibaca Jaga AFK (hapus sampah otomatis tiap 30 menit)
        self._junk_stats_cache = (0.0, None)

        # State CPU Rate Cap (JobObject) & Cooling
        self._pid_jobs: Dict[int, int] = {}  # 1 Job per proses Roblox
        self.cap_exempt_pids: set = set()  # PID yang dibebaskan manual (tombol Normal)
        self._cap_lock = threading.RLock()
        self.cpu_cap_active = False
        self.cpu_cap_percent = 35
        self.cooling_active = False
        self.cooling_percent = 80
        self.ultimate_active = False
        self.active_profile_name = "BIASA"
        self.active_fps_key: Optional[str] = None  # profil FPS yang ditulis ke ClientAppSettings.json
        self.last_trim_summary = "Siap"
        self.session_profile: Optional[str] = None  # profil yang dipilih di sesi RbxDeck ini
        self.core_reserve_active = False
        self._core_limited: set = set()

        # Bisukan Total lewat Volume Mixer Windows (langsung berlaku, Akun Utama tetap bersuara)
        self.audio = AudioMuteKeeper(
            roblox_pids=lambda: [p.pid for p in self.get_roblox_processes()],
            is_exempt=self.is_pid_cap_exempt,
        )
        self.audio.start()

        self._load_profile_state()
        self._detect_cooling()
        atexit.register(self.restore_all_on_exit)

    def _load_profile_state(self):
        """Profil FPS/grafik diingat antar sesi (Akun Utama tetap dibebaskan setelah RbxDeck dibuka ulang)."""
        key = self._read_json(Path(self.STATE_FILE)).get("profile")
        if key not in self.FPS_PROFILES:
            # Peninggalan versi lama: profil dulu dikenali dari FFlag FPS di ClientAppSettings.json
            key = None
            try:
                settings_file = self._settings_file()
                fps = self._read_json(settings_file).get("DFIntTaskSchedulerTargetFps") if settings_file else None
                key = {60: "standar", 30: "ringan", 15: "hemat", 8: "kentang", 10: "ultimate"}.get(fps)
            except Exception:
                key = None
        if key:
            self.active_fps_key = key
            self.active_profile_name = key.upper()

    def _save_profile_state(self):
        self._update_state(profile=self.active_fps_key)

    def _update_state(self, **values):
        """Simpan ke rbxdeck_hemat.json tanpa menghapus isian lain (profil, pilihan bersih otomatis)."""
        data = self._read_json(Path(self.STATE_FILE))
        data.update(values)
        try:
            with open(self.STATE_FILE, "w", encoding="utf-8") as f:
                json.dump(data, f)
        except OSError:
            pass

    def cleanup_prefs(self) -> dict:
        """Pilihan Bersihkan RAM & Hapus Sampah otomatis (bawaan: nyala), diingat antar sesi."""
        data = self._read_json(Path(self.STATE_FILE))
        return {"auto_trim": bool(data.get("auto_trim", True)), "auto_junk": bool(data.get("auto_junk", True))}

    def save_cleanup_prefs(self, **values):
        values = {k: bool(v) for k, v in values.items() if k in ("auto_trim", "auto_junk")}
        if "auto_junk" in values:
            self.auto_junk_enabled = values["auto_junk"]
        self._update_state(**values)

    def apply_cleanup_prefs(self) -> dict:
        prefs = self.cleanup_prefs()
        self.auto_junk_enabled = prefs["auto_junk"]
        if prefs["auto_trim"]:
            self.start_auto_trim(30)
        return prefs

    @staticmethod
    def get_hardware_summary() -> dict:
        threads = os.cpu_count() or 4
        gpus = []
        class_guid = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
        try:
            base = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, class_guid)
            for idx in range(8):
                try:
                    sub_name = winreg.EnumKey(base, idx)
                    if not sub_name.isdigit():
                        continue
                    sub = winreg.OpenKey(base, sub_name)
                    desc, _ = winreg.QueryValueEx(sub, "DriverDesc")
                    if desc and desc not in gpus:
                        gpus.append(desc)
                    winreg.CloseKey(sub)
                except OSError:
                    break
            winreg.CloseKey(base)
        except Exception:
            pass

        gpu_str = " + ".join(gpus) if gpus else "GPU Standar Windows"
        return {"threads": threads, "gpus": gpus, "gpu_text": gpu_str}

    # --- Ruang Cadangan RAM (Pagefile / Virtual Memory) ---
    @staticmethod
    def get_pagefile_and_drives() -> dict:
        drives = []
        best_drive = None
        best_free_gb = 0.0

        for part in psutil.disk_partitions(all=False):
            if "fixed" not in part.opts.lower() and not part.fstype:
                continue
            letter = part.device.rstrip("\\")
            try:
                usage = psutil.disk_usage(part.mountpoint)
                free_gb = round(usage.free / (1024**3), 1)
                drives.append({"letter": letter, "free_gb": free_gb})
                if not letter.upper().startswith("C:") and free_gb > best_free_gb:
                    best_free_gb = free_gb
                    best_drive = letter
            except OSError:
                pass

        if not best_drive and drives:
            best_drive = drives[0]["letter"]
            best_free_gb = drives[0]["free_gb"]

        # Di Windows, swap_memory().total = total pagefile di semua drive
        pagefile_gb = max(1, round(psutil.swap_memory().total / (1024**3)))

        status = "LEGA" if pagefile_gb >= 16 else "SEMPIT"
        return {
            "pagefile_gb": pagefile_gb,
            "status": status,
            "drives": drives,
            "best_drive": best_drive or "D:",
            "best_free_gb": best_free_gb,
        }

    def expand_pagefile_one_click(self, target_drive: str = "D:") -> Tuple[bool, str]:
        """Memperluas Virtual Memory Windows (16-32 GB) pada drive tujuan via UAC PowerShell."""
        drv = target_drive.rstrip("\\")
        ps_cmd = (
            f"$cs = Get-WmiObject Win32_ComputerSystem; "
            f"if ($cs.AutomaticManagedPagefile) {{ $cs.AutomaticManagedPagefile = $false; $cs.Put() | Out-Null }}; "
            f"$pf = Get-WmiObject Win32_PageFileSetting | Where-Object {{ $_.Name -like '{drv}*' }}; "
            f"if ($pf) {{ $pf.InitialSize = 16384; $pf.MaximumSize = 32768; $pf.Put() | Out-Null }} "
            f"else {{ Set-WmiInstance -Class Win32_PageFileSetting -Arguments @{{ Name='{drv}\\pagefile.sys'; InitialSize=16384; MaximumSize=32768 }} | Out-Null }}"
        )
        try:
            ret = self._shell32.ShellExecuteW(
                None, "runas", "powershell.exe", f'-NoProfile -WindowStyle Hidden -Command "{ps_cmd}"', None, 0
            )
            if ret > 32:
                return True, f"Permintaan perluas Ruang Cadangan RAM ke {drv} (16–32 GB) dijalankan. Klik Yes di dialog izin Windows, lalu restart Windows agar berlaku."
            return False, "Dibatalkan oleh pengguna pada dialog izin Windows (UAC)."
        except Exception as e:
            return False, f"Gagal memperluas pagefile: {e}"

    @staticmethod
    def get_roblox_processes() -> List[psutil.Process]:
        procs = []
        for p in psutil.process_iter(["pid", "name", "create_time"]):
            try:
                if p.info["name"] and "RobloxPlayerBeta.exe" in p.info["name"]:
                    procs.append(p)
            except psutil.Error:
                pass
        return procs

    @staticmethod
    def _started_at(p: psutil.Process) -> float:
        started = (getattr(p, "info", None) or {}).get("create_time")
        if started:
            return started
        try:
            return p.create_time()
        except psutil.Error:
            return 0.0

    def get_memory_stats(self) -> dict:
        roblox_bytes = 0
        procs = self.get_roblox_processes()
        for p in procs:
            try:
                roblox_bytes += p.memory_info().rss
            except psutil.Error:
                pass

        vm = psutil.virtual_memory()
        return {
            "roblox_count": len(procs),
            "roblox_procs": [(p.pid, self._started_at(p)) for p in procs],
            "roblox_mb": round(roblox_bytes / (1024 * 1024)),
            "ram_used_gb": round((vm.total - vm.available) / (1024**3), 1),
            "ram_total_gb": round(vm.total / (1024**3), 1),
            "ram_percent": int(vm.percent),
        }

    def trim_roblox_ram(self) -> Tuple[int, float]:
        before = self.get_memory_stats()["roblox_mb"]
        procs = self.get_roblox_processes()
        trimmed = 0

        PROCESS_QUERY_INFORMATION = 0x0400
        PROCESS_SET_QUOTA = 0x0100

        for p in procs:
            if self.is_pid_cap_exempt(p.pid):
                continue  # Akun Utama tidak di-trim (trim bikin patah-patah sesaat)
            handle = self._kernel32.OpenProcess(
                PROCESS_QUERY_INFORMATION | PROCESS_SET_QUOTA, False, p.pid
            )
            if handle:
                try:
                    if self._psapi.EmptyWorkingSet(handle):
                        trimmed += 1
                finally:
                    self._kernel32.CloseHandle(handle)

        time.sleep(0.15)
        after = self.get_memory_stats()["roblox_mb"]
        saved_mb = max(0.0, round(before - after, 1))
        self.last_trim_summary = f"{datetime.now().strftime('%H:%M')} (-{int(saved_mb)} MB)"
        return trimmed, saved_mb

    def start_auto_trim(self, interval_seconds: int = 30):
        """
        Bersihkan RAM otomatis: RAM Roblox (kecuali Akun Utama) dirapikan HANYA saat RAM laptop terpakai
        >= auto_trim_threshold. Selama RAM masih lega tidak ada yang diganggu, jadi Roblox tidak bolak-balik
        membaca ulang memorinya dari disk (itu yang bikin patah-patah). interval_seconds = jeda minimal.
        """
        self.auto_trim_active = True
        if self._auto_trim_thread and self._auto_trim_thread.is_alive():
            if not self._stop_trim_event.is_set():
                return
            self._auto_trim_thread.join(timeout=6)  # baru saja dimatikan: tunggu yang lama berhenti
        self._stop_trim_event.clear()

        def worker():
            gap = interval_seconds
            while not self._stop_trim_event.wait(5.0):
                try:
                    if psutil.virtual_memory().percent < self.auto_trim_threshold:
                        gap = interval_seconds
                        continue
                    if time.time() - self._last_auto_trim < gap:
                        continue
                    _, saved = self.trim_roblox_ram()
                    self._last_auto_trim = time.time()
                    # RAM Roblox sudah ramping tapi RAM tetap penuh (dipakai aplikasi lain): jangan diulang terus
                    gap = interval_seconds if saved >= 100 else max(interval_seconds, 300)
                except Exception:
                    pass

        self._auto_trim_thread = threading.Thread(target=worker, daemon=True)
        self._auto_trim_thread.start()

    def stop_auto_trim(self):
        self.auto_trim_active = False
        self._stop_trim_event.set()

    # --- Batas CPU Nyata via Win32 JobObject (Batas CPU 35%) ---
    def set_process_cpu_cap(self, enable: bool = True, cap_percent: int = 35) -> Tuple[bool, str]:
        """
        Membatasi CPU semua akun Roblox (kecuali Akun Utama) via Win32 JobObject Hard Cap.

        Tiap proses Roblox punya Job sendiri, sehingga 1 akun bisa dibebaskan (Akun Utama / mode Normal)
        tanpa melepas batas akun lain. Total cap_percent dibagi rata ke akun-akun yang dibatasi.
        Catatan: proses tidak bisa keluar dari Job & menutup handle TIDAK melepas batas,
        jadi "melepas" = menonaktifkan batas pada Job-nya (ControlFlags=0).
        """
        with self._cap_lock:
            self.cpu_cap_active = bool(enable)
            if enable:
                self.cpu_cap_percent = cap_percent
            attached = self.attach_roblox_to_cpu_job() if enable else 0
            self._apply_job_rates()
        if not enable:
            return True, "Batas CPU proses dimatikan."
        return True, f"Batas CPU {cap_percent}% aktif pada {attached} proses Roblox (Akun Utama dibebaskan)."

    @property
    def capped_count(self) -> int:
        if not self.cpu_cap_active:
            return 0
        return sum(1 for pid in list(self._pid_jobs) if psutil.pid_exists(pid) and not self.is_pid_cap_exempt(pid))

    def is_pid_cap_exempt(self, pid: int) -> bool:
        if pid in self.cap_exempt_pids:
            return True
        for uid, tracked in list(self.launcher.active_pids.items()):
            if tracked == pid:
                return self.launcher.store.is_main(uid)
        return False

    def set_pid_cap_exempt(self, pid: int, exempt: bool):
        """Bebaskan / batasi lagi 1 proses Roblox (dipakai tombol Normal / Irit per akun)."""
        with self._cap_lock:
            if exempt:
                self.cap_exempt_pids.add(pid)
            else:
                self.cap_exempt_pids.discard(pid)
            self._apply_job_rates()

    def _set_job_rate(self, h_job, rate: int):
        if rate <= 0:
            info = JOBOBJECT_CPU_RATE_CONTROL_INFORMATION(ControlFlags=0, CpuRate=0)
        else:
            info = JOBOBJECT_CPU_RATE_CONTROL_INFORMATION(
                ControlFlags=JOB_OBJECT_CPU_RATE_CONTROL_ENABLE | JOB_OBJECT_CPU_RATE_CONTROL_HARD_CAP,
                CpuRate=rate,
            )
        return self._kernel32.SetInformationJobObject(
            h_job, JobObjectCpuRateControlInformation, ctypes.byref(info), ctypes.sizeof(info)
        )

    # Jatah minimum per akun Irit. Diuji 2026-12-17 (16 thread): 4-10% per akun membuat Roblox
    # berhenti merender (layar putih, Not Responding) lalu crash; 17,5% ke atas stabil.
    # Roblox butuh kira-kira 2,5 core untuk tetap hidup, jadi lantai dihitung dari jumlah core.
    MIN_CAP_CORES = 2.5
    MIN_CAP_PERCENT = 15

    def _per_account_rate(self, n_capped: int) -> int:
        """Jatah CPU per akun Irit (satuan 1/100 persen dari seluruh CPU)."""
        total_rate = max(5, min(100, self.cpu_cap_percent)) * 100
        cores = max(1, psutil.cpu_count(logical=True) or 1)
        floor = max(self.MIN_CAP_PERCENT * 100, int(self.MIN_CAP_CORES / cores * 10000 + 0.5))
        return min(10000, max(floor, total_rate // max(1, n_capped)))

    @property
    def per_account_cap_percent(self) -> float:
        n = self.capped_count
        return self._per_account_rate(n) / 100 if n else 0.0

    def _apply_job_rates(self):
        with self._cap_lock:
            # Buang Job milik proses yang sudah tertutup
            for pid in list(self._pid_jobs.keys()):
                if not psutil.pid_exists(pid):
                    self._kernel32.CloseHandle(self._pid_jobs.pop(pid))
                    self.cap_exempt_pids.discard(pid)

            capped = [pid for pid in self._pid_jobs if not self.is_pid_cap_exempt(pid)]
            per_rate = self._per_account_rate(len(capped))

            for pid, h_job in self._pid_jobs.items():
                if self.cpu_cap_active and pid in capped:
                    self._set_job_rate(h_job, per_rate)
                else:
                    self._set_job_rate(h_job, 0)

    def attach_roblox_to_cpu_job(self) -> int:
        """Masukkan proses Roblox baru ke Job masing-masing, lalu bagi ulang jatah CPU."""
        if not self.cpu_cap_active:
            return 0
        PROCESS_SET_QUOTA = 0x0100
        PROCESS_TERMINATE = 0x0001
        count = 0
        with self._cap_lock:
            for p in self.get_roblox_processes():
                if p.pid in self._pid_jobs:
                    count += 1
                    continue
                h_job = self._kernel32.CreateJobObjectW(None, None)
                if not h_job:
                    continue
                h_proc = self._kernel32.OpenProcess(PROCESS_SET_QUOTA | PROCESS_TERMINATE, False, p.pid)
                if not h_proc:
                    self._kernel32.CloseHandle(h_job)
                    continue
                try:
                    if self._kernel32.AssignProcessToJobObject(h_job, h_proc):
                        self._pid_jobs[p.pid] = h_job
                        count += 1
                    else:
                        self._kernel32.CloseHandle(h_job)
                finally:
                    self._kernel32.CloseHandle(h_proc)
            self._apply_job_rates()
        return count

    # --- Bisukan Total (Mute Audio Roblox) ---
    def set_roblox_audio_muted(self, mute: bool = True) -> bool:
        """
        Bisukan semua Roblox yang sedang jalan (dan yang dibuka berikutnya) lewat Volume Mixer
        Windows; Akun Utama tetap bersuara. Langsung berlaku tanpa buka ulang dan tidak mengubah
        setelan volume di dalam Roblox. (Cara lama, MasterVolume di GlobalBasicSettings_13.xml,
        hanya dibaca Roblox saat baru dibuka lalu ditimpa lagi saat Roblox ditutup.)
        """
        self.audio.set_muted(mute)
        return True

    # Semua FFlag yang pernah ditulis profil (termasuk yang kini ditolak Roblox) supaya ikut dibersihkan
    HEMAT_FLAG_KEYS = (
        "DFIntTaskSchedulerTargetFps",
        "FFlagDebugDisableOTAMaterialTexture",
        "FIntRenderShadowIntensity",
        "FFlagDisablePostFx",
        "DFFlagTextureQualityOverrideEnabled",
        "DFIntTextureQualityOverride",
        "DFIntDebugFRMQualityLevelOverride",
        "FIntDebugForceMSAASamples",
    )

    def _settings_file(self) -> Optional[Path]:
        exe_path = self.launcher.get_default_exe()
        if not exe_path:
            return None
        client_settings_dir = Path(exe_path).parent / "ClientSettings"
        client_settings_dir.mkdir(parents=True, exist_ok=True)
        return client_settings_dir / "ClientAppSettings.json"

    @staticmethod
    def _read_json(path: Path) -> dict:
        if path.exists():
            try:
                with open(path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                return data if isinstance(data, dict) else {}
            except Exception:
                return {}
        return {}

    def _compose_flags(self, profile_key: str, existing: dict) -> dict:
        data = dict(existing)
        for k in self.HEMAT_FLAG_KEYS:
            data.pop(k, None)
        data.update(self.FPS_PROFILES[profile_key]["fflags"])
        return data

    # --- Batas FPS resmi Roblox: "Maximum Frame Rate" (FramerateCap) ---
    _FPSCAP_RE = re.compile(r'(<int name="FramerateCap">)(-?\d+)(</int>)')

    @staticmethod
    def _gbs_file() -> Path:
        return Path(os.environ.get("LOCALAPPDATA", "")) / "Roblox" / "GlobalBasicSettings_13.xml"

    def read_framerate_cap(self) -> Optional[int]:
        try:
            with open(self._gbs_file(), "r", encoding="utf-8", newline="") as f:
                m = self._FPSCAP_RE.search(f.read())
            return int(m.group(2)) if m else None
        except (OSError, ValueError, UnicodeDecodeError):
            return None

    def _write_framerate_cap(self, value: int) -> bool:
        """
        Tulis FramerateCap (dibaca Roblox saat jendela baru dibuka). Roblox yang sedang ditutup juga
        menulis file ini, jadi file hanya diubah kalau isinya utuh dan ditulis secara atomik.
        """
        path = self._gbs_file()
        try:
            with open(path, "r", encoding="utf-8", newline="") as f:
                text = f.read()
        except (OSError, UnicodeDecodeError):
            return False
        if not text.rstrip().endswith("</roblox>"):
            return False  # sedang ditulis Roblox / tidak utuh: jangan disentuh
        m = self._FPSCAP_RE.search(text)
        if not m:
            return False
        if int(m.group(2)) == int(value):
            return True
        tmp = path.with_name(path.name + ".rbxdeck.tmp")
        try:
            with open(tmp, "w", encoding="utf-8", newline="") as f:
                f.write(text[: m.start(2)] + str(int(value)) + text[m.end(2):])
            os.replace(tmp, path)
            return True
        except OSError:
            try:
                tmp.unlink()
            except OSError:
                pass
            return False

    def _restore_normal_fps_cap(self):
        """Batas FPS normal: sisa batas hemat (< 60) dikembalikan ke 60; pilihan pengguna >= 60 dibiarkan."""
        cur = self.read_framerate_cap()
        if cur is not None and 0 < cur < self.NORMAL_FPS:
            self._write_framerate_cap(self.NORMAL_FPS)

    def _flags_from_previous_version(self, settings_file: Path) -> dict:
        """FFlag dari folder versi Roblox lain yang terakhir diubah (tanpa FFlag profil hemat)."""
        versions_dir = settings_file.parent.parent.parent
        candidates = [
            p
            for p in versions_dir.glob("version-*/ClientSettings/ClientAppSettings.json")
            if p.resolve() != settings_file.resolve()
        ]
        if not candidates:
            return {}
        newest = max(candidates, key=lambda p: p.stat().st_mtime)
        data = self._read_json(newest)
        for k in self.HEMAT_FLAG_KEYS:
            data.pop(k, None)
        return data

    def _ensure_profile_flags(self, key: str) -> Optional[Path]:
        """Tulis FFlags profil ke folder versi Roblox yang dipakai (update Roblox = folder baru tanpa FFlags)."""
        settings_file = self._settings_file()
        if not settings_file:
            return None
        current = self._read_json(settings_file)
        if not settings_file.exists():
            # Folder versi baru setelah update Roblox: bawa juga FFlag milik pengguna dari versi sebelumnya
            current = self._flags_from_previous_version(settings_file)
        wanted = self._compose_flags(key, current)
        if wanted != current or (wanted and not settings_file.exists()):
            with open(settings_file, "w", encoding="utf-8") as f:
                json.dump(wanted, f, indent=2)
        return settings_file

    def prepare_launch_flags(self, user_id: str):
        """
        Dipanggil launcher tepat sebelum 1 akun dibuka (berurutan, di bawah _launch_lock):
        - Batas FPS akun ini: profil hemat, atau normal untuk Akun Utama / profil Biasa.
        - FFlags grafik profil dipastikan ada di folder versi Roblox terbaru.
        - Pilihan Kartu Grafis disalin ke versi Roblox terbaru.
        - Akun Utama: file FFlags sementara diganti ke 'standar', lalu dipulihkan (fungsi kembalian).
        """
        try:
            self.sync_gpu_preference()
        except Exception:
            pass
        key = self.active_fps_key or "standar"
        is_main = self.launcher.store.is_main(user_id)
        if key == "standar" or is_main:
            self._restore_normal_fps_cap()
        else:
            self._write_framerate_cap(self.FPS_PROFILES[key]["fps"])

        try:
            settings_file = self._ensure_profile_flags(key)
        except Exception:
            settings_file = None
        if not settings_file or key == "standar" or not is_main:
            return None
        try:
            original_text = settings_file.read_text(encoding="utf-8") if settings_file.exists() else None
            normal = self._compose_flags("standar", self._read_json(settings_file))
            with open(settings_file, "w", encoding="utf-8") as f:
                json.dump(normal, f, indent=2)
        except Exception:
            return None

        def restore():
            try:
                if original_text is None:
                    settings_file.unlink(missing_ok=True)
                else:
                    settings_file.write_text(original_text, encoding="utf-8")
            except Exception:
                pass

        return restore

    def apply_fps_profile(self, profile_key: str) -> Tuple[bool, str]:
        """
        Pilih profil hemat. Batas CPU & Bisukan langsung berlaku ke Roblox yang sedang jalan;
        FPS & grafik dibaca Roblox saat jendela dibuka (akun yang jalan perlu dibuka ulang).
        """
        if profile_key not in self.FPS_PROFILES:
            return False, "Profil FPS tidak dikenal."
        if profile_key != "ultimate":
            self.ultimate_active = False
        try:
            if not self._ensure_profile_flags(profile_key):
                return False, "Folder instalasi Roblox tidak ditemukan."
        except Exception as e:
            return False, f"Gagal menulis ClientAppSettings.json: {e}"

        self.active_fps_key = profile_key
        self.session_profile = profile_key
        self.active_profile_name = profile_key.upper()
        self._save_profile_state()
        if profile_key == "standar":
            self._restore_normal_fps_cap()
        else:
            self._write_framerate_cap(self.FPS_PROFILES[profile_key]["fps"])

        cap_on, mute_on = self.PROFILE_RUNTIME[profile_key]
        self.set_process_cpu_cap(cap_on, 35)
        self.set_roblox_audio_muted(mute_on)
        return True, f"Profil '{self.FPS_PROFILES[profile_key]['label']}' aktif."

    def apply_cpu_limits(self, reserve_front_cores: int = 4, grace_seconds: int = 0, only_pids=None) -> int:
        """Sisakan core depan untuk laptop: Roblox (kecuali Akun Utama) dipindah ke core belakang + prioritas rendah."""
        self.core_reserve_active = True
        total_cores = os.cpu_count() or 4
        if total_cores > reserve_front_cores:
            allowed_cores = list(range(reserve_front_cores, total_cores))
        else:
            allowed_cores = list(range(total_cores))

        now = time.time()
        affected = 0
        for p in self.get_roblox_processes():
            if only_pids is not None and p.pid not in only_pids:
                continue
            try:
                if self.is_pid_cap_exempt(p.pid):
                    continue  # Akun Utama tetap pakai semua core & prioritas normal
                if grace_seconds > 0 and (now - p.create_time()) < grace_seconds:
                    continue
                p.nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
                p.cpu_affinity(allowed_cores)
                self._core_limited.add(p.pid)
                affected += 1
            except psutil.Error:
                pass
        return affected

    def release_cpu_limits(self, keep_low: Optional[Callable[[int], bool]] = None) -> int:
        """Matikan 'Sisakan core': Roblox boleh pakai semua core lagi; prioritas normal kecuali akun mode Irit."""
        self.core_reserve_active = False
        restored = 0
        for p in self.get_roblox_processes():
            if p.pid not in self._core_limited:
                continue
            try:
                p.cpu_affinity([])  # [] = semua core
                if not (keep_low and keep_low(p.pid)):
                    p.nice(psutil.NORMAL_PRIORITY_CLASS)
                restored += 1
            except psutil.Error:
                pass
        self._core_limited.clear()
        return restored

    _PROC_SUB = "54533251-82be-4824-96c1-47b60b740d00"
    _PROC_MAX = "bc5038f7-23e0-4960-96da-33abaf5935ec"

    def _detect_cooling(self):
        """Mode Dingin tersimpan di power plan Windows, jadi bisa masih aktif dari sesi sebelumnya."""
        try:
            out = subprocess.run(
                ["powercfg", "-q", "SCHEME_CURRENT", self._PROC_SUB, self._PROC_MAX],
                capture_output=True,
                text=True,
                timeout=6,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            ).stdout
            vals = re.findall(r"0x([0-9a-fA-F]+)", out or "")
            if len(vals) >= 2:
                ac = int(vals[-2], 16)  # 2 angka terakhir: indeks AC lalu DC yang sedang dipakai
                if 0 < ac < 100:
                    self.cooling_active = True
                    self.cooling_percent = ac
        except Exception:
            pass

    def set_cooling_mode(self, enable: bool = True, max_cpu_percent: int = 80) -> Tuple[bool, str]:
        target_val = str(max_cpu_percent if enable else 100)
        try:
            # AC = saat dicolok charger, DC = saat pakai baterai (laptop)
            for flag in ("-setacvalueindex", "-setdcvalueindex"):
                subprocess.run(
                    [
                        "powercfg",
                        flag,
                        "SCHEME_CURRENT",
                        "54533251-82be-4824-96c1-47b60b740d00",
                        "bc5038f7-23e0-4960-96da-33abaf5935ec",
                        target_val,
                    ],
                    check=True,
                    capture_output=True,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
            subprocess.run(
                ["powercfg", "-setactive", "SCHEME_CURRENT"],
                check=True,
                capture_output=True,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            self.cooling_active = enable
            self.cooling_percent = max_cpu_percent
            if enable:
                return True, f"Mode Dingin aktif (Daya puncak CPU {target_val}%)."
            return True, "Mode Dingin dimatikan (CPU 100%)."
        except Exception as e:
            # Jangan diam-diam memakai Batas CPU sebagai ganti: itu bisa mematikan Batas CPU 35% yang sedang aktif
            return False, f"Power plan Windows menolak perubahan ({e.__class__.__name__}). Mode Dingin tidak diubah."

    _GPU_KEY = r"Software\Microsoft\DirectX\UserGpuPreferences"

    def _roblox_gpu_entries(self) -> Dict[str, str]:
        found: Dict[str, str] = {}
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, self._GPU_KEY) as key:
                i = 0
                while True:
                    try:
                        name, val, _ = winreg.EnumValue(key, i)
                    except OSError:
                        break
                    i += 1
                    if name.lower().endswith("robloxplayerbeta.exe"):
                        found[name] = val
        except OSError:
            pass
        return found

    def sync_gpu_preference(self) -> bool:
        """
        Pilihan VGA Windows terikat ke path exe, dan tiap update Roblox memakai folder versi baru.
        Salin pilihan dari versi lama ke versi yang akan dibuka supaya tidak diam-diam hilang.
        """
        exe = self.launcher.get_default_exe()
        if not exe or not exe.lower().endswith("robloxplayerbeta.exe"):
            return False
        entries = self._roblox_gpu_entries()
        if not entries or exe.lower() in {n.lower() for n in entries}:
            return False

        def age(path: str) -> float:
            try:
                return os.path.getmtime(path)
            except OSError:
                return 0.0

        newest = max(entries, key=age)
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, self._GPU_KEY) as key:
            winreg.SetValueEx(key, exe, 0, winreg.REG_SZ, entries[newest])
        return True

    def set_gpu_preference(self, mode: str = "igpu") -> Tuple[bool, str]:
        exe_path = self.launcher.get_default_exe()
        if not exe_path:
            return False, "Path RobloxPlayerBeta.exe tidak ditemukan."
        targets = [p for p in self.launcher.find_roblox_executables() if p.lower().endswith("robloxplayerbeta.exe")]
        if exe_path not in targets:
            targets.insert(0, exe_path)
        try:
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, self._GPU_KEY) as key:
                if mode in ("igpu", "dgpu"):
                    val = "GpuPreference=1;" if mode == "igpu" else "GpuPreference=2;"
                    for path in targets:
                        winreg.SetValueEx(key, path, 0, winreg.REG_SZ, val)
                    msg = (
                        "Kartu Grafis diatur ke Hemat Daya (iGPU)."
                        if mode == "igpu"
                        else "Kartu Grafis diatur ke Performa Tinggi (dGPU)."
                    )
                else:
                    for name in self._roblox_gpu_entries():
                        try:
                            winreg.DeleteValue(key, name)
                        except OSError:
                            pass
                    msg = "Kartu Grafis dikembalikan ke Otomatis Windows."
            return True, msg + " Berlaku untuk jendela Roblox yang dibuka berikutnya."
        except Exception as e:
            return False, f"Gagal mengubah Registry VGA: {e}"

    def turn_off_monitor(self):
        """Menunggu 1.2 detik agar lepas klik mouse tidak membangunkan layar kembali, lalu mematikan monitor."""
        def _sleep_display():
            time.sleep(1.2)
            self._user32.SendMessageW(0xFFFF, 0x0112, 0xF170, 2)

        threading.Thread(target=_sleep_display, daemon=True).start()

    OLD_VERSION_MIN_AGE = 3 * 86400  # folder versi Roblox lama baru dihapus setelah 3 hari tidak dipakai

    def _junk_files(self, skip_recent_sec: int) -> List[Tuple[Path, int]]:
        """
        File sampah Roblox yang aman dihapus: log lama, cache http, sisa folder Temp\\Roblox, crash dump.
        Yang TIDAK disentuh: file yang dibuka Roblox yang sedang jalan, log yang ditulis sejak Roblox tertua
        yang masih jalan dibuka (dibaca Auto-Rejoin untuk mendeteksi DC), file yang baru diubah,
        cache flag Roblox, folder ContentProvider milik proses yang masih jalan, dan file .exe.
        """
        local_app = Path(os.environ.get("LOCALAPPDATA", ""))
        temp_rbx = Path(os.environ.get("TEMP") or (local_app / "Temp")) / "Roblox"
        procs = self.get_roblox_processes()
        live_pids = {str(p.pid) for p in procs}
        oldest_live = min((self._started_at(p) for p in procs), default=0.0)
        open_paths = set()
        for p in procs:
            try:
                open_paths.update(os.path.normcase(f.path) for f in p.open_files())
            except psutil.Error:
                pass
        now = time.time()
        out: List[Tuple[Path, int]] = []

        def walk(folder: Path, skip=None, keep_live_logs=False):
            if not folder.is_dir():
                return
            for item in folder.rglob("*"):
                try:
                    if not item.is_file() or item.suffix.lower() == ".exe":
                        continue
                    if skip and skip(item.relative_to(folder).parts):
                        continue
                    st = item.stat()
                    if skip_recent_sec > 0 and (now - st.st_mtime) < skip_recent_sec:
                        continue
                    if keep_live_logs and oldest_live and st.st_mtime >= oldest_live - 60:
                        continue
                    if os.path.normcase(str(item)) in open_paths:
                        continue
                    out.append((item, st.st_size))
                except (OSError, ValueError):
                    pass

        walk(local_app / "Roblox" / "logs", keep_live_logs=True)
        walk(local_app / "Roblox" / "http")
        walk(temp_rbx, skip=lambda parts: len(parts) > 1 and (
            parts[0].lower() == "cache" or parts[0].rsplit("_", 1)[-1] in live_pids))
        walk(local_app / "CrashDumps", skip=lambda parts: not parts[-1].lower().startswith(("robloxplayer", "robloxcrash")))
        return out

    def _old_version_dirs(self) -> List[Path]:
        """
        Folder versi Roblox Player lama yang aman dihapus. Dipertahankan: versi resmi saat ini, versi di registry,
        exe pilihan manual, folder Roblox Studio, dan folder yang diubah dalam 3 hari terakhir.
        Tanpa info versi resmi (offline) atau saat versi resmi belum terpasang, tidak ada yang dihapus.
        """
        versions = Path(os.environ.get("LOCALAPPDATA", "")) / "Roblox" / "Versions"
        try:
            official = self.launcher.official_player_version()
        except Exception:
            official = None
        if not official or not versions.is_dir() or not (versions / official / "RobloxPlayerBeta.exe").is_file():
            return []
        keep = {official.lower()}
        for exe in (self.launcher.registered_player_exe(), getattr(self.launcher, "custom_exe_path", "")):
            if exe:
                keep.add(Path(exe).parent.name.lower())
        for p in self.get_roblox_processes():
            try:
                keep.add(Path(p.exe()).parent.name.lower())
            except (psutil.Error, OSError):
                pass
        now = time.time()
        out = []
        for d in versions.iterdir():
            try:
                name = d.name.lower()
                exe = d / "RobloxPlayerBeta.exe"
                if (not d.is_dir() or not name.startswith("version-") or name in keep
                        or not exe.is_file() or (d / "RobloxStudioBeta.exe").exists()):
                    continue
                if now - max(d.stat().st_mtime, exe.stat().st_mtime) < self.OLD_VERSION_MIN_AGE:
                    continue
                out.append(d)
            except OSError:
                pass
        return out

    @staticmethod
    def _dir_size(folder: Path) -> int:
        total = 0
        for root, _dirs, files in os.walk(folder):
            for f in files:
                try:
                    total += os.path.getsize(os.path.join(root, f))
                except OSError:
                    pass
        return total

    def get_game_junk_stats(self, max_age: float = 60.0) -> dict:
        cached_at, stats = self._junk_stats_cache
        if stats and time.time() - cached_at < max_age:
            return dict(stats)
        files = self._junk_files(skip_recent_sec=900)
        total = sum(sz for _, sz in files)
        old_dirs = self._old_version_dirs()
        total += sum(self._dir_size(d) for d in old_dirs)
        stats = {"mb": round(total / (1024 * 1024), 1), "files": len(files), "old_versions": len(old_dirs)}
        self._junk_stats_cache = (time.time(), stats)
        return dict(stats)

    def clean_game_junk(self, skip_recent_sec: int = 900, include_versions: bool = True) -> Tuple[int, float]:
        """Hapus sampah Roblox (lihat _junk_files & _old_version_dirs). Hasil: (jumlah file/folder, MB)."""
        deleted = 0
        freed = 0
        for item, sz in self._junk_files(skip_recent_sec):
            try:
                item.unlink()
                deleted += 1
                freed += sz
            except OSError:
                pass
        if include_versions:
            for d in self._old_version_dirs():
                size = self._dir_size(d)
                trash = d.with_name(d.name + ".rbxdeck-hapus")
                try:
                    # diganti nama dulu: gagal kalau ada file di dalamnya yang sedang dipakai -> folder dibiarkan utuh
                    d.rename(trash)
                except OSError:
                    continue
                shutil.rmtree(trash, ignore_errors=True)
                deleted += 1
                freed += size
        # sisa folder yang gagal dihapus sebelumnya
        versions = Path(os.environ.get("LOCALAPPDATA", "")) / "Roblox" / "Versions"
        if versions.is_dir():
            for leftover in versions.glob("*.rbxdeck-hapus"):
                shutil.rmtree(leftover, ignore_errors=True)
        self._junk_stats_cache = (0.0, None)
        return deleted, round(freed / (1024 * 1024), 1)

    def activate_ultimate_mode(self, win_mgr=None, watchdog=None) -> str:
        """Mengaktifkan paket penuh Mode Ultimate 1-Klik."""
        self.ultimate_active = True
        self.apply_fps_profile("ultimate")
        self.set_cooling_mode(True, 80)
        self.set_process_cpu_cap(True, 35)
        self.apply_cpu_limits(4, 0)
        self.set_gpu_preference("igpu")
        self.start_auto_trim(30)
        _, saved = self.trim_roblox_ram()
        if win_mgr:
            win_mgr.apply_preset_layout("tiny")
        if watchdog:
            watchdog.auto_rejoin_enabled = True
            watchdog.anti_kick_enabled = True
        return (
            f"• Bisukan Total langsung aktif (Akun Utama tetap bersuara)\n"
            f"• 10 FPS + Grafik Level 1 (untuk jendela yang dibuka berikutnya)\n"
            f"• Batas CPU Roblox 35% + Core Belakang\n"
            f"• Bersihkan RAM otomatis saat RAM >= {self.auto_trim_threshold}% (-{int(saved)} MB) + Rem Anti-Crash"
        )

    def restore_all_on_exit(self):
        self.stop_auto_trim()
        self.set_process_cpu_cap(False)
        if self.cooling_active:
            self.set_cooling_mode(enable=False)
        self.audio.stop(restore=True)