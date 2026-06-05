@echo off
chcp 65001 >nul
REM ─────────────────────────────────────────────────────────────
REM 短视频全自动工作流 — Windows 启动脚本
REM 用法：双击 run.bat 运行
REM ─────────────────────────────────────────────────────────────

set SCRIPT_DIR=%~dp0
set PYTHON=%USERPROFILE%\.workbuddy\binaries\python\envs\video_pipeline\Scripts\python.exe

echo ========================================
echo   短视频工作流 启动
echo ========================================

REM 检查 Python 环境（Windows 路径）
if not exist "%PYTHON%" (
    echo [提示] 未找到专用 Python 环境，尝试系统 Python...
    set PYTHON=python
)

REM 检查 FFmpeg
where ffmpeg >nul 2>&1
if errorlevel 1 (
    echo [错误] FFmpeg 未安装！
    echo 请安装：winget install ffmpeg
    echo 或下载：https://ffmpeg.org/download.html
    pause
    exit /b 1
)

cd /d "%SCRIPT_DIR%"
"%PYTHON%" pipeline.py %*
pause
