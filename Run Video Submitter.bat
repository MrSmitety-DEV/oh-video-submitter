@echo off
chcp 65001 >nul
cd /d "%~dp0"
where py >nul 2>nul && (set PY=py) || (set PY=python)
%PY% -m pip install -q -r requirements.txt
if errorlevel 1 (
  echo ติดตั้งไลบรารีไม่สำเร็จ ดูข้อความด้านบน
  pause
  exit /b 1
)
start "" %PY%w vsub_app.pyw 2>nul || %PY% vsub_app.pyw
