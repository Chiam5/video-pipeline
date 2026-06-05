# 短视频全自动工作流

**文案 → 分镜 → 图片 → 视频 → 合成**，一行命令搞定。

## 工具分工

| 工具 | 负责内容 |
|------|----------|
| **DeepSeek** | 选题 / 文案 / 分镜（文字类） |
| **Agnes AI** | 图片生成 / 视频生成（视觉类） |
| **Edge-TTS** | 配音生成（本地免费） |
| **FFmpeg** | 视频拼接合成（本地） |

---

## 安装依赖

```bash
pip install pyyaml requests edge-tts
```

> FFmpeg 需单独安装：https://ffmpeg.org/download.html

---

## 快速开始

### 1. 修改 `pipeline.py` 底部的内容参数

```python
TOPIC = "AI绘画工具"                           # 你的产品/主题
KEY_FEATURES = "一键生成写实图片、完全免费..."   # 核心卖点
PLATFORM = "抖音"
POSITIONING = "带货"
VISUAL_STYLE = "写实科幻"                      # 可选：写实科幻/商务简洁/自然生活/动感潮流
TARGET_DURATION = 55                           # 目标时长（秒）
SELECTED_TOPIC_ID = None                       # None = 交互式选题
```

### 2. 运行

```bash
python pipeline.py
```

运行后会：
1. 输出 10 个选题供你选择
2. 自动生成文案 → 分镜 → 图片 → 配音 → 视频 → 合成

---

## 目录结构

```
video_pipeline/
├── pipeline.py          # 主程序
├── config.yaml          # API 配置（密钥/模型/参数）
├── requirements.txt     # Python 依赖
└── output/
    ├── shots/           # 生成的图片 (shot_001.png ...)
    ├── clips/           # 生成的视频片段 (clip_001.mp4 ...)
    ├── audio/           # 配音文件 (shot_001.mp3 ...)
    ├── subtitles/       # 字幕文件 (subtitles.srt)
    ├── topics.json      # 中间结果：选题
    ├── script.json      # 中间结果：文案
    ├── storyboard.json  # 中间结果：分镜脚本
    └── final_XXXXXX.mp4 # 最终成品视频 ✓
```

---

## API 说明

### DeepSeek
- Base URL: `https://api.deepseek.com/v1`
- 接口：`/chat/completions`（兼容 OpenAI 格式）

### Agnes AI
- Base URL: `https://apihub.agnes-ai.com/v1`
- 图片生成：`POST /images/generations`（模型：`agnes-image-2.1-flash`）
- 视频生成：`POST /videos`（模型：`agnes-video-v2.0`，异步任务）
- 视频查询：`GET /videos/{task_id}`

---

## 常见问题

**Q: 视频生成很慢？**  
A: Agnes AI 视频生成是异步任务，每个片段约 1-3 分钟。`config.yaml` 中 `max_wait_sec` 可以调大。

**Q: 某个镜头失败了？**  
A: 程序会跳过失败的镜头继续执行，最终只合成成功的片段。中间结果（图片/视频）已保存，重跑时会自动跳过已有文件。

**Q: 想换成其他 LLM？**  
A: 修改 `config.yaml` 的 `llm.base_url` 和 `llm.model`，只要兼容 OpenAI 格式即可。

**Q: 视频比例不对？**  
A: 修改 `config.yaml` 的 `image_gen.default_size` 和 `video_gen.width/height`，同步修改 `output.video_width/video_height`。
