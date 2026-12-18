"""Update sekali klik: unduh + cek SHA-256 + tolak zip berbahaya, pasang tanpa menyentuh data, balik ke versi lama kalau gagal."""
import functools
import hashlib
import http.server
import shutil
import subprocess
import tempfile
import threading
import time
import unittest
import zipfile
from pathlib import Path

from tests import helpers  # noqa: F401
import updater as U

STUB_EXE = r"C:\Windows\System32\rundll32.exe"   # exe kecil yang langsung keluar, menyamar sebagai RbxDeck.exe


def make_build(folder: Path, ver: str):
    (folder / "_internal").mkdir(parents=True)
    shutil.copy(STUB_EXE, folder / "RbxDeck.exe")
    (folder / "_internal" / "versi.txt").write_text(ver)


def make_zip(path: Path, src: Path, extra=None):
    with zipfile.ZipFile(path, "w") as z:
        for f in src.rglob("*"):
            if f.is_file():
                z.write(f, "RbxDeck/" + f.relative_to(src).as_posix())
        z.writestr("RbxDeck/BACA DULU.txt", "baca")
        if extra:
            z.writestr(extra, "x")


def wait_result(folder: Path, timeout=90) -> str:
    f = folder / U.RESULT_FILE
    end = time.time() + timeout
    while time.time() < end and not f.exists():
        time.sleep(0.5)
    time.sleep(0.5)
    return f.read_text(encoding="utf-8-sig").strip() if f.exists() else ""


def data_hashes(folder: Path) -> dict:
    skip = {"RbxDeck.exe", U.RESULT_FILE, "BACA DULU.txt"}
    return {p.relative_to(folder).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in folder.rglob("*") if p.is_file() and "_internal" not in p.parts and p.name not in skip}


class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


class UpdaterTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.tmp.name)
        web = cls.root / "web"
        web.mkdir()
        newb = cls.root / "newbuild" / "RbxDeck"
        make_build(newb, "BARU")
        make_zip(web / "RbxDeck-Windows.zip", newb)
        make_zip(web / "Jahat.zip", newb, extra="../keluar.txt")
        cls.sha = hashlib.sha256((web / "RbxDeck-Windows.zip").read_bytes()).hexdigest()
        cls.bad_sha = hashlib.sha256((web / "Jahat.zip").read_bytes()).hexdigest()
        handler = functools.partial(_QuietHandler, directory=str(web))
        cls.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.info_url = f"http://127.0.0.1:{cls.srv.server_address[1]}/info.json"
        cls.stage = cls.root / "stage"

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()
        cls.tmp.cleanup()

    def stage_err(self, info) -> str:
        try:
            U.download_and_stage(info, self.info_url, "t", stage_root=self.stage)
        except U.UpdateError as e:
            return str(e)
        return ""

    def test_download_checks(self):
        self.assertIn("SHA-256", self.stage_err({"file": "RbxDeck-Windows.zip"}))
        self.assertIn("Nama file", self.stage_err({"file": "../x.zip", "sha256": self.sha}))
        self.assertIn("tidak cocok", self.stage_err({"file": "RbxDeck-Windows.zip", "sha256": "0" * 64}))
        self.assertIn("tidak sesuai", self.stage_err({"file": "Jahat.zip", "sha256": self.bad_sha}))
        self.assertFalse((self.stage / "keluar.txt").exists())
        self.assertFalse((self.root / "keluar.txt").exists())
        self.assertIn("HTTP 404", self.stage_err({"file": "Tidakada.zip", "sha256": self.sha}))

    def test_install_keeps_data_and_rollback(self):
        prog = []
        staged = U.download_and_stage({"file": "RbxDeck-Windows.zip", "sha256": self.sha}, self.info_url, "t",
                                      on_progress=prog.append, stage_root=self.stage)
        self.assertEqual((staged / "_internal" / "versi.txt").read_text(), "BARU")
        self.assertEqual(prog[-1], 100)
        self.assertEqual(prog, sorted(prog))

        dst = self.root / "Program RbxDeck (spasi)"
        make_build(dst, "LAMA")
        for name, text in {"accounts.json": '{"accounts":{}}', "rbxdeck_hemat.json": "{}", "rbxdeck_notif.json": "{}",
                           "rbxdeck_session.json": "{}", "rbxdeck_stats.json": "{}", "romanager.log": "log"}.items():
            (dst / name).write_text(text)
        (dst / "macros").mkdir()
        (dst / "macros" / "m1.json").write_text("[]")
        before = data_hashes(dst)
        # "RbxDeck lama" dari folder ini masih jalan sebentar: penginstal harus menunggu
        old_app = subprocess.Popen([str(dst / "RbxDeck.exe")], creationflags=0x08000000)
        U.launch_installer(staged, dst, "9.9", stage_root=self.stage)
        self.assertEqual(wait_result(dst), "ok 9.9")
        old_app.wait(10)
        self.assertEqual((dst / "_internal" / "versi.txt").read_text(), "BARU")
        self.assertEqual(data_hashes(dst), before)
        time.sleep(2)
        self.assertFalse((dst / "_update_old").exists())
        self.assertEqual(U.read_result(dst), "ok 9.9")
        self.assertFalse((dst / U.RESULT_FILE).exists())

        broken = self.root / "broken" / "RbxDeck"
        (broken / "_internal").mkdir(parents=True)
        (broken / "_internal" / "versi.txt").write_text("RUSAK")
        (dst / "_internal" / "versi.txt").write_text("LAMA2")
        U.launch_installer(broken, dst, "9.9", stage_root=self.stage)
        self.assertTrue(wait_result(dst).startswith("gagal"))
        self.assertTrue((dst / "RbxDeck.exe").is_file())
        self.assertEqual((dst / "_internal" / "versi.txt").read_text(), "LAMA2")


if __name__ == "__main__":
    unittest.main()
