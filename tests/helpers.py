"""Bahan bersama untuk tes: folder aplikasi di sys.path + pengganti store / peluncur / jendela.

Tidak ada tes yang membuka Roblox, menyentuh accounts.json asli, atau mengirim apa pun ke internet.
"""
import os
import sys

APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if APP_DIR not in sys.path:
    sys.path.insert(0, APP_DIR)


class FakeStore:
    def __init__(self, names: dict):
        self.accounts = {uid: {"user_id": uid, "username": n} for uid, n in names.items()}
        self.on_change = None

    def get_cookie(self, uid):
        return "_|WARNING:palsu"

    def set_login_expired(self, uid, expired):
        acc = self.accounts.get(uid)
        if acc is None or bool(acc.get("login_expired")) == bool(expired):
            return False
        if expired:
            acc["login_expired"] = True
        else:
            acc.pop("login_expired", None)
        return True

    def check_cookie(self, uid):
        return True


class FakeMutex:
    def close_existing_roblox(self):
        return 0


class FakeLauncher:
    def __init__(self):
        self.account_targets = {}
        self.active_pids = {}
        self.account_launch_times = {}
        self._launching = set()
        self.launched = []
        self.mutex_mgr = FakeMutex()
        self.launch_result = (True, "diluncurkan (palsu)")

    def launch_single_account(self, uid, target):
        self.launched.append((uid, dict(target)))
        return self.launch_result

    def forget_account(self, uid):
        self.account_targets.pop(uid, None)
        self.active_pids.pop(uid, None)

    def is_account_running(self, uid):
        return uid in self.active_pids


class FakeWinMgr:
    input_lock = None

    def rename_all_windows(self):
        pass

    def get_roblox_windows(self):
        return []
