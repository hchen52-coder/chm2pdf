@echo off
:: CHM to PDF Portable Converter (Simplified & Optimised)
chcp 65001 >nul
title CHM to PDF Portable Converter
color 0b

echo ======================================================================
echo           CHM 转 PDF 全功能便携式转换工具
echo ======================================================================
echo.

:: 1. 获取拖拽的文件或默认当前目录下的 CHM
set "INPUT_CHM=%~1"
if "%INPUT_CHM%" == "" (
    for /f "delims=" %%F in ('dir /b /o-s *.chm 2^>nul') do (
        set "INPUT_CHM=%%F"
        goto :FOUND_CHM
    )
)

:FOUND_CHM
if "%INPUT_CHM%" == "" (
    echo [错误] 未找到任何 .chm 文件！请将 .chm 拖拽到此批处理上运行。
    echo.
    pause
    exit /b
)

:: 2. 自动定位 Calibre (ebook-convert.exe)
set "CALIBRE_PATH="
if exist "%~dp0Calibre Portable\Calibre\ebook-convert.exe" (
    set "CALIBRE_PATH=%~dp0Calibre Portable\Calibre\ebook-convert.exe"
) else if exist "%ProgramFiles%\Calibre2\ebook-convert.exe" (
    set "CALIBRE_PATH=%ProgramFiles%\Calibre2\ebook-convert.exe"
) else if exist "%ProgramFiles(x86)%\Calibre2\ebook-convert.exe" (
    set "CALIBRE_PATH=%ProgramFiles(x86)%\Calibre2\ebook-convert.exe"
) else (
    where.exe ebook-convert.exe >nul 2>&1
    if %errorlevel% equ 0 (
        for /f "delims=" %%I in ('where.exe ebook-convert.exe') do (
            set "CALIBRE_PATH=%%I"
        )
    )
)

:: 3. 自动定位 merge_chm.py
set "PY_SCRIPT="
if exist "%~dp0merge_chm.py" (
    set "PY_SCRIPT=%~dp0merge_chm.py"
) else if exist "%~dp0Calibre Portable\merge_chm.py" (
    set "PY_SCRIPT=%~dp0Calibre Portable\merge_chm.py"
)

:: 4. 自动检测 Python
set "HAS_PYTHON=0"
python --version >nul 2>&1
if %errorlevel% equ 0 set "HAS_PYTHON=1"

:: 5. 选择转换模式
echo 已锁定文件: "%INPUT_CHM%"
echo.
echo [1] Python + Edge 极速方案 (高内容密度，适合大模型/腾讯 IMA 🚀)
echo [2] Calibre 优化精简方案 (带有书签，适合人工阅读 📚)
echo.
set /p "CHOICE=请选择转换方案 [1 或 2]: "
echo.

if "%CHOICE%" == "1" goto :MODE_EDGE
if "%CHOICE%" == "2" goto :MODE_CALIBRE
echo 无效选择，默认启用 1。
goto :MODE_EDGE

:MODE_EDGE
if "%HAS_PYTHON%" == "0" (
    echo [错误] 需要系统安装 Python。当前未检测到 Python 环境变量！
    pause
    exit /b
)
if "%PY_SCRIPT%" == "" (
    echo [错误] 未找到 merge_chm.py 脚本！
    pause
    exit /b
)
echo [开始转换] 正在调用 Python + MS Edge 转换...
python "%PY_SCRIPT%" "%INPUT_CHM%"
goto :END_PROCESS

:MODE_CALIBRE
if "%CALIBRE_PATH%" == "" (
    echo [错误] 未找到 Calibre 转换引擎。请确保 Calibre Portable 文件夹存在。
    pause
    exit /b
)
for %%A in ("%INPUT_CHM%") do set "BASE_NAME=%%~nA"
set "OUT_PDF=%~dp0%BASE_NAME%_calibre.pdf"

echo [开始转换] 正在调用 Calibre 转换中，请稍候...
"%CALIBRE_PATH%" "%INPUT_CHM%" "%OUT_PDF%" --disable-font-rescaling --filter-css "font-family,line-height,color,margin,margin-left,margin-right,margin-top,margin-bottom" --pdf-page-margin-top 40 --pdf-page-margin-bottom 40 --pdf-page-margin-left 40 --pdf-page-margin-right 40 -v
goto :END_PROCESS

:END_PROCESS
echo.
echo ======================================================================
echo [完成] 转换结束。
echo ======================================================================
echo.
pause
exit /b
