@echo off
rem Membuat RbxDeck.exe (versi satu folder) dari web_main.py.
rem Hasil: dist\RbxDeck\RbxDeck.exe - data akun & setelan disimpan di folder yang sama dengan exe.
rem Data di samping exe lama (akun, setelan, macro, log) diamankan dulu lalu dikembalikan.
cd /d "%~dp0"
set PY=python
if exist ".venv\Scripts\python.exe" set PY=.venv\Scripts\python.exe
set OUT=dist\RbxDeck
set BAK=_rbxdeck_data_backup

%PY% -m PyInstaller --version >nul 2>&1
if errorlevel 1 (
  echo PyInstaller belum terpasang. Pasang dulu dengan:
  echo     %PY% -m pip install pyinstaller
  pause
  exit /b 1
)

tasklist /fi "imagename eq RbxDeck.exe" 2>nul | find /i "RbxDeck.exe" >nul
if not errorlevel 1 (
  echo RbxDeck.exe masih jalan. Tutup RbxDeck dan semua Roblox dulu, lalu jalankan file ini lagi.
  pause
  exit /b 1
)

rem 1) Amankan data exe lama. Kalau folder cadangan sudah ada (build sebelumnya terputus), pakai yang itu.
if exist "%BAK%" (
  echo Memakai cadangan data dari build sebelumnya: %BAK%
) else (
  mkdir "%BAK%"
  for %%F in (accounts.json rbxdeck_hemat.json rbxdeck_notif.json rbxdeck_session.json rbxdeck_stats.json rbxdeck_ui.json romanager.log .rbxdeck_bisu) do (
    if exist "%OUT%\%%F" copy /y "%OUT%\%%F" "%BAK%\%%F" >nul
  )
  if exist "%OUT%\macros" xcopy /e /i /q /y "%OUT%\macros" "%BAK%\macros" >nul
)

rem 2) Build (folder dist\RbxDeck dihapus lalu dibuat ulang oleh PyInstaller)
%PY% -m PyInstaller --noconfirm --clean --onedir --windowed --name RbxDeck ^
  --specpath build --icon "%~dp0webui\img\rbxdeck.ico" --add-data "%~dp0webui;webui" ^
  --hidden-import mutex_keeper ^
  --hidden-import web_login --hidden-import overlay_notice --hidden-import account_backup web_main.py
set BUILD_ERR=%errorlevel%

rem 3) Kembalikan data exe lama (dilakukan juga kalau build gagal)
if not exist "%OUT%" mkdir "%OUT%"
for %%F in (accounts.json rbxdeck_hemat.json rbxdeck_notif.json rbxdeck_session.json rbxdeck_stats.json rbxdeck_ui.json romanager.log .rbxdeck_bisu) do (
  if exist "%BAK%\%%F" copy /y "%BAK%\%%F" "%OUT%\%%F" >nul
)
if exist "%BAK%\macros" xcopy /e /i /q /y "%BAK%\macros" "%OUT%\macros" >nul
if exist "%OUT%\accounts.json" (
  rmdir /s /q "%BAK%"
) else (
  if exist "%BAK%\accounts.json" (
    echo PERINGATAN: data belum terpasang. Cadangan tetap disimpan di folder %BAK%
  ) else (
    rmdir /s /q "%BAK%"
  )
)

if not "%BUILD_ERR%"=="0" (
  echo Build gagal. Lihat pesan di atas. Data lama tidak hilang.
  pause
  exit /b 1
)

rem 4) Exe baru pertama kali: salin data dari folder proyek kalau di samping exe belum ada
for %%F in (accounts.json rbxdeck_hemat.json rbxdeck_notif.json rbxdeck_session.json rbxdeck_stats.json rbxdeck_ui.json) do (
  if exist "%%F" if not exist "%OUT%\%%F" copy "%%F" "%OUT%\%%F" >nul
)
if exist "macros" if not exist "%OUT%\macros" xcopy /e /i /q "macros" "%OUT%\macros" >nul

rem 5) Zip bersih (tanpa akun/setelan/macro/log) untuk diunduh orang lewat website
if exist "tools\buat_zip_rilis.py" (
  %PY% tools\buat_zip_rilis.py
  if errorlevel 1 echo PERINGATAN: zip rilis untuk website gagal dibuat. Exe tetap jadi.
)

echo.
echo Selesai: %OUT%\RbxDeck.exe
if exist "tools\buat_zip_rilis.py" echo Zip untuk website: website\download\RbxDeck-Windows.zip
echo Data akun, setelan dan macro di samping exe tetap aman.
echo Pindahkan SELURUH folder dist\RbxDeck (bukan exe-nya saja).
pause
