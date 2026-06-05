#!/usr/bin/env bash
# ─────────────────────────────────────────────────────────────
# 环境安装脚本（首次运行前执行一次）
# 用法：bash setup.sh
# ─────────────────────────────────────────────────────────────

echo "========================================"
echo "  安装环境依赖"
echo "========================================"

PYTHON3="/Users/will/.workbuddy/binaries/python/versions/3.13.12/bin/python3"
VENV="/Users/will/.workbuddy/binaries/python/envs/video_pipeline"

# 如果是 Windows 用户没有这个路径，回退到系统 python
if [ ! -f "$PYTHON3" ]; then
    PYTHON3="python3"
fi

echo "[1/3] 创建 Python 虚拟环境..."
"$PYTHON3" -m venv "$VENV"
echo "  ✓ 虚拟环境：$VENV"

echo "[2/3] 安装 Python 依赖..."
"$VENV/bin/pip" install pyyaml requests edge-tts --quiet
echo "  ✓ pyyaml / requests / edge-tts 已安装"

echo "[3/3] 检查 FFmpeg..."
if command -v ffmpeg &> /dev/null; then
    echo "  ✓ FFmpeg: $(ffmpeg -version 2>&1 | head -1)"
else
    echo "  ⚠ FFmpeg 未找到，请手动安装："
    echo "    macOS:   brew install ffmpeg"
    echo "    Ubuntu:  sudo apt install ffmpeg"
    echo "    Windows: winget install ffmpeg"
fi

echo ""
echo "========================================"
echo "  安装完成！运行方式："
echo "  ./run.sh          （Mac/Linux）"
echo "  run.bat           （Windows 双击）"
echo "========================================"
