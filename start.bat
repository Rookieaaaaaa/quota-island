@echo off
rem 额度岛 QuotaIsland — 从源码启动（无控制台窗口）
rem 依赖：pip install pywebview pystray Pillow
cd /d "%~dp0"
where pythonw >nul 2>nul
if %errorlevel%==0 (
  start "" pythonw "%~dp0app.pyw"
) else (
  start "" py -3w "%~dp0app.pyw"
)
