"""Cadangan akun: dikunci kata sandi, dibuka di 'laptop lain', digabung tanpa menimpa yang masih bagus."""
import base64
import json
import os
import tempfile
import unittest

from tests import helpers  # noqa: F401
import account_backup as ab
from core_launcher import AccountStore, dpapi_encrypt

COOKIE_A = "_|WARNING:-DO-NOT-SHARE-THIS.--palsu-untuk-tes-AAAAAAAAAAAAAAAAAAAAAAAA"
COOKIE_B = "_|WARNING:-DO-NOT-SHARE-THIS.--palsu-untuk-tes-BBBBBBBBBBBBBBBBBBBBBBBB"
COOKIE_NEW = "_|WARNING:-DO-NOT-SHARE-THIS.--palsu-untuk-tes-BARUBARUBARUBARUBARUBARU"


def read(path, binary=False):
    with open(path, "rb" if binary else "r", **({} if binary else {"encoding": "utf-8"})) as f:
        return f.read()


def make_store(path, accounts=None, favorites=None, teams=None):
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"accounts": accounts or {}, "favorites": favorites or [], "teams": teams or {}}, f)
    return AccountStore(path)


class BackupTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = self.tmp.name
        self.src = make_store(os.path.join(self.d, "src.json"), {
            "1": {"user_id": "1", "username": "satu", "tag": "farm", "cookie_enc": dpapi_encrypt(COOKIE_A),
                  "note_enc": dpapi_encrypt("catatan rahasia"), "is_main": True},
            "2": {"user_id": "2", "username": "dua", "cookie_enc": dpapi_encrypt(COOKIE_B)},
            "3": {"user_id": "3", "username": "rusak", "cookie_enc": "bukan-dpapi"},
        }, [{"id": "f1", "name": "Game A", "link": "https://www.roblox.com/games/1", "place_id": "1"}],
            {"Tim": ["1", "2", "3"]})
        self.file = os.path.join(self.d, "cadangan" + ab.EXT)

    def tearDown(self):
        self.tmp.cleanup()

    def export(self, pw="sandi123"):
        return ab.export_backup(self.src, self.file, pw, "9.9")

    def test_password_rules(self):
        ok, msg, _ = self.export("12345")
        self.assertFalse(ok)
        self.assertFalse(os.path.exists(self.file))

    def test_file_has_no_plain_secrets(self):
        ok, msg, n = self.export()
        self.assertTrue(ok, msg)
        self.assertEqual(n, 2)
        self.assertIn("@rusak", msg)                       # cookie tak terbaca dilaporkan
        raw = read(self.file, True)
        for secret in (b"WARNING", b"catatan rahasia", b"satu", b"roblox.com"):
            self.assertNotIn(secret, raw)
        self.assertFalse(os.path.exists(self.file + ".tmp"))

    def test_wrong_password_and_tamper(self):
        self.export()
        ok, msg = ab.read_backup(self.file, "salah123")
        self.assertFalse(ok)
        self.assertIn("Kata sandi salah", msg)
        box = json.loads(read(self.file))
        data = bytearray(base64.b64decode(box["data"]))
        data[5] ^= 1
        box["data"] = base64.b64encode(bytes(data)).decode()
        with open(self.file, "w", encoding="utf-8") as f:
            json.dump(box, f)
        self.assertFalse(ab.read_backup(self.file, "sandi123")[0])
        with open(self.file, "w", encoding="utf-8") as f:
            f.write('{"hello": 1}')
        self.assertIn("bukan file cadangan", ab.read_backup(self.file, "sandi123")[1])
        self.assertFalse(ab.read_backup(os.path.join(self.d, "tidak-ada.rbxdeck"), "x")[0])

    def test_restore_to_new_laptop(self):
        self.export()
        ok, payload = ab.read_backup(self.file, "sandi123")
        self.assertTrue(ok, payload)
        dst = make_store(os.path.join(self.d, "dst.json"))
        r = ab.import_payload(dst, payload)
        self.assertEqual((r["added"], r["updated"], r["kept"]), (2, 0, 0))
        self.assertEqual(dst.get_cookie("1"), COOKIE_A)
        self.assertEqual(dst.get_note("1"), "catatan rahasia")
        self.assertTrue(dst.accounts["1"]["is_main"])
        self.assertEqual(dst.accounts["1"]["tag"], "farm")
        self.assertEqual(dst.teams, {"Tim": ["1", "2"]})   # akun rusak tidak ikut ke tim
        self.assertEqual(len(dst.favorites), 1)
        saved = json.loads(read(os.path.join(self.d, "dst.json")))
        self.assertNotIn("WARNING", json.dumps(saved))        # disimpan terkunci DPAPI lagi

    def test_merge_keeps_good_local_and_fixes_bad(self):
        self.export()
        payload = ab.read_backup(self.file, "sandi123")[1]
        dst = make_store(os.path.join(self.d, "dst.json"), {
            "1": {"user_id": "1", "username": "satu", "cookie_enc": dpapi_encrypt(COOKIE_NEW), "is_main": False},
            "2": {"user_id": "2", "username": "dua", "cookie_enc": dpapi_encrypt(COOKIE_NEW), "login_expired": True},
            "7": {"user_id": "7", "username": "tujuh", "cookie_enc": dpapi_encrypt(COOKIE_NEW)},
        }, [{"id": "x", "name": "Sama", "link": "https://www.roblox.com/games/1"}], {"Tim": ["7"]})
        r = ab.import_payload(dst, payload)
        self.assertEqual((r["added"], r["updated"], r["kept"]), (0, 1, 1))
        self.assertEqual(dst.get_cookie("1"), COOKIE_NEW)        # cookie lokal yang masih bagus dipertahankan
        self.assertFalse(dst.accounts["1"]["is_main"])            # pilihan lokal dipertahankan
        self.assertEqual(dst.get_note("1"), "catatan rahasia")    # catatan kosong dilengkapi
        self.assertEqual(dst.get_cookie("2"), COOKIE_B)          # yang perlu login ulang diganti
        self.assertNotIn("login_expired", dst.accounts["2"])
        self.assertIn("7", dst.accounts)                          # akun lain tidak dihapus
        self.assertEqual(len(dst.favorites), 1)                   # favorit kembar tidak didobel
        self.assertEqual(dst.teams["Tim"], ["7", "1", "2"])
        self.assertEqual(r["restored"], ["2"])
        self.assertIn("1 akun diperbarui", ab.summary_text(r))

    def test_bad_items_ignored(self):
        payload = {"accounts": [{"user_id": "abc", "cookie": COOKIE_A}, {"user_id": "5", "cookie": "bukan"},
                                "aneh"], "favorites": ["x", {"link": ""}], "teams": {"T": "bukan-list"}}
        dst = make_store(os.path.join(self.d, "dst.json"))
        r = ab.import_payload(dst, payload)
        self.assertEqual(dst.accounts, {})
        self.assertEqual(r["added"] + r["favorites"] + r["teams"], 0)


if __name__ == "__main__":
    unittest.main()
