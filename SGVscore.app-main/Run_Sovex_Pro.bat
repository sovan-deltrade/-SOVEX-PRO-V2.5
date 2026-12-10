@echo off
title SOVEX PRO - Pre-Breakout Scanner
echo ===================================================
echo   Starting SOVEX PRO | Pre-Breakout Scanner
echo ===================================================
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" -m streamlit run streamlit_app.py --server.port 8501 --server.address 127.0.0.1
) else (
    python -m streamlit run streamlit_app.py --server.port 8501 --server.address 127.0.0.1
)
pause
