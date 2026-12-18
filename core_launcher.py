import base64
import ctypes
from ctypes import wintypes
import json
import os
from pathlib import Path
import random
import re
import subprocess
import sys
import threading
import time
from typing import Callable, Dict, List, Optional, Tuple
from urllib.parse import parse_qs, quote, urlparse

import psutil
import requests


class DATA_BLOB(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_byte))]


def dpapi_encrypt(plain_text: str) -> str:
    raw = plain_text.encode("utf-8")
    buf = ctypes.create_string_buffer(raw, len(raw))
    in_blob = DATA_BLOB(len(raw), ctypes.cast(buf, ctypes.POINTER(ctypes.c_byte)))
    out_blob = DATA_BLOB()

    if not ctypes.windll.crypt32.CryptProtectData(
        ctypes.byref(in_blob), "RoManagerCookie", None, None, None, 0, ctypes.byref(out_blob)
    ):
        raise RuntimeError("Gagal mengenkripsi cookie dengan Windows DPAPI.")

    try:
        encrypted_bytes = ctypes.string_at(out_blob.pbData, out_blob.cbData)
        return base64.b64encode(encrypted_bytes).decode("ascii")
    finally:
        ctypes.windll.kernel32.LocalFree(out_blob.pbData)


def dpapi_decrypt(cipher_b64: str) -> str:
    raw = base64.b64decode(cipher_b64.encode("ascii"))
    buf = ctypes.create_string_buffer(raw, len(raw))
    in_blob = DATA_BLOB(len(raw), ctypes.cast(buf, ctypes.POINTER(ctypes.c_byte)))
    out_blob = DATA_BLOB()

    if not ctypes.windll.crypt32.CryptUnprotectData(
        ctypes.byref(in_blob), None, None, None, None, 0, ctypes.byref(out_blob)
    ):
        raise RuntimeError("Gagal mendekripsi cookie.")

    try:
        decrypted_bytes = ctypes.string_at(out_blob.pbData, out_blob.cbData)
        return decrypted_bytes.decode("utf-8")
    finally:
        ctypes.windll.kernel32.LocalFree(out_blob.pbData)


class MultiInstanceManager:
    MUTEX_NAME = "ROBLOX_singletonMutex"
    EVENT_NAME = "ROBLOX_singletonEvent"

    def __init__(self):
        self._kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        self._kernel32.CreateMutexW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR]
        self._kernel32.CreateMutexW.restype = wintypes.HANDLE
        self._kernel32.CreateEventW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR]
        self._kernel32.CreateEventW.restype = wintypes.HANDLE
        self._kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        self._mutex_handle: Optional[wintypes.HANDLE] = None
        self._event_handle: Optional[wintypes.HANDLE] = None
        self._kernel32.ReleaseMutex.argtypes = [wintypes.HANDLE]
        self._lock = threading.Lock()
        self._stop: Optional[threading.Event] = None
        self._keeper: Optional[threading.Thread] = None
        self._kernel32.OpenMutexW.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR]
        self._kernel32.OpenMutexW.restype = wintypes.HANDLE
        self._client_handle: Optional[wintypes.HANDLE] = None

    # Kunci dipegang proses penjaga terpisah (mutex_keeper.py) yang tetap hidup setelah RbxDeck ditutup.
    # Kalau kunci ikut lepas saat RbxDeck keluar/crash, satu client Roblox mengambilnya lalu menyuruh
    # semua client Roblox lain menutup diri.
    KEEPER_NAME = "Local\\RbxDeck_MutexKeeper"
    CLIENT_NAME = "Local\\RbxDeck_MutexClient"

    def _name_exists(self, name: str) -> bool:
        h = self._kernel32.OpenMutexW(0x00100000, False, name)  # SYNCHRONIZE
        if h:
            self._kernel32.CloseHandle(h)
            return True
        return False

    def _start_keeper_process(self) -> Optional[Tuple[bool, str]]:
        """None = penjaga tidak bisa dipakai (pakai cara lama di dalam aplikasi)."""
        if getattr(sys, "frozen", False):
            # Versi exe: penjaganya exe yang sama, dijalankan dengan argumen khusus (lihat web_main.py)
            cmd = [sys.executable, "--mutex-keeper"]
            workdir = str(Path(sys.executable).parent)
        else:
            script = Path(__file__).with_name("mutex_keeper.py")
            if not script.exists():
                return None
            exe = Path(sys.executable)
            pyw = exe.with_name("pythonw.exe")
            if pyw.exists():
                exe = pyw
            cmd = [str(exe), str(script)]
            workdir = str(script.parent)
        base = 0x00000008 | 0x00000200  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
        proc = None
        for flags in (base | 0x01000000, base):  # + CREATE_BREAKAWAY_FROM_JOB bila diizinkan
            try:
                proc = subprocess.Popen(cmd, creationflags=flags, close_fds=True,
                                        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                        stderr=subprocess.DEVNULL, cwd=workdir)
                break
            except OSError:
                proc = None
        if not proc:
            return None
        deadline = time.time() + 12.0  # exe satu-file butuh waktu membuka diri dulu
        while time.time() < deadline:
            if self._name_exists(self.KEEPER_NAME):
                return True, "Multi-Instance aktif (dipegang penjaga kunci RbxDeck)."
            code = proc.poll()
            if code is not None:
                if code == 2:
                    return False, "Roblox sudah terbuka duluan sebelum aplikasi siap."
                if code == 0 and self._name_exists(self.KEEPER_NAME):
                    return True, "Multi-Instance aktif (dipegang penjaga kunci RbxDeck)."
                return None
            time.sleep(0.1)
        return None

    @staticmethod
    def tray_only_roblox() -> List[psutil.Process]:
        """
        Roblox yang cuma 'siaga di tray' (--launch-to-tray): dijalankan Windows otomatis saat laptop nyala,
        tanpa jendela & tanpa game, tapi memegang kunci multi-akun. Kosong kalau ada Roblox lain yang jalan.
        """
        tray, other = [], 0
        for proc in psutil.process_iter(["pid", "name"]):
            try:
                if (proc.info.get("name") or "").lower() != "robloxplayerbeta.exe":
                    continue
                if "--launch-to-tray" in " ".join(proc.cmdline()).lower():
                    tray.append(proc)
                else:
                    other += 1
            except psutil.NoSuchProcess:
                pass
            except psutil.Error:
                other += 1  # tidak bisa dipastikan: anggap Roblox biasa, jangan ditutup
        return [] if other else tray

    def close_tray_roblox(self) -> int:
        procs = self.tray_only_roblox()
        for p in procs:
            try:
                for child in p.children(recursive=True):  # crash handler miliknya
                    child.kill()
                p.kill()
            except psutil.Error:
                pass
        if procs:
            psutil.wait_procs(procs, timeout=3)
        return len(procs)

    @staticmethod
    def _has_visible_window(pid: int) -> bool:
        found = []
        try:
            import win32gui
            import win32process

            def cb(h, _):
                if not found and win32gui.IsWindowVisible(h) and win32process.GetWindowThreadProcessId(h)[1] == pid:
                    found.append(h)
                return True  # jangan berhenti di tengah: pywin32 menganggapnya galat
            win32gui.EnumWindows(cb, None)
        except Exception:
            return True  # tidak bisa dipastikan: anggap punya jendela, jangan ditutup
        return bool(found)

    def close_idle_tray_roblox(self, keep_pids=()) -> int:
        """
        Roblox 'siaga di tray' (--launch-to-tray, jalan otomatis saat Windows nyala) MENELAN peluncuran akun
        berikutnya (log: "NoReload with Tray only"): proses yang dibuka RbxDeck langsung keluar dan game
        dijalankan di proses tray tanpa terlacak. Tutup yang masih tanpa jendela sebelum membuka akun.
        """
        keep = {int(p) for p in keep_pids if p}
        procs = []
        for proc in psutil.process_iter(["pid", "name"]):
            try:
                if (proc.info.get("name") or "").lower() != "robloxplayerbeta.exe" or proc.pid in keep:
                    continue
                if "--launch-to-tray" not in " ".join(proc.cmdline()).lower():
                    continue
                if self._has_visible_window(proc.pid):
                    continue  # tray yang sudah jadi jendela game (dibuka dari browser): jangan disentuh
                procs.append(proc)
            except psutil.Error:
                pass
        for p in procs:
            try:
                for child in p.children(recursive=True):
                    child.kill()
                p.kill()
            except psutil.Error:
                pass
        if procs:
            psutil.wait_procs(procs, timeout=3)
        return len(procs)

    def enable(self) -> Tuple[bool, str]:
        ok, msg = self._enable_once()
        if not ok and "terbuka duluan" in msg and self.close_tray_roblox():
            for _ in range(5):
                time.sleep(0.3)
                ok, msg = self._enable_once()
                if ok:
                    msg += " Roblox yang siaga di tray (jalan otomatis saat Windows nyala) ditutup dulu."
                    break
        return ok, msg

    def _enable_once(self) -> Tuple[bool, str]:
        with self._lock:
            # Tanda "RbxDeck masih memakai penjaga" dibuat dulu, supaya penjaga tidak berhenti di tengah jalan
            if not self._client_handle:
                self._client_handle = self._kernel32.CreateMutexW(None, False, self.CLIENT_NAME)
            if self._keeper is None:
                if self._name_exists(self.KEEPER_NAME):
                    self._mutex_handle = 1
                    return True, "Multi-Instance aktif (dipegang penjaga kunci RbxDeck)."
                res = self._start_keeper_process()
                if res is not None:
                    self._mutex_handle = 1 if res[0] else None
                    return res
            if self._mutex_handle:
                return True, "Multi-Instance sudah aktif."

            # Mutex Windows dimiliki oleh THREAD: kalau thread pembuatnya selesai, kuncinya terlepas dan
            # tiap Roblox baru menutup yang lama. enable() sering dipanggil dari thread sementara,
            # jadi kunci dipegang oleh satu thread khusus yang hidup selama aplikasi.
            ready, stop = threading.Event(), threading.Event()
            result: List[Tuple[bool, str]] = []
            keeper = threading.Thread(target=self._hold_lock, args=(ready, stop, result), daemon=True)
            keeper.start()
            ready.wait(5)
            if not result:
                stop.set()
                return False, "Gagal membuat mutex sistem (tidak ada jawaban)."
            if result[0][0]:
                self._stop, self._keeper = stop, keeper
            return result[0]

    def _hold_lock(self, ready: "threading.Event", stop: "threading.Event", result: list):
        handle = self._kernel32.CreateMutexW(None, True, self.MUTEX_NAME)
        err = ctypes.get_last_error()
        if not handle or err == 183:
            if handle:
                self._kernel32.CloseHandle(handle)
                result.append((False, "Roblox sudah terbuka duluan sebelum aplikasi siap."))
            else:
                result.append((False, f"Gagal membuat mutex sistem (Error {err})."))
            ready.set()
            return

        self._mutex_handle = handle
        if not self._event_handle:
            self._event_handle = self._kernel32.CreateEventW(None, True, False, self.EVENT_NAME)
        result.append((True, "Multi-Instance aktif (Mutex & Event terkunci)."))
        ready.set()
        stop.wait()
        self._kernel32.ReleaseMutex(handle)
        self._kernel32.CloseHandle(handle)

    def disable(self):
        """Dipanggil saat RbxDeck keluar. Penjaga kunci tetap hidup selama masih ada Roblox yang jalan."""
        with self._lock:
            if self._keeper:
                self._stop.set()
                self._keeper.join(3)
                self._keeper = None
            if self._client_handle:
                self._kernel32.CloseHandle(self._client_handle)
                self._client_handle = None
            self._mutex_handle = None
            if self._event_handle:
                self._kernel32.CloseHandle(self._event_handle)
                self._event_handle = None

    @staticmethod
    def get_running_roblox_pids() -> List[int]:
        pids = []
        for proc in psutil.process_iter(["pid", "name"]):
            try:
                name = (proc.info.get("name") or "").lower()
                if "robloxplayerbeta.exe" in name:
                    pids.append(proc.info["pid"])
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                pass
        return pids

    def close_existing_roblox(self) -> int:
        targets = {"robloxplayerbeta.exe", "robloxplayerlauncher.exe", "robloxcrashhandler.exe"}
        closed = 0
        for proc in psutil.process_iter(["pid", "name"]):
            try:
                name = (proc.info.get("name") or "").lower()
                if name in targets:
                    proc.kill()
                    closed += 1
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                pass
        return closed


class AccountStore:
    def __init__(self, file_path: str = "accounts.json"):
        self.file_path = Path(file_path)
        self.accounts: Dict[str, dict] = {}
        self.favorites: List[dict] = []
        self.teams: Dict[str, List[str]] = {}
        self._save_lock = threading.Lock()
        self.on_change: Optional[Callable[[], None]] = None   # dipanggil saat data akun berubah dari latar
        self.load()

    def load(self):
        if not self.file_path.exists():
            self.accounts = {}
            self.favorites = []
            self.teams = {}
            return
        try:
            with open(self.file_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict) and "accounts" in data:
                self.accounts = data.get("accounts", {})
                self.favorites = data.get("favorites", [])
                self.teams = data.get("teams", {})
            elif isinstance(data, dict):
                self.accounts = data
                self.favorites = []
                self.teams = {}
        except Exception:
            self.accounts = {}

    def save(self):
        payload = {
            "accounts": self.accounts,
            "favorites": self.favorites,
            "teams": self.teams,
        }
        # Tulis ke file sementara lalu tukar: accounts.json tidak pernah setengah jadi,
        # walau dua bagian aplikasi menyimpan bersamaan atau PC mati saat menyimpan.
        with self._save_lock:
            tmp = self.file_path.with_name(self.file_path.name + ".tmp")
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(payload, f, indent=2, ensure_ascii=False)
            for attempt in range(5):
                try:
                    os.replace(tmp, self.file_path)
                    break
                except PermissionError:
                    if attempt == 4:
                        raise
                    time.sleep(0.2)

    def set_login_expired(self, user_id: str, expired: bool) -> bool:
        """Tandai akun yang cookie-nya ditolak Roblox. True kalau tandanya berubah."""
        acc = self.accounts.get(str(user_id))
        if not acc or bool(acc.get("login_expired")) == expired:
            return False
        if expired:
            acc["login_expired"] = True
        else:
            acc.pop("login_expired", None)
        self.save()
        if self.on_change:
            try:
                self.on_change()
            except Exception:
                pass
        return True

    def check_cookie(self, user_id: str) -> Optional[bool]:
        """True = cookie masih diterima Roblox, False = ditolak (perlu login ulang), None = belum bisa dicek."""
        cookie = self.get_cookie(str(user_id))
        if not cookie:
            return None
        try:
            resp = requests.get(
                "https://users.roblox.com/v1/users/authenticated",
                headers={"Cookie": f".ROBLOSECURITY={cookie}", "User-Agent": "Roblox/WinInet"},
                timeout=10,
            )
        except requests.RequestException:
            return None
        if resp.status_code == 200:
            return True
        if resp.status_code == 401:
            return False
        return None

    @staticmethod
    def extract_cookie(raw_input: str) -> str:
        text = raw_input.strip()
        # Tangkap utuh mulai dari _|WARNING: hingga sebelum spasi, titik koma, atau tanda kutip
        match = re.search(r"(_\|WARNING:[^\s;\"']+)", text)
        if match:
            return match.group(1)
        if ".ROBLOSECURITY=" in text:
            part = text.split(".ROBLOSECURITY=", 1)[1]
            return part.split(";", 1)[0].strip()
        return text

    def fetch_profile_extras(self, user_id: str, cookie: Optional[str] = None) -> dict:
        info = {"robux": 0, "avatar_url": ""}

        if cookie:
            headers = {"Cookie": f".ROBLOSECURITY={cookie}", "User-Agent": "Roblox/WinInet"}
            try:
                r_cur = requests.get(
                    f"https://economy.roblox.com/v1/users/{user_id}/currency", headers=headers, timeout=8
                )
                if r_cur.status_code == 200:
                    info["robux"] = r_cur.json().get("robux", 0)
            except Exception:
                pass

        for _ in range(2):
            try:
                r_av = requests.get(
                    f"https://thumbnails.roblox.com/v1/users/avatar-headshot?userIds={user_id}&size=150x150&format=Png",
                    timeout=8,
                )
                if r_av.status_code == 200:
                    items = r_av.json().get("data", [])
                    if items and items[0].get("imageUrl"):
                        info["avatar_url"] = items[0]["imageUrl"]
                        break
            except Exception:
                pass
            time.sleep(0.6)

        return info

    def get_note(self, user_id: str) -> str:
        acc = self.accounts.get(str(user_id))
        if not acc:
            return ""
        enc = acc.get("note_enc", "")
        if enc:
            try:
                return dpapi_decrypt(enc)
            except Exception:
                return ""
        return acc.get("note", "")

    def is_main(self, user_id: Optional[str]) -> bool:
        """Akun Utama = selalu lancar (FPS normal, tanpa batas CPU) walau Mode Hemat aktif."""
        if not user_id:
            return False
        return bool(self.accounts.get(str(user_id), {}).get("is_main", False))

    def set_main(self, user_id: str, value: bool):
        acc = self.accounts.get(str(user_id))
        if acc is not None and bool(acc.get("is_main", False)) != bool(value):
            acc["is_main"] = bool(value)
            self.save()

    def update_account_meta(self, user_id: str, tag: str, note: str) -> bool:
        uid = str(user_id)
        acc = self.accounts.get(uid)
        if not acc:
            return False
        clean_note = note.strip()
        acc["tag"] = tag.strip()
        acc["note"] = ""
        acc["note_enc"] = dpapi_encrypt(clean_note) if clean_note else ""
        self.save()
        return True

    def add_account(self, raw_cookie: str, tag: str = "", note: str = "") -> Tuple[bool, str]:
        cookie = self.extract_cookie(raw_cookie)
        if len(cookie) < 40 or not cookie.startswith("_|WARNING:"):
            return False, "Format cookie tidak valid (harus diawali _|WARNING:)."

        try:
            resp = requests.get(
                "https://users.roblox.com/v1/users/authenticated",
                headers={"Cookie": f".ROBLOSECURITY={cookie}", "User-Agent": "Roblox/WinInet"},
                timeout=10,
            )
            if resp.status_code != 200:
                return False, f"Cookie kedaluwarsa atau ditolak Roblox (HTTP {resp.status_code})."

            data = resp.json()
            uid = str(data["id"])
            username = data["name"]
            display_name = data.get("displayName", username)
            extras = self.fetch_profile_extras(uid, cookie)

            existing = self.accounts.get(uid, {})
            final_tag = tag.strip() or existing.get("tag", "")
            raw_note = note.strip()
            final_note_enc = dpapi_encrypt(raw_note) if raw_note else existing.get("note_enc", "")

            self.accounts[uid] = {
                "user_id": uid,
                "username": username,
                "display_name": display_name,
                "tag": final_tag,
                "note": "",
                "note_enc": final_note_enc,
                "robux": extras["robux"],
                "avatar_url": extras["avatar_url"],
                "cookie_enc": dpapi_encrypt(cookie),
                "is_main": bool(existing.get("is_main", False)),
                "added_at": int(time.time()),
            }
            self.save()
            return True, f"Berhasil menyimpan @{username} (ID: {uid})."
        except Exception as e:
            return False, f"Gagal memverifikasi akun: {e}"

    def refresh_all_accounts_info(self):
            for uid, acc in list(self.accounts.items()):
                cookie = self.get_cookie(uid)
                extras = self.fetch_profile_extras(uid, cookie)
                if cookie:
                    acc["robux"] = extras["robux"]
                if extras["avatar_url"]:
                    acc["avatar_url"] = extras["avatar_url"]
            self.save()

    def remove_account(self, user_id: str) -> bool:
        uid = str(user_id)
        if uid in self.accounts:
            del self.accounts[uid]
            for team_uids in self.teams.values():
                if uid in team_uids:
                    team_uids.remove(uid)
            self.save()
            return True
        return False

    def get_cookie(self, user_id: str) -> Optional[str]:
        acc = self.accounts.get(str(user_id))
        if not acc:
            return None
        try:
            return dpapi_decrypt(acc["cookie_enc"])
        except Exception:
            return None

    def get_any_valid_cookie(self) -> Optional[str]:
        for uid in self.accounts:
            c = self.get_cookie(uid)
            if c:
                return c
        return None

    def add_favorite(self, name: str, link_or_id: str, place_id: str = "", icon_url: str = "") -> dict:
        fav = {
            "id": str(int(time.time() * 1000)),
            "name": name.strip() or f"Game {place_id}",
            "link": link_or_id.strip(),
            "place_id": place_id,
            "icon_url": icon_url,
        }
        self.favorites.append(fav)
        self.save()
        return fav

    def remove_favorite(self, fav_id: str):
        self.favorites = [f for f in self.favorites if f.get("id") != fav_id]
        self.save()

    def save_team(self, team_name: str, user_ids: List[str]):
        clean_name = team_name.strip()
        if clean_name and user_ids:
            self.teams[clean_name] = [str(u) for u in user_ids]
            self.save()

    def delete_team(self, team_name: str):
        if team_name in self.teams:
            del self.teams[team_name]
            self.save()


class RobloxLauncher:
    def __init__(self, store: AccountStore, mutex_mgr: MultiInstanceManager):
        self.store = store
        self.mutex_mgr = mutex_mgr
        self.active_pids: Dict[str, int] = {}
        self.account_targets: Dict[str, dict] = {}
        self.account_launch_times: Dict[str, float] = {}
        self.custom_exe_path: Optional[str] = None
        self._stop_queue_event = threading.Event()
        # "protocol" = roblox-player:1+... (format client Roblox terbaru, langsung masuk game)
        # "legacy"   = -t tiket -j URL (format lama, cadangan)
        self.launch_style = "protocol"
        # Diisi SystemOptimizer: fn(uid) -> fn_pulihkan | None. Dipakai agar Akun Utama dibuka dengan FPS normal.
        self.pre_launch_hook: Optional[Callable[[str], Optional[Callable[[], None]]]] = None
        # Anti akun kembar: 1 akun hanya boleh 1 proses peluncuran sekaligus,
        # dan deteksi PID dijalankan bergiliran agar PID akun lain tidak tertukar.
        self._state_lock = threading.Lock()
        self._launch_lock = threading.Lock()
        self._launching: set = set()

    def forget_account(self, user_id: str):
        """Hapus akun dari pelacakan (dipakai saat ditutup manual) agar Watchdog tidak membukanya lagi."""
        uid = str(user_id)
        self.account_targets.pop(uid, None)
        self.active_pids.pop(uid, None)
        self.account_launch_times.pop(uid, None)

    def forget_pid(self, pid: int) -> Optional[str]:
        for uid, tracked in list(self.active_pids.items()):
            if tracked == pid:
                self.forget_account(uid)
                return uid
        return None

    def restart_account(self, user_id: str) -> Tuple[bool, str]:
        """Tutup lalu buka ulang 1 akun ke target game yang sama (dipakai agar FFlags/Profil FPS langsung berlaku)."""
        uid = str(user_id)
        target = self.account_targets.get(uid)
        pid = self.active_pids.get(uid)
        uname = self.store.accounts.get(uid, {}).get("username", uid)
        if not target or not pid:
            return False, f"@{uname} tidak sedang dilacak, lewati."
        # Lepas dari pelacakan dulu agar Watchdog tidak ikut membuka ulang (akun kembar)
        self.forget_account(uid)
        try:
            psutil.Process(pid).kill()
        except psutil.Error:
            pass
        time.sleep(2.0)
        return self.launch_single_account(uid, target)

    def forget_all(self):
        self.account_targets.clear()
        self.active_pids.clear()
        self.account_launch_times.clear()

    _VERSION_URL = "https://clientsettingscdn.roblox.com/v2/client-version/WindowsPlayer"

    def official_player_version(self) -> Optional[str]:
        """
        Versi Player resmi saat ini menurut server Roblox (alamat yang sama dicek client Roblox saat dibuka).
        Disimpan 5 menit (gagal jaringan: dicoba lagi setelah 1 menit, sambil memakai hasil lama).
        """
        now = time.time()
        cache = getattr(self, "_official_cache", None)  # (waktu, versi, berhasil)
        if cache and now - cache[0] < (300 if cache[2] else 60):
            return cache[1]
        ver = None
        try:
            r = requests.get(self._VERSION_URL, timeout=5)
            if r.status_code == 200:
                ver = (r.json().get("clientVersionUpload") or "").strip() or None
        except (requests.RequestException, ValueError):
            ver = None
        if ver:
            self._official_cache = (now, ver, True)
        else:
            self._official_cache = (now, cache[1] if cache else None, False)
        return self._official_cache[1]

    @staticmethod
    def registered_player_exe() -> Optional[str]:
        """Exe yang didaftarkan installer Roblox sendiri (diperbarui setiap kali Roblox update)."""
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\ROBLOX Corporation\Environments\roblox-player") as key:
                exe, _ = winreg.QueryValueEx(key, "clientExe")
            return str(exe) if exe and Path(exe).exists() else None
        except OSError:
            return None

    def pending_update_version(self) -> Optional[str]:
        """
        Versi resmi yang BELUM terpasang di PC. Selama ini terjadi, Roblox yang dibuka berikutnya menjalankan
        installer, dan installer itu menutup semua Roblox yang sedang jalan.
        """
        official = self.official_player_version()
        if not official:
            return None
        exe = Path(os.environ.get("LOCALAPPDATA", "")) / "Roblox" / "Versions" / official / "RobloxPlayerBeta.exe"
        return None if exe.exists() else official

    def find_roblox_executables(self) -> List[str]:
        found = []
        local_app = os.environ.get("LOCALAPPDATA", "")

        versions_dir = Path(local_app) / "Roblox" / "Versions"
        if versions_dir.exists():
            candidates = list(versions_dir.glob("version-*/RobloxPlayerBeta.exe"))
            # Jangan memilih dari tanggal file saja: versi yang ditarik Roblox (rollback) bisa punya tanggal
            # paling baru. Membuka exe yang bukan versi resmi membuat Roblox menjalankan installer, dan
            # installer menutup semua Roblox lain yang sedang jalan.
            official = (self.official_player_version() or "").lower()
            registered = os.path.normcase(self.registered_player_exe() or "")

            def rank(p: Path) -> int:
                if official and p.parent.name.lower() == official:
                    return 0
                if registered and os.path.normcase(str(p)) == registered:
                    return 1
                return 2

            candidates.sort(key=lambda p: (rank(p), -p.stat().st_mtime))
            found.extend(str(p) for p in candidates)

        for strap in ("Bloxstrap", "Fishstrap"):
            strap_exe = Path(local_app) / strap / f"{strap}.exe"
            if strap_exe.exists():
                found.append(str(strap_exe))

        if self.custom_exe_path and Path(self.custom_exe_path).exists():
            if self.custom_exe_path not in found:
                found.insert(0, self.custom_exe_path)

        return found

    def get_default_exe(self) -> Optional[str]:
        if self.custom_exe_path and Path(self.custom_exe_path).exists():
            return self.custom_exe_path
        exes = self.find_roblox_executables()
        return exes[0] if exes else None

    def is_account_running(self, user_id: str) -> bool:
        pid = self.active_pids.get(str(user_id))
        if not pid:
            return False
        if not psutil.pid_exists(pid):
            self.active_pids.pop(str(user_id), None)
            return False
        try:
            proc = psutil.Process(pid)
            if proc.status() == psutil.STATUS_ZOMBIE:
                self.active_pids.pop(str(user_id), None)
                return False
            return True
        except psutil.Error:
            self.active_pids.pop(str(user_id), None)
            return False

    @staticmethod
    def _post_with_csrf(session: requests.Session, url: str, json_body: Optional[dict] = None) -> requests.Response:
        resp = session.post(url, json=json_body, timeout=12)
        if resp.status_code == 403 and "x-csrf-token" in resp.headers:
            session.headers["X-CSRF-TOKEN"] = resp.headers["x-csrf-token"]
            resp = session.post(url, json=json_body, timeout=12)
        return resp

    def get_auth_ticket(self, cookie: str) -> Tuple[bool, str]:
        session = requests.Session()
        session.headers.update(
            {
                "Cookie": f".ROBLOSECURITY={cookie}",
                "Referer": "https://www.roblox.com/",
                "Origin": "https://www.roblox.com",
                "User-Agent": "Roblox/WinInet",
                "Content-Type": "application/json",
            }
        )
        for attempt in range(3):
            try:
                resp = self._post_with_csrf(
                    session, "https://auth.roblox.com/v1/authentication-ticket", json_body={}
                )
                ticket = resp.headers.get("rbx-authentication-ticket")
                if resp.status_code == 200 and ticket:
                    return True, ticket
                if resp.status_code == 429:
                    time.sleep(6 + attempt * 4)
                    continue
                if resp.status_code in (401, 403):
                    return False, "Cookie expired / tidak valid"
                return False, f"Gagal mendapatkan Auth Ticket (HTTP {resp.status_code})"
            except requests.RequestException as e:
                if attempt == 2:
                    return False, f"Error jaringan saat ambil tiket: {e}"
                time.sleep(3)
        return False, "Rate limit Roblox (429), coba naikkan jeda detik"

    def get_presence(self, user_id: str) -> Optional[int]:
        """
        Status akun menurut Roblox, dicek pakai cookie akun itu sendiri:
        0 offline, 1 online (web/menu), 2 di dalam game, 3 Studio. None = tidak bisa dicek.
        """
        cookie = self.store.get_cookie(str(user_id))
        if not cookie:
            return None
        session = requests.Session()
        session.headers.update(
            {
                "Cookie": f".ROBLOSECURITY={cookie}",
                "Referer": "https://www.roblox.com/",
                "Origin": "https://www.roblox.com",
                "Content-Type": "application/json",
            }
        )
        try:
            resp = self._post_with_csrf(
                session, "https://presence.roblox.com/v1/presence/users", json_body={"userIds": [int(user_id)]}
            )
            if resp.status_code != 200:
                return None
            return int(resp.json()["userPresences"][0]["userPresenceType"])
        except (requests.RequestException, ValueError, KeyError, IndexError, TypeError):
            return None

    def parse_game_target(
        self,
        raw_input: str,
        mode: str = "public",
        job_id: str = "",
        private_code: str = "",
        cookie_for_resolve: Optional[str] = None,
    ) -> Tuple[bool, dict]:
        text = raw_input.strip()
        if mode == "menu":
            return True, {"place_id": "0", "mode": "menu", "link_code": None, "job_id": ""}

        if mode == "follow":
            friend_id = re.sub(r"\D", "", text)
            if not friend_id:
                return False, {"error": "Masukkan User ID teman Roblox yang ingin diikuti."}
            return True, {"place_id": "0", "mode": "follow", "friend_id": friend_id, "link_code": None, "job_id": ""}

        place_id = None
        link_code = private_code.strip() or None
        if mode == "private" and link_code and ("roblox.com/" in link_code or "privateServerLinkCode=" in link_code):
            text = link_code
            link_code = None

        if "roblox.com/share" in text:
            parsed = urlparse(text)
            qs = parse_qs(parsed.query)
            share_codes = qs.get("code")
            if share_codes:
                cookie = cookie_for_resolve or self.store.get_any_valid_cookie()
                if not cookie:
                    return False, {"error": "Tidak ada cookie akun valid untuk mengurai link /share."}
                ok, resolved = self._resolve_share_link(share_codes[0], cookie)
                if not ok:
                    return False, resolved
                place_id = resolved["place_id"]
                link_code = resolved["link_code"]
                mode = "private"

        if not place_id:
            url_match = re.search(r"roblox\.com/games/(\d+)", text)
            if url_match:
                place_id = url_match.group(1)
            elif text.isdigit():
                place_id = text

        code_match = re.search(r"privateServerLinkCode=([a-zA-Z0-9_-]+)", text)
        if code_match:
            link_code = code_match.group(1)
            mode = "private"

        if not place_id:
            return False, {"error": "Place ID tidak ditemukan dari input yang diberikan."}

        if mode == "private" and not link_code:
            return False, {"error": "Kode / Link Private Server belum diisi."}
        if mode == "job" and not job_id.strip():
            return False, {"error": "Job ID server belum diisi."}

        return True, {
            "place_id": place_id,
            "mode": mode,
            "link_code": link_code,
            "job_id": job_id.strip(),
        }

    # --- API Baru: Cek Info Game, Cari Server Publik & Private Server Saya ---
    def fetch_game_metadata(self, raw_input: str) -> Tuple[bool, dict]:
        ok, target = self.parse_game_target(raw_input, mode="public")
        if not ok:
            return False, target
        place_id = target["place_id"]

        try:
            r_uni = requests.get(
                f"https://apis.roblox.com/universes/v1/places/{place_id}/universe", timeout=8
            )
            if r_uni.status_code != 200:
                return False, {"error": f"Place ID {place_id} tidak ditemukan (HTTP {r_uni.status_code})."}
            universe_id = r_uni.json().get("universeId")
            if not universe_id:
                return False, {"error": "Universe ID tidak ditemukan."}

            r_game = requests.get(
                f"https://games.roblox.com/v1/games?universeIds={universe_id}", timeout=8
            )
            game_data = {}
            if r_game.status_code == 200:
                items = r_game.json().get("data", [])
                if items:
                    game_data = items[0]

            icon_url = ""
            r_ico = requests.get(
                f"https://thumbnails.roblox.com/v1/games/icons?universeIds={universe_id}&returnPolicy=PlaceHolder&size=150x150&format=Png&isCircular=false",
                timeout=8,
            )
            if r_ico.status_code == 200:
                ico_items = r_ico.json().get("data", [])
                if ico_items and ico_items[0].get("imageUrl"):
                    icon_url = ico_items[0]["imageUrl"]

            creator = (game_data.get("creator") or {}).get("name", "Creator")
            return True, {
                "place_id": str(place_id),
                "universe_id": str(universe_id),
                "name": game_data.get("name", f"Game {place_id}"),
                "creator": creator,
                "max_players": game_data.get("maxPlayers", 0),
                "playing": game_data.get("playing", 0),
                "icon_url": icon_url,
                "link_code": target.get("link_code"),
            }
        except Exception as e:
            return False, {"error": f"Gagal mengambil info game: {e}"}

    def find_public_server(self, raw_input: str, preference: str = "Paling Sepi") -> Tuple[bool, dict]:
        ok, target = self.parse_game_target(raw_input, mode="public")
        if not ok:
            return False, target
        place_id = target["place_id"]
        sort_order = "Asc" if preference == "Paling Sepi" else "Desc"

        try:
            resp = requests.get(
                f"https://games.roblox.com/v1/games/{place_id}/servers/Public?sortOrder={sort_order}&limit=50",
                timeout=10,
            )
            if resp.status_code != 200:
                return False, {"error": f"Gagal mencari server publik (HTTP {resp.status_code})."}
            servers = resp.json().get("data", [])
            available = [
                s for s in servers if s.get("id") and s.get("playing", 0) < s.get("maxPlayers", 999)
            ]
            if not available:
                return False, {"error": "Tidak ada server publik kosong yang ditemukan saat ini."}

            if preference == "Acak":
                chosen = random.choice(available)
            else:
                chosen = available[0]

            return True, {
                "job_id": chosen["id"],
                "playing": chosen.get("playing", 0),
                "max_players": chosen.get("maxPlayers", 0),
                "ping": chosen.get("ping", 0),
            }
        except Exception as e:
            return False, {"error": f"Error jaringan saat mencari server: {e}"}

    def fetch_my_private_servers(self, raw_input: str, cookie: Optional[str] = None) -> Tuple[bool, List[dict]]:
        ok, target = self.parse_game_target(raw_input, mode="public")
        if not ok:
            return False, []
        place_id = target["place_id"]
        ck = cookie or self.store.get_any_valid_cookie()
        if not ck:
            return False, []

        try:
            resp = requests.get(
                f"https://games.roblox.com/v1/games/{place_id}/private-servers?limit=25",
                headers={"Cookie": f".ROBLOSECURITY={ck}", "User-Agent": "Roblox/WinInet"},
                timeout=10,
            )
            if resp.status_code != 200:
                return False, []
            data = resp.json().get("data", [])
            results = []
            for srv in data:
                if srv.get("active") and srv.get("accessCode"):
                    results.append(
                        {
                            "name": srv.get("name", "Private Server"),
                            "access_code": srv["accessCode"],
                            "owner": (srv.get("owner") or {}).get("name", ""),
                        }
                    )
            return True, results
        except Exception:
            return False, []

    @staticmethod
    def _build_launcher_url(target_info: dict, tracker_id: str) -> str:
        place_id = target_info["place_id"]
        mode = target_info["mode"]
        if mode == "private":
            return (
                f"https://www.roblox.com/game/PlaceLauncher.ashx?"
                f"request=RequestPrivateGame&browserTrackerId={tracker_id}"
                f"&placeId={place_id}&accessCode=&linkCode={target_info['link_code']}"
            )
        if mode == "job":
            return (
                f"https://www.roblox.com/game/PlaceLauncher.ashx?"
                f"request=RequestGameJob&browserTrackerId={tracker_id}"
                f"&placeId={place_id}&gameId={target_info['job_id']}&isPlayTogetherGame=false"
            )
        if mode == "follow":
            return (
                f"https://www.roblox.com/game/PlaceLauncher.ashx?"
                f"request=RequestFollowUser&browserTrackerId={tracker_id}"
                f"&userId={target_info['friend_id']}"
            )
        return (
            f"https://www.roblox.com/game/PlaceLauncher.ashx?"
            f"request=RequestGame&browserTrackerId={tracker_id}"
            f"&placeId={place_id}&isPlayTogetherGame=false"
        )

    def _build_protocol_uri(self, target_info: dict, ticket: str, tracker_id: str, launch_time_ms: int) -> str:
        """Format yang sama seperti tombol Play di browser (roblox-player:1+...)."""
        common_tail = [
            f"browsertrackerid:{tracker_id}",
            "robloxLocale:en_us",
            "gameLocale:en_us",
            "channel:",
        ]
        if target_info.get("mode") == "menu":
            parts = ["roblox-player:1", "launchmode:app", f"gameinfo:{ticket}", f"launchtime:{launch_time_ms}"]
            parts += common_tail
        else:
            place_url = quote(self._build_launcher_url(target_info, tracker_id), safe="")
            parts = [
                "roblox-player:1",
                "launchmode:play",
                f"gameinfo:{ticket}",
                f"launchtime:{launch_time_ms}",
                f"placelauncherurl:{place_url}",
            ]
            parts += common_tail + ["LaunchExp:InApp"]
        return "+".join(parts)

    def _resolve_share_link(self, share_code: str, cookie: str) -> Tuple[bool, dict]:
        session = requests.Session()
        session.headers.update(
            {
                "Cookie": f".ROBLOSECURITY={cookie}",
                "Referer": "https://www.roblox.com/",
                "Origin": "https://www.roblox.com",
                "User-Agent": "Roblox/WinInet",
                "Content-Type": "application/json",
            }
        )
        try:
            resp = self._post_with_csrf(
                session,
                "https://apis.roblox.com/sharelinks/v1/resolve-link",
                json_body={"linkId": share_code, "linkType": "Server"},
            )
            if resp.status_code != 200:
                return False, {"error": f"Gagal mengurai share link (HTTP {resp.status_code})"}
            data = resp.json()
            invite_data = data.get("privateServerInviteData") or {}
            place_id = invite_data.get("placeId")
            link_code = invite_data.get("linkCode")
            if not place_id or not link_code:
                return False, {"error": "Share link tidak berisi data Private Server yang valid."}
            return True, {"place_id": str(place_id), "link_code": str(link_code)}
        except requests.RequestException as e:
            return False, {"error": f"Error jaringan saat resolve link: {e}"}

    def launch_single_account(self, user_id: str, target_info: dict) -> Tuple[bool, str]:
        uid = str(user_id)
        acc = self.store.accounts.get(uid)
        if not acc:
            return False, f"Akun {uid} tidak ditemukan."

        with self._state_lock:
            if uid in self._launching:
                return False, f"@{acc['username']} sudah berjalan (sedang dalam proses dibuka)."
            if self.is_account_running(uid):
                return False, f"@{acc['username']} sudah berjalan (PID {self.active_pids.get(uid)})."
            self._launching.add(uid)

        try:
            return self._launch_single_account_inner(uid, acc, target_info)
        finally:
            with self._state_lock:
                self._launching.discard(uid)

    def _launch_single_account_inner(self, uid: str, acc: dict, target_info: dict) -> Tuple[bool, str]:
        exe_path = self.get_default_exe()
        if not exe_path:
            return False, "File RobloxPlayerBeta.exe tidak ditemukan di PC."

        ok_mutex, msg_mutex = self.mutex_mgr.enable()
        if not ok_mutex:
            return False, msg_mutex
        try:
            if self.mutex_mgr.close_idle_tray_roblox(keep_pids=self.active_pids.values()):
                time.sleep(0.5)
        except Exception:
            pass

        cookie = self.store.get_cookie(uid)
        if not cookie:
            return False, f"Gagal mendekripsi cookie @{acc['username']}."

        ok, ticket_or_err = self.get_auth_ticket(cookie)
        if not ok:
            if "Cookie expired" in ticket_or_err:
                self.store.set_login_expired(uid, True)
            return False, f"@{acc['username']}: {ticket_or_err}"
        self.store.set_login_expired(uid, False)

        tracker_id = str(random.randint(100000000000, 999999999999))
        launch_time_ms = int(time.time() * 1000)

        if self.launch_style == "protocol":
            cmd = [exe_path, self._build_protocol_uri(target_info, ticket_or_err, tracker_id, launch_time_ms)]
        else:
            cmd = [
                exe_path,
                "-t",
                ticket_or_err,
                "-b",
                tracker_id,
                f"--launchtime={launch_time_ms}",
                "--rloc",
                "en_us",
                "--gloc",
                "en_us",
            ]
            if target_info.get("mode") == "menu":
                cmd.insert(1, "--app")
            else:
                cmd.extend(["-j", self._build_launcher_url(target_info, tracker_id)])

        try:
            # Deteksi PID dijalankan bergiliran: kalau 2 akun dibuka bersamaan,
            # PID baru milik akun lain tidak akan tertukar (penyebab akun kembar).
            with self._launch_lock:
                restore_flags = None
                if self.pre_launch_hook:
                    try:
                        restore_flags = self.pre_launch_hook(uid)
                    except Exception:
                        restore_flags = None
                try:
                    known_pids = set(self.active_pids.values())
                    before_pids = set(self.mutex_mgr.get_running_roblox_pids())
                    proc = subprocess.Popen(cmd, cwd=str(Path(exe_path).parent))
                    tracked_pid = None

                    # Tunggu hingga 8 detik sampai proses game Roblox akun ini terlihat
                    for i in range(16):
                        time.sleep(0.5)
                        current_pids = set(self.mutex_mgr.get_running_roblox_pids())
                        new_pids = current_pids - before_pids - known_pids
                        children = sorted(p for p in new_pids if p != proc.pid)
                        if children:
                            # Bootstrapper (mis. Bloxstrap / updater) membuka proses anak
                            tracked_pid = children[-1]
                            break
                        if i >= 3 and proc.poll() is None and proc.pid in new_pids:
                            # RobloxPlayerBeta.exe sendiri yang menjadi proses game
                            tracked_pid = proc.pid
                            break

                    # Verifikasi ekstra (lebih lama jika FFlags diganti sementara, agar sempat dibaca Roblox)
                    time.sleep(3.0 if restore_flags else 1.0)
                finally:
                    if restore_flags:
                        restore_flags()
            if not tracked_pid or not psutil.pid_exists(tracked_pid):
                exit_code = proc.poll()
                return False, f"@{acc['username']} langsung tertutup setelah dibuka (Exit code: {exit_code})."

            self.active_pids[uid] = tracked_pid
            self.account_targets[uid] = dict(target_info)
            self.account_launch_times[uid] = time.time()
            return True, f"@{acc['username']} diluncurkan (PID: {tracked_pid})."
        except Exception as e:
            return False, f"Gagal menjalankan proses Roblox untuk @{acc['username']}: {e}"

    def launch_queue(
        self,
        user_ids: List[str],
        target_info: dict,
        delay_seconds: float = 5.0,
        wave_size: int = 0,
        wave_pause_sec: float = 14.0,
        on_wave_finished: Optional[Callable[[], None]] = None,
        on_progress: Optional[Callable[[int, int, str], None]] = None,
    ):
        self._stop_queue_event.clear()
        total = len(user_ids)
        failed_names: List[str] = []
        skipped_names: List[str] = []

        for idx, uid in enumerate(user_ids, start=1):
            if self._stop_queue_event.is_set():
                if on_progress:
                    on_progress(idx - 1, total, "Antrean dibatalkan.")
                break

            ok, msg = self.launch_single_account(uid, target_info)
            if not ok:
                uname = self.store.accounts.get(str(uid), {}).get("username", str(uid))
                if "sudah berjalan" in msg:
                    skipped_names.append(f"@{uname}")
                else:
                    failed_names.append(f"@{uname}")

            if on_progress:
                on_progress(idx, total, msg)

            if ok and idx < total:
                is_wave_end = (wave_size > 0) and (idx % wave_size == 0)
                if is_wave_end:
                    if on_progress:
                        on_progress(idx, total, f"Gelombang selesai, mengoptimalkan RAM & layar ({int(wave_pause_sec)}s)...")
                    time.sleep(3.0)
                    if on_wave_finished:
                        on_wave_finished()
                    rem = max(0.0, wave_pause_sec - 3.0)
                else:
                    rem = max(0.0, delay_seconds - 1.8)

                for _ in range(int(rem * 10)):
                    if self._stop_queue_event.is_set():
                        break
                    time.sleep(0.1)

        if on_wave_finished:
            time.sleep(2.5)
            on_wave_finished()

        if on_progress:
            started = total - len(failed_names) - len(skipped_names)
            parts = [f"Selesai: {started}/{total} baru jalan"]
            if skipped_names:
                parts.append(f"Sudah aktif: {', '.join(skipped_names)}")
            if failed_names:
                parts.append(f"Gagal: {', '.join(failed_names)}")
            on_progress(total, total, " · ".join(parts))    

    
    def stop_queue(self):
        self._stop_queue_event.set()