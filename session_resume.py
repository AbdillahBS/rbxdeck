"""
Lanjut setelah laptop restart.

RbxDeck mencatat sesi Jaga AFK (akun yang dijaga + target game + pengaturan) ke rbxdeck_session.json
selama berjalan. Kalau RbxDeck tertutup BUKAN oleh pengguna (laptop restart karena Windows Update,
listrik padam, dsb.) catatan itu masih "belum selesai", sehingga saat RbxDeck dibuka lagi (otomatis
lewat daftar startup Windows atau manual) akun-akun itu bisa dimasukkan lagi.

Ditutup pengguna (tombol Keluar / X / tray) = sesi selesai, tidak dilanjutkan.
"""
import json
import os
import sys
import threading
import time
import winreg
from pathlib import Path
from typing import Optional

SESSION_FILE = "rbxdeck_session.json"
RESUME_MAX_AGE_SEC = 12 * 3600     # sesi lebih tua dari ini tidak dilanjutkan otomatis
HEARTBEAT_SEC = 60                 # catatan diperbarui minimal sesering ini (penanda "masih hidup")
AFK_KEYS = ("auto_rejoin", "fallback", "r267", "r268", "delay", "anti_kick", "ak_min", "ak_mode", "rolling")

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_VALUE = "RbxDeck"
AUTOSTART_ARG = "--autostart"
SM_SHUTTINGDOWN = 0x2000


def windows_shutting_down() -> bool:
    """True kalau Windows sedang mati / restart / sign out (bukan pengguna yang menutup RbxDeck)."""
    try:
        import ctypes
        return bool(ctypes.windll.user32.GetSystemMetrics(SM_SHUTTINGDOWN))
    except Exception:
        return False


class SessionKeeper:
    def __init__(self, path: str = SESSION_FILE):
        self.path = Path(path)
        self._lock = threading.Lock()
        self._last_body = None
        self._last_write = 0.0

    def load(self) -> dict:
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                data = json.load(f)
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def _write(self, data: dict):
        tmp = self.path.with_name(self.path.name + ".tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
        for i in range(5):
            try:
                os.replace(tmp, self.path)
                return
            except PermissionError:
                time.sleep(0.1 * (i + 1))
        os.replace(tmp, self.path)

    def save(self, afk: dict, targets: dict, wave: Optional[dict] = None, force: bool = False) -> bool:
        """Simpan keadaan sekarang. Ditulis kalau isinya berubah atau sudah waktunya detak (HEARTBEAT_SEC)."""
        body = {
            "afk": {k: afk.get(k) for k in AFK_KEYS if k in afk},
            "wave": dict(wave or {}),
            "targets": {str(uid): dict(t) for uid, t in (targets or {}).items()},
        }
        now = time.time()
        with self._lock:
            if not force and body == self._last_body and now - self._last_write < HEARTBEAT_SEC:
                return False
            try:
                self._write({"v": 1, "saved_at": now, "ended": False, **body})
            except OSError:
                return False
            self._last_body = body
            self._last_write = now
            return True

    def mark_ended(self):
        """Pengguna sendiri yang menutup RbxDeck: jangan dilanjutkan saat dibuka lagi."""
        with self._lock:
            data = self.load()
            if not data:
                return
            data["ended"] = True
            data["saved_at"] = time.time()
            try:
                self._write(data)
            except OSError:
                pass
            self._last_body = None

    def resumable(self, roblox_running: int = 0, now: Optional[float] = None, accounts=None) -> Optional[dict]:
        """
        Sesi yang pantas dilanjutkan, atau None.
        Syarat: tidak diakhiri pengguna, belum lewat RESUME_MAX_AGE_SEC, Masuk-lagi-otomatis waktu itu menyala,
        ada akun yang dijaga, dan belum ada Roblox yang jalan (kalau ada, berarti bukan habis restart).
        """
        data = self.load()
        if not data or data.get("ended"):
            return None
        now = time.time() if now is None else now
        try:
            age = now - float(data.get("saved_at") or 0)
        except (TypeError, ValueError):
            return None
        if age < 0 or age > RESUME_MAX_AGE_SEC:
            return None
        if not (data.get("afk") or {}).get("auto_rejoin"):
            return None
        targets = data.get("targets") or {}
        if not isinstance(targets, dict):
            return None
        if accounts is not None:
            targets = {u: t for u, t in targets.items()
                       if u in accounts and not (accounts.get(u) or {}).get("login_expired")}
        if not targets or roblox_running:
            return None
        return {**data, "targets": targets, "age_min": int(age // 60)}


# ---------------------------------------------------------------------------
# Daftar startup Windows (HKCU\...\Run): tidak perlu hak admin
# ---------------------------------------------------------------------------
def autostart_command() -> str:
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}" {AUTOSTART_ARG}'
    exe = Path(sys.executable)
    pyw = exe.with_name("pythonw.exe")
    script = Path(__file__).resolve().with_name("web_main.py")
    return f'"{pyw if pyw.exists() else exe}" "{script}" {AUTOSTART_ARG}'


def get_autostart() -> dict:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_READ) as k:
            val, _ = winreg.QueryValueEx(k, RUN_VALUE)
    except OSError:
        return {"on": False, "other": ""}
    mine = str(val).strip().lower() == autostart_command().lower()
    return {"on": mine, "other": "" if mine else str(val)}


def set_autostart(on: bool) -> dict:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
            if on:
                winreg.SetValueEx(k, RUN_VALUE, 0, winreg.REG_SZ, autostart_command())
            else:
                try:
                    winreg.DeleteValue(k, RUN_VALUE)
                except FileNotFoundError:
                    pass
    except OSError as e:
        return {"ok": False, "msg": f"Gagal mengubah daftar startup Windows: {e}", **get_autostart()}
    return {"ok": True, "msg": "", **get_autostart()}
