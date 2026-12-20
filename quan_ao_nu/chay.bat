@echo off
setlocal
set PYTHONDONTWRITEBYTECODE=1
set HF_HUB_OFFLINE=1
"E:\mimvox_data\runtime\engine\.venv\Scripts\python.exe" -I "%~dp0cong_cu\render.py" %*
