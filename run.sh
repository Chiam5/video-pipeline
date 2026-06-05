#!/usr/bin/env bash
# ─────────────────────────────────────────────────────────────
# 短视频全自动工作流 — 一键启动脚本
# 用法：./run.sh
# ─────────────────────────────────────────────────────────────

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# 优先使用项目内 venv，否则回退系统 python
if [ -f "$SCRIPT_DIR/venv/bin/python3" ]; then
    PYTHON="$SCRIPT_DIR/venv/bin/python3"
else
    PYTHON="python3"
fi

echo "========================================"
echo "  短视频工作流 启动"
echo "  工作目录: $SCRIPT_DIR"
echo "========================================"

# 检查 Python 环境
if [ ! -f "$PYTHON" ]; then
    echo "[错误] Python 虚拟环境不存在，请先运行 setup.sh"
    exit 1
fi

# 检查 FFmpeg
if ! command -v ffmpeg &> /dev/null; then
    echo "[错误] FFmpeg 未安装，请先安装：brew install ffmpeg"
    exit 1
fi

# 检查 curl
if ! command -v curl &> /dev/null; then
    echo "[错误] curl 未安装（正常系统不会缺少）"
    exit 1
fi

# 运行
cd "$SCRIPT_DIR"
exec "$PYTHON" pipeline.py "$@"
