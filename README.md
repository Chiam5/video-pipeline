# 短视频全自动工作流

**一行命令，从选题到成片，全程自动化。**

> DeepSeek 写文案 → Agnes AI 出画面 → Edge-TTS 配音 → FFmpeg 合成

---

## 工作流程

```
输入主题 → 选题(10条) → 文案(55秒) → 分镜(4镜头) → 图片(4张) → 配音(4段) → 视频片段 → 字幕 → 合成输出
```

---

## 工具分工

| 工具 | 负责 |
|------|------|
| **DeepSeek** | 选题策划、口播文案、分镜脚本 |
| **Agnes AI** | 竖屏图片生成（9:16）、AI 视频生成 |
| **Edge-TTS** | 中文配音（本地免费，无需 API） |
| **FFmpeg** | 视频拼接、音频合并、Ken Burns 动画回退 |

---

## 前置条件

- Python 3.9+
- FFmpeg（`brew install ffmpeg` 或从 [ffmpeg.org](https://ffmpeg.org) 下载）
- curl（macOS 自带）

---

## 安装

```bash
# 1. 进入项目目录
cd video_pipeline

# 2. 创建虚拟环境（推荐）
python3 -m venv venv
source venv/bin/activate

# 3. 安装依赖
pip install -r requirements.txt

# 4. 配置 API 密钥
cp config.example.yaml config.yaml
# 编辑 config.yaml，填入你的 DeepSeek 和 Agnes AI 密钥
```

---

## 使用

### 终端版（推荐，最稳定）

```bash
python simple_run.py
```

输入主题后回车，全程自动生成，日志实时输出到终端。

### 网页版

```bash
python launcher.py
```

浏览器打开 `http://localhost:7788`，填写主题后点击「开始生成」。

---

## 目录结构

```
video_pipeline/
├── pipeline.py           # 核心引擎（8步全链路）
├── simple_run.py         # 终端启动器
├── launcher.py           # 网页启动器（Flask）
├── config.yaml           # API 配置（需自行创建，已被 .gitignore 排除）
├── config.example.yaml   # 配置模板（可安全提交）
├── requirements.txt      # Python 依赖
├── run.sh                # Mac/Linux 一键启动脚本
├── run.bat               # Windows 启动脚本
├── setup.sh              # 首次安装脚本
└── output/               # 生成产物
    ├── shots/            # 分镜图片
    ├── clips/            # 视频片段
    ├── audio/            # 配音文件
    ├── subtitles/        # 字幕文件 (SRT)
    └── final_*.mp4       # 最终成品
```

---

## API 参考

### DeepSeek

| 项目 | 值 |
|------|-----|
| Base URL | `https://api.deepseek.com/v1` |
| 模型 | `deepseek-chat` |
| 接口 | `/chat/completions`（兼容 OpenAI） |

### Agnes AI

| 项目 | 值 |
|------|-----|
| Base URL | `https://apihub.agnes-ai.com/v1` |
| 图片模型 | `agnes-image-2.1-flash` |
| 视频模型 | `agnes-video-v2.0`（异步） |

---

## 容错设计

| 场景 | 策略 |
|------|------|
| API 请求失败 | 自动重试 2 次，间隔递增 |
| AI 视频生成超时 | 回退 FFmpeg Ken Burns 动画 |
| 字幕滤镜不可用 | 输出独立 SRT 文件 |
| 单镜头失败 | 跳过该镜头，继续后续步骤 |

---

## 自定义

所有参数集中在 `config.yaml`，修改后无需改动代码：

- 换 LLM：改 `llm.base_url` 和 `llm.model`
- 换生图工具：改 `image_gen.*`
- 调视频比例：改 `output.video_width/height`
- 换配音：改 `tts.voice`
