@echo off
if exist "C:\ProgramData\miniforge3\Scripts\conda.exe" (
  "C:\ProgramData\miniforge3\Scripts\conda.exe" run -n Blog python app.py
) else (
  python app.py
)
