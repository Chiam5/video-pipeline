"""
短视频全自动生产工作流
流程：选题 → 文案 → 分镜 → [图片生成 + 配音] → 视频生成 → FFmpeg合成

工具分工：
  DeepSeek  → 选题 / 文案 / 分镜（文字类工作）
  Agnes AI  → 图片生成 / 视频生成（视觉类工作）
  Edge-TTS  → 配音生成（本地，免费）
  FFmpeg    → 视频拼接合成（本地）
"""

import json
import os
import sys
import time
import subprocess
import asyncio
from pathlib import Path
from datetime import datetime

import yaml
import subprocess as _sp
import json as _json_mod

# 强制 print 立即刷新，确保子进程 stdout 实时输出
_print_orig = print
def print(*args, **kw):
    kw.setdefault("flush", True)
    _print_orig(*args, **kw)


def _curl_request(method: str, url: str, headers: dict, body: dict = None, timeout: int = 120, retries: int = 2) -> dict:
    """
    用系统 curl 发起 HTTPS 请求，绕过 Python 3.13 + httpcore TLS-in-TLS 代理 bug。
    body 写入临时文件用 @file 方式传递，避免命令行长度/特殊字符问题。
    返回解析后的 JSON dict。失败时自动重试。
    """
    import tempfile
    last_error = None
    for attempt in range(retries + 1):
        # --noproxy '*' 让 curl 不走代理，直连（proxy 会拦截 TLS 导致 SSL 错误）
        cmd = ["curl", "-s", "-k", "--noproxy", "*", f"--max-time", str(timeout), "-X", method.upper(), url]
        for k, v in headers.items():
            cmd += ["-H", f"{k}: {v}"]

        tmp_file = None
        if body is not None:
            tmp = tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False, encoding="utf-8")
            tmp.write(_json_mod.dumps(body, ensure_ascii=False))
            tmp.close()
            tmp_file = tmp.name
            cmd += ["-d", f"@{tmp_file}"]

        try:
            result = _sp.run(cmd, capture_output=True, text=True, timeout=timeout + 10)
        finally:
            if tmp_file:
                try:
                    import os as _os
                    _os.unlink(tmp_file)
                except Exception:
                    pass

        if result.returncode == 0 and result.stdout.strip():
            return _json_mod.loads(result.stdout)

        last_error = f"curl code={result.returncode}, stderr={result.stderr[:100]}"
        if attempt < retries:
            delay = 2 * (attempt + 1)
            print(f"    ⚠ 请求失败 (第{attempt+1}次): {last_error}，{delay}秒后重试...")
            time.sleep(delay)
            continue

    raise RuntimeError(f"curl 请求失败 (重试{retries}次后): {last_error}")
    return _json_mod.loads(result.stdout)


def _curl_download(url: str, dest_path, timeout: int = 120):
    """用 curl 下载二进制文件（图片/视频）到本地路径"""
    cmd = ["curl", "-s", "-k", f"--max-time", str(timeout), "-L", url, "-o", str(dest_path)]
    result = _sp.run(cmd, capture_output=True, timeout=timeout + 10)
    if result.returncode != 0:
        raise RuntimeError(f"curl 下载失败: {result.stderr}")


# 兼容性 Session 封装（接口与 requests 相同）
class _CurlSession:
    def post(self, url, headers=None, json=None, timeout=120):
        return _CurlResponse(_curl_request("POST", url, headers or {}, json, timeout))

    def get(self, url, headers=None, timeout=120):
        return _CurlResponse(_curl_request("GET", url, headers or {}, None, timeout))

    def download(self, url, dest_path, timeout=120):
        _curl_download(url, dest_path, timeout)


class _CurlResponse:
    def __init__(self, data: dict):
        self._data = data
        self.status_code = 200  # curl -s 成功即 200

    def json(self):
        return self._data

    def raise_for_status(self):
        pass  # curl 失败时直接 raise RuntimeError


_SESSION = _CurlSession()

# ─────────────────────────────────────────────
# 1. 配置加载
# ─────────────────────────────────────────────

def load_config(path: str = "config.yaml") -> dict:
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)

CFG = load_config(Path(__file__).parent / "config.yaml")
OUTPUT_DIR = Path(CFG["output"]["dir"])
SHOTS_DIR = OUTPUT_DIR / "shots"
CLIPS_DIR = OUTPUT_DIR / "clips"
AUDIO_DIR = OUTPUT_DIR / "audio"
SUBS_DIR = OUTPUT_DIR / "subtitles"

for d in [SHOTS_DIR, CLIPS_DIR, AUDIO_DIR, SUBS_DIR]:
    d.mkdir(parents=True, exist_ok=True)


# ─────────────────────────────────────────────
# 2. LLM 调用（DeepSeek）
# ─────────────────────────────────────────────

def call_llm(prompt: str, system: str = "You are a helpful assistant.") -> str:
    """调用 DeepSeek LLM，返回文本内容"""
    cfg = CFG["llm"]
    headers = {
        "Authorization": f"Bearer {cfg['api_key']}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": cfg["model"],
        "temperature": cfg.get("temperature", 0.7),
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": prompt},
        ],
    }
    resp = _SESSION.post(
        f"{cfg['base_url']}/chat/completions",
        headers=headers,
        json=payload,
        timeout=60,
    )
    resp.raise_for_status()
    return resp.json()["choices"][0]["message"]["content"].strip()


def call_llm_json(prompt: str, system: str = "You are a helpful assistant. Output valid JSON only.") -> dict | list:
    """调用 LLM 并解析 JSON 返回"""
    raw = call_llm(prompt, system)
    # 去掉可能携带的 markdown 代码块
    raw = raw.strip()
    if raw.startswith("```"):
        raw = raw.split("\n", 1)[1]
        if raw.endswith("```"):
            raw = raw.rsplit("```", 1)[0]
    return json.loads(raw)


# ─────────────────────────────────────────────
# 3. 步骤一：选题生成
# ─────────────────────────────────────────────

TOPIC_PROMPT = """你是短视频爆款选题策划专家，擅长知识科普类内容。

## 任务
根据以下主题，生成10个适合竖屏短视频的知识类选题方案。

## 输入
主题：{topic}
目标平台：{platform}
内容定位：{positioning}

## 选题要求
- 标题控制在15字以内
- 聚焦单一知识点，反常识或实用性强
- 让没有基础的普通人也能看懂
- 适合单个视频独立呈现，时长1分钟以内
- 不做卖货推销，纯粹分享有价值的知识

## 输出格式（严格JSON，不要输出其他内容，不要输出```代码块标记）
{{
  "topics": [
    {{
      "id": 1,
      "title": "选题标题",
      "angle": "切入角度（一句话）",
      "hook": "前3秒抓眼球的开场句",
      "target_audience": "目标人群描述"
    }}
  ]
}}"""


def generate_topics(topic: str, platform: str = "抖音", positioning: str = "带货") -> list:
    print(f"\n[步骤1] 生成选题 → 主题：{topic}", flush=True)
    prompt = TOPIC_PROMPT.format(topic=topic, platform=platform, positioning=positioning)
    result = call_llm_json(prompt)
    topics = result["topics"]
    print(f"  ✓ 生成 {len(topics)} 个选题", flush=True)
    for t in topics:
        print(f"    [{t['id']}] {t['title']}", flush=True)
    return topics


# ─────────────────────────────────────────────
# 4. 步骤二：文案生成
# ─────────────────────────────────────────────

SCRIPT_PROMPT = """你是短视频口播文案写手，擅长节奏感强、口语化的知识科普脚本。

## 任务
根据以下选题，生成一篇完整的短视频口播文案。

## 输入
选题：{title}
开场钩子：{hook}
视频时长目标：{target_duration}秒

## 文案结构要求
- 钩子（前5秒）：直接抛出悬念或反常识结论，让人停下来看
- 背景铺垫（5-15秒）：简单介绍为什么这个知识点重要
- 核心内容（15-45秒）：清晰解释知识点，2-3个关键要点，每点不超过10秒
- 总结收尾（最后10秒）：一句话总结，引导关注

## 格式要求
- 纯口语化，像跟朋友聊天一样，无书面语
- 每个语义断句后加气口标记 <#0.25#>
- 不使用感叹号连排，不使用「首先/其次/最后」
- 不做任何产品推销

## 输出格式（严格JSON，不要输出其他内容，不要输出```代码块标记）
{{
  "total_duration_sec": 55,
  "full_script": "完整文案含气口标记",
  "sections": [
    {{
      "type": "hook",
      "text": "文案内容",
      "duration_sec": 5
    }}
  ]
}}"""


def generate_script(topic: dict, key_features: str = "", target_duration: int = 55) -> dict:
    print(f"\n[步骤2] 生成文案 → 选题：{topic['title']}", flush=True)
    prompt = SCRIPT_PROMPT.format(
        title=topic["title"],
        hook=topic["hook"],
        target_duration=target_duration,
    )
    result = call_llm_json(prompt)
    print(f"  ✓ 文案生成完成，预计时长 {result.get('total_duration_sec', '?')}秒", flush=True)
    print(f"  ✓ 共 {len(result.get('sections', []))} 段", flush=True)
    return result


# ─────────────────────────────────────────────
# 5. 步骤三：分镜生成
# ─────────────────────────────────────────────

STORYBOARD_PROMPT = """你是短视频分镜设计师，擅长将口播文案转化为可执行的镜头序列。

## 任务
将以下文案段落拆解为逐镜头的分镜脚本。

## 输入
文案段落列表（JSON）：
{sections_json}

视觉风格：{visual_style}

## 分镜规则
- 每段文案对应1个主镜头
- 画面内容必须与旁白内容有直接关联
- 避免画面与旁白信息重复冗余

## 镜头运动类型（从以下选项中选择一个）
zoom_in / zoom_out / pan_left / pan_right / tilt_up / tilt_down / static / rotate_slow

## 输出格式（严格JSON数组，不要输出其他内容，不要输出```代码块标记）
[
  {{
    "shot_id": 1,
    "duration_sec": 5,
    "narration": "该镜头的配音文本",
    "image_prompt": "画面描述（中文，50字以内）",
    "image_prompt_en": "English image generation prompt (50-80 words, photorealistic, vertical 9:16, {visual_style_en})",
    "camera_motion": "zoom_in",
    "motion_intensity": 0.5,
    "subtitle": "字幕文字"
  }}
]"""

STYLE_MAP = {
    "写实科幻": "cinematic sci-fi aesthetic, no cartoon, no anime",
    "商务简洁": "clean corporate style, minimal, professional",
    "自然生活": "natural lifestyle, warm tones, authentic",
    "动感潮流": "trendy, dynamic, vibrant colors",
}


def generate_storyboard(script: dict, visual_style: str = "写实科幻") -> list:
    print(f"\n[步骤3] 生成分镜 → 风格：{visual_style}")
    sections_json = json.dumps(script["sections"], ensure_ascii=False, indent=2)
    prompt = STORYBOARD_PROMPT.format(
        sections_json=sections_json,
        visual_style=visual_style,
        visual_style_en=STYLE_MAP.get(visual_style, "photorealistic"),
    )
    shots = call_llm_json(prompt)
    print(f"  ✓ 生成 {len(shots)} 个镜头")
    for s in shots:
        print(f"    [shot_{s['shot_id']}] {s['duration_sec']}s — {s['image_prompt'][:30]}...")
    return shots


# ─────────────────────────────────────────────
# 6. 步骤四：图片生成（Agnes AI）
# ─────────────────────────────────────────────

def generate_image(shot: dict) -> Path:
    """调用 Agnes AI 生成单张图片，返回保存路径"""
    cfg = CFG["image_gen"]
    shot_id = shot["shot_id"]
    output_path = SHOTS_DIR / f"shot_{shot_id:03d}.png"

    if output_path.exists():
        print(f"    [shot_{shot_id}] 图片已存在，跳过")
        return output_path

    headers = {
        "Authorization": f"Bearer {cfg['api_key']}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": cfg["model"],
        "prompt": shot["image_prompt_en"],
        "size": cfg.get("default_size", "576x1024"),
    }

    resp = _SESSION.post(
        f"{cfg['base_url']}/images/generations",
        headers=headers,
        json=payload,
        timeout=120,
    )
    resp.raise_for_status()
    data = resp.json()

    # 获取图片 URL 并下载
    img_url = data["data"][0]["url"]
    _SESSION.download(img_url, output_path, timeout=60)
    print(f"    [shot_{shot_id}] 图片保存 → {output_path}")
    return output_path


def generate_all_images(shots: list) -> dict:
    """批量生成所有分镜图片"""
    print(f"\n[步骤4] 图片生成（共 {len(shots)} 张）")
    image_paths = {}
    for shot in shots:
        try:
            path = generate_image(shot)
            image_paths[shot["shot_id"]] = path
        except Exception as e:
            print(f"    [shot_{shot['shot_id']}] 图片生成失败：{e}，跳过")
    print(f"  ✓ 成功生成 {len(image_paths)}/{len(shots)} 张图片")
    return image_paths


# ─────────────────────────────────────────────
# 7. 步骤五：配音生成（Edge-TTS）
# ─────────────────────────────────────────────

def clean_narration(text: str) -> str:
    """清洗旁白文本：保留气口标记，去掉多余符号"""
    import re
    text = re.sub(r"[【】「」《》""''（）()]", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


async def _tts_async(text: str, output_path: Path, voice: str, rate: str):
    import edge_tts
    communicate = edge_tts.Communicate(text, voice, rate=rate)
    await communicate.save(str(output_path))


def generate_tts(narration: str, shot_id: int) -> Path:
    """生成单个镜头的配音"""
    output_path = AUDIO_DIR / f"shot_{shot_id:03d}.mp3"
    if output_path.exists():
        print(f"    [shot_{shot_id}] 配音已存在，跳过")
        return output_path

    cfg = CFG["tts"]
    clean_text = clean_narration(narration)
    asyncio.run(_tts_async(clean_text, output_path, cfg["voice"], cfg.get("rate", "+0%")))
    print(f"    [shot_{shot_id}] 配音保存 → {output_path}")
    return output_path


def generate_all_audio(shots: list) -> dict:
    """批量生成所有配音"""
    print(f"\n[步骤5] 配音生成（共 {len(shots)} 段）")
    audio_paths = {}
    for shot in shots:
        try:
            path = generate_tts(shot["narration"], shot["shot_id"])
            audio_paths[shot["shot_id"]] = path
        except Exception as e:
            print(f"    [shot_{shot['shot_id']}] 配音失败：{e}，跳过")
    print(f"  ✓ 成功生成 {len(audio_paths)}/{len(shots)} 段配音")
    return audio_paths


# ─────────────────────────────────────────────
# 8. 步骤六：图片→视频（Agnes AI 文生视频，以图片+镜头描述为输入）
# ─────────────────────────────────────────────

def _make_static_clip(shot: dict, image_path: Path, output_path: Path) -> Path:
    """备用方案：用 FFmpeg 对静态图片做 Ken Burns 缩放/平移效果"""
    duration_sec = shot.get("duration_sec", 4)
    fps = CFG["output"]["fps"]
    w = CFG["output"]["video_width"]
    h = CFG["output"]["video_height"]

    # 根据镜头运动类型生成 FFmpeg zoompan 滤镜
    motion = shot.get("camera_motion", "static")
    zoompan_map = {
        "zoom_in":    f"zoompan=z='if(lte(zoom,1.0),1.0,zoom-0.002)':d={int(duration_sec*fps)}:s={w}x{h}:fps={fps}",
        "zoom_out":   f"zoompan=z='if(gte(zoom,1.4),1.4,zoom+0.002)':d={int(duration_sec*fps)}:s={w}x{h}:fps={fps}",
        "pan_right":  f"zoompan=z=1.1:x='if(lte(x,0),0,x-1)':y=0:d={int(duration_sec*fps)}:s={w}x{h}:fps={fps}",
        "pan_left":   f"zoompan=z=1.1:x='if(gte(x,iw-iw/1.1),iw-iw/1.1,x+1)':y=0:d={int(duration_sec*fps)}:s={w}x{h}:fps={fps}",
    }
    default_zoompan = f"zoompan=z='1.0+0.001*on':d={int(duration_sec*fps)}:s={w}x{h}:fps={fps}"
    filter_str = zoompan_map.get(motion, default_zoompan)

    cmd = [
        "ffmpeg", "-y",
        "-loop", "1", "-i", str(image_path),
        "-vf", filter_str,
        "-c:v", "libx264", "-preset", "ultrafast",
        "-pix_fmt", "yuv420p",
        "-t", str(duration_sec),
        str(output_path),
    ]
    subprocess.run(cmd, check=True, capture_output=True)
    return output_path


def generate_video_clip(shot: dict, image_path: Path) -> Path:
    """以图片+动效描述生成短视频片段（先试 Agnes AI 视频，失败则用 FFmpeg 静态动画）"""
    cfg = CFG["video_gen"]
    shot_id = shot["shot_id"]
    output_path = CLIPS_DIR / f"clip_{shot_id:03d}.mp4"

    if output_path.exists():
        print(f"    [shot_{shot_id}] 视频已存在，跳过")
        return output_path

    # ── 先尝试 Agnes AI 视频生成 ──
    motion_desc = {
        "zoom_in": "slowly zoom in",
        "zoom_out": "slowly zoom out",
        "pan_left": "pan camera left",
        "pan_right": "pan camera right",
        "tilt_up": "tilt camera upward",
        "tilt_down": "tilt camera downward",
        "rotate_slow": "slowly rotate",
        "static": "static shot, no movement",
    }.get(shot.get("camera_motion", "static"), "static shot")

    video_prompt = (
        f"{shot['image_prompt_en']}, {motion_desc}, "
        f"cinematic quality, smooth motion, vertical 9:16"
    )

    headers = {
        "Authorization": f"Bearer {cfg['api_key']}",
        "Content-Type": "application/json",
    }

    duration_sec = shot.get("duration_sec", 4)
    num_frames = min(duration_sec * cfg["frame_rate"], 121)

    payload = {
        "model": cfg["model"],
        "prompt": video_prompt,
        "width": cfg["width"],
        "height": cfg["height"],
        "num_frames": int(num_frames),
        "frame_rate": cfg["frame_rate"],
    }

    print(f"    [shot_{shot_id}] 提交 Agnes 视频生成任务...")
    try:
        resp = _SESSION.post(
            f"{cfg['base_url']}/videos",
            headers=headers,
            json=payload,
            timeout=60,
        )
        resp.raise_for_status()
        task = resp.json()
        task_id = task["id"]
        print(f"    [shot_{shot_id}] 任务 ID：{task_id}，等待生成...")

        poll_interval = cfg.get("poll_interval_sec", 15)
        max_wait = cfg.get("max_wait_sec", 600)
        elapsed = 0

        while elapsed < max_wait:
            time.sleep(poll_interval)
            elapsed += poll_interval
            poll_resp = _SESSION.get(
                f"{cfg['base_url']}/videos/{task_id}",
                headers={"Authorization": f"Bearer {cfg['api_key']}"},
                timeout=30,
            )
            poll_resp.raise_for_status()
            status_data = poll_resp.json()
            status = status_data.get("status", "")
            progress = status_data.get("progress", 0)
            print(f"    [shot_{shot_id}] 状态：{status}，进度：{progress}%")

            if status == "completed":
                # 尝试多种可能的 URL 字段
                video_url = (status_data.get("video_url") or
                             status_data.get("url") or
                             status_data.get("result") or
                             status_data.get("output") or
                             (status_data.get("data") or {}).get("url"))
                if video_url:
                    _SESSION.download(video_url, output_path, timeout=120)
                    print(f"    [shot_{shot_id}] ✓ Agnes 视频保存 → {output_path}")
                    return output_path
                else:
                    print(f"    [shot_{shot_id}] ⚠ 任务完成但无 URL，切换备用方案")
                    break

            elif status in ("failed", "error"):
                print(f"    [shot_{shot_id}] ⚠ Agnes 任务失败: {status_data.get('error', status)}，切换备用方案")
                break
    except Exception as e:
        print(f"    [shot_{shot_id}] ⚠ Agnes 视频生成异常: {type(e).__name__}: {e}，切换备用方案")

    # ── 备用方案：FFmpeg 静态图片动画 ──
    print(f"    [shot_{shot_id}] ⏩ 使用 FFmpeg 静态动画作为备用...")
    _make_static_clip(shot, image_path, output_path)
    print(f"    [shot_{shot_id}] ✓ FFmpeg 视频保存 → {output_path}")
    return output_path


def generate_all_clips(shots: list, image_paths: dict) -> dict:
    """批量生成所有视频片段"""
    print(f"\n[步骤6] 视频生成（共 {len(shots)} 个片段）")
    clip_paths = {}
    for shot in shots:
        shot_id = shot["shot_id"]
        if shot_id not in image_paths:
            print(f"    [shot_{shot_id}] 无图片，跳过视频生成")
            continue
        try:
            path = generate_video_clip(shot, image_paths[shot_id])
            clip_paths[shot_id] = path
        except Exception as e:
            print(f"    [shot_{shot_id}] 视频生成失败：{e}，跳过")
    print(f"  ✓ 成功生成 {len(clip_paths)}/{len(shots)} 个视频片段")
    return clip_paths


# ─────────────────────────────────────────────
# 9. 步骤七：字幕文件生成（SRT）
# ─────────────────────────────────────────────

def seconds_to_srt_time(seconds: float) -> str:
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = int(seconds % 60)
    ms = int((seconds - int(seconds)) * 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def generate_subtitles(shots: list) -> Path:
    """生成 SRT 字幕文件"""
    srt_path = SUBS_DIR / "subtitles.srt"
    lines = []
    current_time = 0.0

    for i, shot in enumerate(shots, 1):
        start = current_time
        end = current_time + shot["duration_sec"]
        subtitle = shot.get("subtitle", shot.get("narration", ""))[:50]  # 字幕截断

        lines.append(str(i))
        lines.append(f"{seconds_to_srt_time(start)} --> {seconds_to_srt_time(end)}")
        lines.append(subtitle)
        lines.append("")
        current_time = end

    srt_path.write_text("\n".join(lines), encoding="utf-8")
    print(f"\n[步骤7] 字幕文件生成 → {srt_path}")
    return srt_path


# ─────────────────────────────────────────────
# 10. 步骤八：FFmpeg 合成
# ─────────────────────────────────────────────

def merge_with_ffmpeg(shots: list, clip_paths: dict, audio_paths: dict, srt_path: Path) -> Path:
    """用 FFmpeg 将视频片段、配音、字幕合成为最终视频"""
    print(f"\n[步骤8] FFmpeg 合成")

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    final_output = OUTPUT_DIR / f"final_{timestamp}.mp4"
    merged_video = OUTPUT_DIR / "merged_video.mp4"
    merged_with_audio = OUTPUT_DIR / "merged_with_audio.mp4"

    # 8.1 生成 concat 列表（只包含成功生成的片段）
    concat_list = OUTPUT_DIR / "concat_list.txt"
    valid_shots = [s for s in shots if s["shot_id"] in clip_paths]

    if not valid_shots:
        raise RuntimeError("没有可用的视频片段，无法合成")

    with open(concat_list, "w", encoding="utf-8") as f:
        for shot in valid_shots:
            clip_path = clip_paths[shot["shot_id"]]
            f.write(f"file '{clip_path.resolve()}'\n")

    print(f"  合并 {len(valid_shots)} 个片段...")

    # 8.2 拼接视频
    cmd_concat = [
        "ffmpeg", "-y",
        "-f", "concat", "-safe", "0",
        "-i", str(concat_list),
        "-c:v", "libx264", "-preset", "fast",
        "-vf", f"scale={CFG['output']['video_width']}:{CFG['output']['video_height']}",
        "-r", str(CFG["output"]["fps"]),
        "-pix_fmt", "yuv420p",
        str(merged_video),
    ]
    subprocess.run(cmd_concat, check=True, capture_output=True)
    print(f"  ✓ 视频拼接完成")

    # 8.3 合并配音（将所有配音按时间顺序合并为一个音频轨）
    all_audio = [audio_paths[s["shot_id"]] for s in valid_shots if s["shot_id"] in audio_paths]
    if all_audio:
        audio_concat_list = OUTPUT_DIR / "audio_list.txt"
        with open(audio_concat_list, "w", encoding="utf-8") as f:
            for ap in all_audio:
                f.write(f"file '{ap.resolve()}'\n")

        merged_audio = OUTPUT_DIR / "merged_audio.mp3"
        cmd_audio = [
            "ffmpeg", "-y",
            "-f", "concat", "-safe", "0",
            "-i", str(audio_concat_list),
            "-c:a", "libmp3lame",
            str(merged_audio),
        ]
        subprocess.run(cmd_audio, check=True, capture_output=True)

        # 合入视频
        cmd_av = [
            "ffmpeg", "-y",
            "-i", str(merged_video),
            "-i", str(merged_audio),
            "-c:v", "copy", "-c:a", "aac",
            "-shortest",
            str(merged_with_audio),
        ]
        subprocess.run(cmd_av, check=True, capture_output=True)
        print(f"  ✓ 配音合并完成")
        source_for_sub = merged_with_audio
    else:
        source_for_sub = merged_video
        print(f"  ⚠ 无配音，跳过音频合并")

    # 8.4 字幕：FFmpeg 缺少 libass 滤镜，无法直接烧录，将 SRT 文件作为附件输出
    if srt_path.exists():
        import shutil as _shutil
        _shutil.copy(str(source_for_sub), str(final_output))
        print(f"  ✓ 音视频合成完成 → {final_output.name}")
        print(f"  ℹ 字幕文件单独保存 → {srt_path.name}（FFmpeg 缺少 libass 滤镜，未嵌入）")
    else:
        import shutil as _shutil
        _shutil.copy(str(source_for_sub), str(final_output))

    print(f"\n  ✅ 最终视频：{final_output}")
    return final_output


# ─────────────────────────────────────────────
# 11. 主流程
# ─────────────────────────────────────────────

def save_progress(data: dict, name: str):
    """保存中间结果，方便断点续跑"""
    path = OUTPUT_DIR / f"{name}.json"
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def run_pipeline(
    topic: str,
    key_features: str = "",
    platform: str = "抖音",
    positioning: str = "知识科普",
    visual_style: str = "写实科幻",
    target_duration: int = 55,
    selected_topic_id: int = None,
):
    """
    运行完整工作流

    参数：
        topic             - 主题，如「AI工具使用技巧」
        key_features      - 可选，额外补充信息（知识类可留空）
        platform          - 目标平台
        positioning       - 内容定位（默认知识科普）
        visual_style      - 视觉风格（写实科幻/商务简洁/自然生活/动感潮流）
        target_duration   - 目标时长（秒）
        selected_topic_id - 指定选题 ID（None = 自动取第1个；launcher 传入数字）
    """
    print("=" * 60)
    print("  短视频全自动工作流 启动")
    print(f"  主题：{topic}")
    print(f"  时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 60)

    # Step 1: 选题
    topics = generate_topics(topic, platform, positioning)
    save_progress({"topics": topics}, "topics")

    if selected_topic_id is not None:
        chosen = next((t for t in topics if t["id"] == selected_topic_id), topics[0])
    else:
        # launcher 启动时无法交互，默认取第1个
        chosen = topics[0]
        print(f"  自动选择第1个选题")

    print(f"\n  ✓ 已选择：{chosen['title']}")

    # Step 2: 文案
    script = generate_script(chosen, key_features, target_duration)
    save_progress(script, "script")

    # Step 3: 分镜
    shots = generate_storyboard(script, visual_style)
    save_progress(shots, "storyboard")

    # Step 4 & 5: 并行生成图片和配音（先图片，再配音，避免asyncio冲突）
    image_paths = generate_all_images(shots)
    audio_paths = generate_all_audio(shots)

    # Step 6: 视频生成
    clip_paths = generate_all_clips(shots, image_paths)

    # Step 7: 字幕
    srt_path = generate_subtitles(shots)

    # Step 8: 合成
    final_video = merge_with_ffmpeg(shots, clip_paths, audio_paths, srt_path)

    print("\n" + "=" * 60)
    print("  工作流完成！")
    print(f"  最终视频：{final_video}")
    print("=" * 60)
    return str(final_video)


# ─────────────────────────────────────────────
# 12. 入口
# ─────────────────────────────────────────────

if __name__ == "__main__":
    # ── 优先读取环境变量（由 launcher.py 注入），否则使用默认值 ──
    TOPIC           = os.environ.get("PIPELINE_TOPIC", "AI绘画工具")
    KEY_FEATURES    = os.environ.get("PIPELINE_FEATURES", "一键生成写实图片、完全免费、支持手机操作")
    PLATFORM        = os.environ.get("PIPELINE_PLATFORM", "抖音")
    POSITIONING     = os.environ.get("PIPELINE_POSITIONING", "知识科普")
    VISUAL_STYLE    = os.environ.get("PIPELINE_VISUAL_STYLE", "写实科幻")
    TARGET_DURATION = int(os.environ.get("PIPELINE_DURATION", "55"))
    _tid            = os.environ.get("PIPELINE_TOPIC_ID", "")
    SELECTED_TOPIC_ID = int(_tid) if _tid.strip() else None
    # ────────────────────────────────────────────

    run_pipeline(
        topic=TOPIC,
        platform=PLATFORM,
        positioning=POSITIONING,
        visual_style=VISUAL_STYLE,
        target_duration=TARGET_DURATION,
        selected_topic_id=SELECTED_TOPIC_ID,
    )
