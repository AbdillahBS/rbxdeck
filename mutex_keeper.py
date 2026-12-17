"""
Penjaga kunci multi-akun RbxDeck: proses kecil terpisah yang memegang ROBLOX_singletonMutex.

Kenapa terpisah: setiap client Roblox terus menunggu kunci ini. Begitu kunci lepas (RbxDeck ditutup
atau crash), satu client mengambilnya lalu memberi sinyal, dan semua client Roblox lain menutup diri.
Penjaga ini tetap hidup setelah RbxDeck ditutup, dan baru melepas kunci setelah tidak ada Roblox
yang jalan dan tidak ada RbxDeck yang memakainya.

Kode keluar: 0 = selesai normal / sudah ada penjaga lain, 2 = kunci sudah dipegang Roblox, 3 = gagal.
"""
import ctypes
import sys
import time
from ctypes import wintypes

import psutil

ROBLOX_MUTEX = "ROBLOX_singletonMutex"
ROBLOX_EVENT = "ROBLOX_singletonEvent"
KEEPER_NAME = "Local\\RbxDeck_MutexKeeper"   # ada = penjaga hidup dan memegang kunci
CLIENT_NAME = "Local\\RbxDeck_MutexClient"   # ada = minimal 1 RbxDeck masih memakai penjaga
SYNCHRONIZE = 0x00100000
ERROR_ALREADY_EXISTS = 183
IDLE_CHECKS = 3                              # x 2 detik tanpa Roblox & tanpa RbxDeck, baru berhenti

k32 = ctypes.WinDLL("kernel32", use_last_error=True)
k32.CreateMutexW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR]
k32.CreateMutexW.restype = wintypes.HANDLE
k32.CreateEventW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR]
k32.CreateEventW.restype = wintypes.HANDLE
k32.OpenMutexW.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR]
k32.OpenMutexW.restype = wintypes.HANDLE
k32.ReleaseMutex.argtypes = [wintypes.HANDLE]
k32.CloseHandle.argtypes = [wintypes.HANDLE]


def name_exists(name: str) -> bool:
    h = k32.OpenMutexW(SYNCHRONIZE, False, name)
    if h:
        k32.CloseHandle(h)
        return True
    return False


def roblox_running() -> bool:
    for p in psutil.process_iter(["name"]):
        try:
            if (p.info["name"] or "").lower() == "robloxplayerbeta.exe":
                return True
        except psutil.Error:
            pass
    return False


def main() -> int:
    if name_exists(KEEPER_NAME):
        return 0
    lock = k32.CreateMutexW(None, True, ROBLOX_MUTEX)
    err = ctypes.get_last_error()
    if not lock:
        return 3
    if err == ERROR_ALREADY_EXISTS:
        k32.CloseHandle(lock)
        return 2
    event = k32.CreateEventW(None, True, False, ROBLOX_EVENT)
    me = k32.CreateMutexW(None, False, KEEPER_NAME)

    idle = 0
    while idle < IDLE_CHECKS:
        time.sleep(2.0)
        idle = 0 if (name_exists(CLIENT_NAME) or roblox_running()) else idle + 1

    if me:
        k32.CloseHandle(me)
    k32.ReleaseMutex(lock)
    k32.CloseHandle(lock)
    if event:
        k32.CloseHandle(event)
    return 0


if __name__ == "__main__":
    sys.exit(main())
