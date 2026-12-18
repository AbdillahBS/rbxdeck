"""Update sekali klik untuk versi exe.

Alur:
1. Download zip rilis yang disebut di info.json, cek SHA-256-nya.
2. Ekstrak ke folder sementara (%TEMP%\\RbxDeck_update).
3. Jalankan skrip pemasang kecil (PowerShell) lalu RbxDeck menutup diri. Skrip menunggu semua
   RbxDeck.exe dari folder ini selesai, memindahkan RbxDeck.exe & _internal lama ke _update_old,
   menyalin yang baru, lalu membuka RbxDeck lagi. Kalau gagal, file lama dikembalikan.

Akun, setelan, log dan macro tidak tersentuh: zip rilis memang tidak berisi file-file itu, dan
yang diganti hanya RbxDeck.exe, _internal dan "BACA DULU.txt".
"""
import hashlib
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from typing import Callable, Optional
import zipfile

import requests

RESULT_FILE = "rbxdeck_update_result.txt"
STAGE_DIR = Path(tempfile.gettempdir()) / "RbxDeck_update"
RE_ZIP_NAME = re.compile(r"^[\w.-]+\.zip$")

CREATE_NO_WINDOW = 0x08000000   # PowerShell butuh konsol: DETACHED_PROCESS membuatnya tidak jalan
CREATE_NEW_PROCESS_GROUP = 0x00000200

INSTALL_PS1 = r"""param([string]$Src, [string]$Dst, [string]$Version)
$exe = Join-Path $Dst 'RbxDeck.exe'
$result = Join-Path $Dst 'rbxdeck_update_result.txt'
function Write-Result($text) { Set-Content -LiteralPath $result -Value $text -Encoding UTF8 }
function Test-Ours($p) {
  try { return ([IO.Path]::GetFullPath($p.Path) -ieq [IO.Path]::GetFullPath($exe)) } catch { return $false }
}

# 1) Tunggu RbxDeck (termasuk penjaga multi-akun) dari folder ini selesai
$deadline = (Get-Date).AddSeconds(60)
while ((Get-Date) -lt $deadline) {
  $left = @(Get-Process -Name RbxDeck -ErrorAction SilentlyContinue | Where-Object { Test-Ours $_ })
  if ($left.Count -eq 0) { break }
  Start-Sleep -Milliseconds 500
}
Get-Process -Name RbxDeck -ErrorAction SilentlyContinue | Where-Object { Test-Ours $_ } |
  Stop-Process -Force -ErrorAction SilentlyContinue
Start-Sleep -Milliseconds 800

# 2) Ganti file program; data di samping exe tidak disentuh
$bak = Join-Path $Dst '_update_old'
$ok = $false
try {
  if (Test-Path -LiteralPath $bak) { Remove-Item -LiteralPath $bak -Recurse -Force -ErrorAction Stop }
  New-Item -ItemType Directory -Path $bak -ErrorAction Stop | Out-Null
  foreach ($n in @('_internal', 'RbxDeck.exe')) {
    $p = Join-Path $Dst $n
    if (Test-Path -LiteralPath $p) {
      $moved = $false
      for ($i = 0; $i -lt 20 -and -not $moved; $i++) {
        try { Move-Item -LiteralPath $p -Destination $bak -ErrorAction Stop; $moved = $true }
        catch { Start-Sleep -Milliseconds 500 }
      }
      if (-not $moved) { throw "file masih dipakai: $n" }
    }
  }
  Get-ChildItem -LiteralPath $Src -Force | ForEach-Object {
    Copy-Item -LiteralPath $_.FullName -Destination $Dst -Recurse -Force -ErrorAction Stop
  }
  if (-not (Test-Path -LiteralPath $exe)) { throw 'RbxDeck.exe baru tidak ditemukan' }
  $ok = $true
  Write-Result "ok $Version"
} catch {
  # Kembalikan versi lama supaya RbxDeck tetap bisa dibuka
  foreach ($n in @('_internal', 'RbxDeck.exe')) {
    $old = Join-Path $bak $n
    $cur = Join-Path $Dst $n
    if (Test-Path -LiteralPath $old) {
      if (Test-Path -LiteralPath $cur) { Remove-Item -LiteralPath $cur -Recurse -Force -ErrorAction SilentlyContinue }
      Move-Item -LiteralPath $old -Destination $Dst -ErrorAction SilentlyContinue
    }
  }
  Write-Result ("gagal " + $_.Exception.Message)
}
if ($ok) { Remove-Item -LiteralPath $bak -Recurse -Force -ErrorAction SilentlyContinue }

# 3) Buka RbxDeck lagi
if (Test-Path -LiteralPath $exe) { Start-Process -FilePath $exe -WorkingDirectory $Dst }
"""


class UpdateError(Exception):
    pass


def zip_url(info_url: str, file_name: str) -> str:
    if not RE_ZIP_NAME.match(file_name or ""):
        raise UpdateError("Nama file update di website tidak dikenali.")
    return info_url.rsplit("/", 1)[0] + "/" + file_name


def download_and_stage(info: dict, info_url: str, user_agent: str,
                       on_progress: Optional[Callable[[int], None]] = None,
                       stage_root: Path = STAGE_DIR) -> Path:
    """Download + cek SHA-256 + ekstrak. Mengembalikan folder berisi RbxDeck.exe & _internal baru."""
    sha_expected = str(info.get("sha256") or "").lower()
    if not re.fullmatch(r"[0-9a-f]{64}", sha_expected):
        raise UpdateError("Info update tidak punya SHA-256, update otomatis dibatalkan demi keamanan.")
    url = zip_url(info_url, str(info.get("file") or ""))

    shutil.rmtree(stage_root, ignore_errors=True)
    stage_root.mkdir(parents=True, exist_ok=True)
    zip_path = stage_root / "update.zip"

    sha = hashlib.sha256()
    try:
        with requests.get(url, stream=True, timeout=30, headers={"User-Agent": user_agent}) as r:
            if r.status_code != 200:
                raise UpdateError(f"Download gagal (HTTP {r.status_code}).")
            total = int(r.headers.get("Content-Length") or 0) or int(info.get("size_bytes") or 0)
            done, last_pct = 0, -1
            with open(zip_path, "wb") as f:
                for chunk in r.iter_content(256 * 1024):
                    if not chunk:
                        continue
                    f.write(chunk)
                    sha.update(chunk)
                    done += len(chunk)
                    pct = int(done * 100 / total) if total else 0
                    if on_progress and pct != last_pct:
                        last_pct = pct
                        on_progress(min(pct, 100))
    except requests.RequestException as exc:
        raise UpdateError(f"Download terputus: {exc.__class__.__name__}. Cek internet lalu coba lagi.") from exc

    if sha.hexdigest() != sha_expected:
        raise UpdateError("File update tidak cocok dengan SHA-256 di website (rusak saat download). Coba lagi.")

    out = stage_root / "new"
    try:
        with zipfile.ZipFile(zip_path) as z:
            for name in z.namelist():
                parts = Path(name).parts
                if not name.startswith("RbxDeck/") or ".." in parts or Path(name).is_absolute():
                    raise UpdateError("Isi zip update tidak sesuai.")
            z.extractall(out)
    except zipfile.BadZipFile as exc:
        raise UpdateError("Zip update rusak. Coba lagi.") from exc
    staged = out / "RbxDeck"
    if not (staged / "RbxDeck.exe").is_file() or not (staged / "_internal").is_dir():
        raise UpdateError("Zip update tidak lengkap.")
    zip_path.unlink(missing_ok=True)
    return staged


def launch_installer(staged: Path, install_dir: Path, version: str, stage_root: Path = STAGE_DIR) -> None:
    """Jalankan pemasang di proses terpisah. Setelah ini RbxDeck harus menutup diri."""
    ps1 = stage_root / "pasang_update.ps1"
    ps1.write_text(INSTALL_PS1, encoding="utf-8-sig")
    subprocess.Popen(
        ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-WindowStyle", "Hidden",
         "-File", str(ps1), "-Src", str(staged), "-Dst", str(install_dir), "-Version", version],
        cwd=str(stage_root), creationflags=CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP, close_fds=True,
    )


def read_result(install_dir: Path) -> Optional[str]:
    """Hasil update terakhir ('ok 1.3' / 'gagal ...'), lalu file hasil & folder sementara dibersihkan."""
    f = install_dir / RESULT_FILE
    try:
        text = f.read_text(encoding="utf-8-sig").strip()
    except OSError:
        return None
    try:
        f.unlink()
    except OSError:
        pass
    shutil.rmtree(STAGE_DIR, ignore_errors=True)
    shutil.rmtree(install_dir / "_update_old", ignore_errors=True)
    return text or None
