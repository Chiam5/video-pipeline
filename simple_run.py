#!/usr/bin/env python3
"""
短视频工作流 — 终端直跑版（零浏览器依赖）
用法：python3 simple_run.py
"""
import os, sys, time
from pathlib import Path

# 加项目根目录到 path
sys.path.insert(0, str(Path(__file__).parent))

# 强制 stdout 实时输出
import builtins
_print = builtins.print
def print(*a, **kw):
    kw.setdefault("flush", True)
    _print(*a, **kw)
builtins.print = print

from pipeline import run_pipeline

def main():
    print("=" * 50)
    print("   短视频工作流 — 终端版")
    print("   DeepSeek 文案 → Agnes 图片 → Edge-TTS 配音 → FFmpeg 合成")
    print("=" * 50)
    print()

    # 输入主题
    topic = input("  请输入视频主题（如 AI绘画入门）：").strip()
    if not topic:
        print("  ❌ 主题不能为空")
        return

    print(f"  主题：{topic}")
    print(f"  定位：知识科普 | 风格：写实科幻 | 时长：55秒")
    print()

    print()
    start_time = time.time()

    try:
        result = run_pipeline(
            topic=topic,
            platform="抖音",
            positioning="知识科普",
            visual_style="写实科幻",
            target_duration=55,
            selected_topic_id=None,
        )
        elapsed = time.time() - start_time
        print()
        print("=" * 50)
        print(f"  ✅ 完成！耗时 {elapsed:.0f} 秒")
        print(f"  📁 最终视频：{result}")
        print(f"  📝 字幕文件：output/subtitles/subtitles.srt")
        print("=" * 50)
    except Exception as e:
        elapsed = time.time() - start_time
        print()
        print(f"  ❌ 运行出错（{elapsed:.0f}秒后）：{e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    main()
