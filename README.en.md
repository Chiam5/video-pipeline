# Short Video Auto Pipeline

**From topic to finished video — one command, fully automated.**

> DeepSeek scripting → Agnes AI visuals → Edge-TTS voiceover → FFmpeg assembly

---

## Pipeline

```
Topic → Ideas (x10) → Script (55s) → Storyboard (x4) → Images (x4) → Voiceover (x4) → Clips → Subtitles → Final Video
```

---

## Tools

| Tool | Role |
|------|------|
| **DeepSeek** | Topic ideation, voiceover script, shot breakdown |
| **Agnes AI** | Vertical image generation (9:16), AI video generation |
| **Edge-TTS** | Chinese text-to-speech (local, free, no API key) |
| **FFmpeg** | Video concatenation, audio mixing, Ken Burns fallback |

---

## Prerequisites

- Python 3.9+
- FFmpeg (`brew install ffmpeg` or download from [ffmpeg.org](https://ffmpeg.org))
- curl (included with macOS)

---

## Installation

```bash
cd video_pipeline
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

# Configure API keys
cp config.example.yaml config.yaml
# Edit config.yaml with your DeepSeek and Agnes AI keys
```

---

## Usage

### Terminal (recommended)

```bash
python simple_run.py
```

Enter a topic, press Enter, and watch the log stream in real time.

### Web UI

```bash
python launcher.py
```

Open `http://localhost:7788`, fill in a topic, click "Generate".

---

## Project Structure

```
video_pipeline/
├── pipeline.py           # Core engine (8-step pipeline)
├── simple_run.py         # Terminal launcher
├── launcher.py           # Web launcher (Flask)
├── config.yaml           # API config (git-ignored, create from template)
├── config.example.yaml   # Configuration template (safe to commit)
├── requirements.txt      # Python dependencies
├── run.sh                # Quick-start script (Mac/Linux)
├── run.bat               # Quick-start script (Windows)
├── setup.sh              # First-time setup script
└── output/
    ├── shots/            # Generated images
    ├── clips/            # Generated video clips
    ├── audio/            # Voiceover audio
    ├── subtitles/        # SRT subtitle file
    └── final_*.mp4       # Final rendered video
```

---

## API Reference

### DeepSeek

| Item | Value |
|------|-------|
| Base URL | `https://api.deepseek.com/v1` |
| Model | `deepseek-chat` |
| Endpoint | `/chat/completions` (OpenAI-compatible) |

### Agnes AI

| Item | Value |
|------|-------|
| Base URL | `https://apihub.agnes-ai.com/v1` |
| Image Model | `agnes-image-2.1-flash` |
| Video Model | `agnes-video-v2.0` (async) |

---

## Resilience

| Scenario | Strategy |
|----------|----------|
| API call fails | Auto-retry 2× with backoff |
| AI video times out | Fall back to FFmpeg Ken Burns animation |
| Subtitle filter unavailable | Output standalone SRT file |
| Single shot fails | Skip and continue with remaining shots |

---

## Customization

Everything is in `config.yaml` — no code changes needed:

- Swap LLM: update `llm.base_url` / `llm.model`
- Swap image generator: update `image_gen.*`
- Adjust aspect ratio: update `output.video_width/height`
- Change voice: update `tts.voice`
