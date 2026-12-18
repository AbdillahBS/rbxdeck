"""Tampilan bahasa Inggris: setiap teks di index.html punya terjemahan, dan pola teks dinamis menghasilkan English."""
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from html.parser import HTMLParser

from tests import helpers

WEBUI = os.path.join(helpers.APP_DIR, "webui")
NODE = shutil.which("node")

# Teks yang sama di kedua bahasa (nama, singkatan, tombol F, dll.)
SAME = {"RbxDeck", "MULTI · AFK SUITE", "● LIVE", "LIVE", "RAM Roblox", "0 MB", "0 · 0 MB", "RAM MB", "Private Server",
        "Keyboard", "Loop ∞", "ms", "Normal", "Mini", "Error 277 / 268 / DC", "https://discord.com/api/webhooks/...",
        "Macro Recorder & Auto Click", "RAM ROBLOX", "ULT", "Tes Anti-Kick", "Max 85%", "Max 80%", "Max 70%",
        "Bulk Cookies", "Ultimate", "Online", "Rejoin", "Error", "AFK Off", "+ Akun", "EN", "Switch to English"}


class _Texts(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.items, self.skip = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.skip += 1
        for k, v in attrs:
            if k in ("placeholder", "title") and v and re.search("[A-Za-z]{2}", v):
                self.items.append(v.strip())

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self.skip -= 1

    def handle_data(self, d):
        d = " ".join(d.split())
        if not self.skip and re.search("[A-Za-z]{2}", d):
            self.items.append(d)


def run_lookup(texts):
    with open(os.path.join(WEBUI, "i18n.js"), encoding="utf-8") as f:
        src = f.read()
    js = ("const window = { addEventListener() {} };\n" + src
          + "\nconst input = JSON.parse(require('fs').readFileSync(0, 'utf8'));"
          + "\nprocess.stdout.write(JSON.stringify(input.map(t => I18N.lookup(t))));")
    with tempfile.TemporaryDirectory() as d:
        script = os.path.join(d, "cek_i18n.js")
        with open(script, "w", encoding="utf-8") as f:
            f.write(js)
        out = subprocess.run([NODE, script], input=json.dumps(texts), capture_output=True, text=True,
                             encoding="utf-8", timeout=30)
    if out.returncode:
        raise AssertionError(out.stderr)
    return json.loads(out.stdout)


@unittest.skipUnless(NODE, "node.js tidak ada")
class I18nTest(unittest.TestCase):
    def test_every_static_text_translated(self):
        p = _Texts()
        with open(os.path.join(WEBUI, "index.html"), encoding="utf-8") as f:
            p.feed(f.read())
        texts = sorted({t for t in p.items if t not in SAME})
        missing = [t for t, r in zip(texts, run_lookup(texts)) if r is None]
        self.assertEqual(missing, [], "teks di index.html tanpa terjemahan (tambahkan ke webui/i18n.js)")

    def test_dynamic_patterns(self):
        cases = {
            "[2/5] @tes diluncurkan (PID: 123).": "[2/5] @tes launched (PID: 123).",
            "@abc putus (kode 279, server tidak merespons). Masuk ulang dalam 35 detik...":
                "@abc disconnected (code 279, server not responding). Rejoining in 35 seconds...",
            "3 akun dimasukkan lagi satu per satu.": "3 accounts are rejoining one by one.",
            "1 akun baru, 2 akun sudah ada.": "1 new accounts, 2 accounts already here.",
            "Selamat malam, siap gas?": "Good evening, ready to go?",
            "Irit 2/4 akun — akun baru diatur ±15 detik setelah terbuka":
                "Saver 2/4 accounts — new accounts are set ±15 s after opening",
            "· masuk lagi otomatis + Anti-Kick tiap 8 menit": "· auto-rejoin + Anti-Kick every 8 min",
            "Jaga AFK aktif": "AFK Guard on",
        }
        got = run_lookup(list(cases))
        for (src, want), out in zip(cases.items(), got):
            self.assertEqual(out, want, src)
        self.assertEqual(run_lookup(["@namaakun", "12:30", "Teks yang tidak dikenal sama sekali"]), [None, None, None])


if __name__ == "__main__":
    unittest.main()
