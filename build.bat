@echo off
rem 构建单文件 exe（需要：pip install pywebview pystray Pillow pyinstaller）
python -m PyInstaller --noconfirm --clean --onefile --windowed ^
  --name QuotaIsland ^
  --icon "assets\icon.ico" ^
  --version-file "version_info.txt" ^
  --add-data "ui;ui" ^
  --add-data "providers;providers" ^
  --hidden-import pystray._win32 --hidden-import pystray._util ^
  --hidden-import webview.platforms.edgechromium ^
  app.pyw
if errorlevel 1 exit /b 1
echo 构建完成：dist\QuotaIsland.exe
rem 可选：安装版（需要 Inno Setup 6：https://jrsoftware.org/isdl.php）
rem iscc "packaging\installer.iss"
