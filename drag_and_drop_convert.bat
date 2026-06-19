@echo off
title CHM to PDF One-Click Converter
echo ==================================================
echo         CHM to PDF One-Click Converter
echo ==================================================
echo.

if "%~1" == "" (
    echo [INFO] No file was dragged onto this batch file.
    echo [INFO] Searching current directory for any single .chm file...
    echo.
    python "%~dp0merge_chm.py"
) else (
    echo [INFO] Processing dropped file: "%~1"
    echo.
    python "%~dp0merge_chm.py" "%~1"
)

echo.
echo ==================================================
echo [INFO] Process finished.
echo ==================================================
pause
