#!/usr/bin/env bash
# ─────────────────────────────────────────────────────────────
# 环境安装脚本（首次运行前执行一次）
# 用法：bash setup.sh
# ─────────────────────────────────────────────────────────────

echo "========================================"
echo "  安装环境依赖"
echo "========================================"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV_DIR="$SCRIPT_DIR/venv"

echo "[1/3] 创建 Python 虚拟环境..."
python3 -m venv "$VENV_DIR"
echo "  ✓ 虚拟环境：$VENV_DIR"

echo "[2/3] 安装 Python 依赖..."
"$VENV_DIR/bin/pip" install pyyaml requests edge-tts --quiet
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
