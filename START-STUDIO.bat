@echo off
cd /d "%~dp0"
if not exist .env (
  echo Copy .env.example to .env and configure your database before starting.
  exit /b 1
)
if exist .venv\Scripts\python.exe (
  .venv\Scripts\python.exe server.py
) else (
  py server.py
)
