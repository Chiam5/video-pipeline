"""
短视频工作流 — 网页启动器（Flask）
访问 http://localhost:7788 打开界面
"""

import json
import os
import queue
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

from flask import Flask, Response, jsonify, render_template_string, request

# ── 路径配置 ──────────────────────────────────────────────────
BASE_DIR = Path(__file__).parent
PYTHON = sys.executable   # 使用启动 launcher 的同一 python 解释器

# ── Flask app ─────────────────────────────────────────────────
app = Flask(__name__)

# 全局日志队列 & 运行状态
log_queue: queue.Queue = queue.Queue()
run_state = {
    "running": False,
    "pid": None,
    "start_time": None,
    "last_output": None,
}

# ── HTML 模板 ─────────────────────────────────────────────────
HTML = """<!DOCTYPE html>
<html lang="zh">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>短视频工作流 启动器</title>
<style>
  :root {
    --bg: #0d0f14;
    --card: #161b26;
    --border: #2a3144;
    --accent: #5b8dee;
    --accent2: #7c5cfc;
    --green: #22c55e;
    --red: #ef4444;
    --yellow: #f59e0b;
    --text: #e2e8f0;
    --muted: #64748b;
    --radius: 12px;
  }
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body {
    background: var(--bg);
    color: var(--text);
    font-family: -apple-system, 'Segoe UI', system-ui, sans-serif;
    font-size: 14px;
    min-height: 100vh;
    padding: 32px 16px;
  }
  .container { max-width: 900px; margin: 0 auto; }

  /* ── Header ── */
  .header { margin-bottom: 32px; }
  .header h1 {
    font-size: 24px; font-weight: 700;
    background: linear-gradient(135deg, var(--accent), var(--accent2));
    -webkit-background-clip: text; -webkit-text-fill-color: transparent;
    margin-bottom: 6px;
  }
  .header p { color: var(--muted); font-size: 13px; }

  /* ── Status Bar ── */
  .status-bar {
    display: flex; align-items: center; gap: 10px;
    background: var(--card); border: 1px solid var(--border);
    border-radius: var(--radius); padding: 12px 18px;
    margin-bottom: 24px;
  }
  .status-dot {
    width: 10px; height: 10px; border-radius: 50%;
    background: var(--muted); flex-shrink: 0;
  }
  .status-dot.running { background: var(--green); box-shadow: 0 0 8px var(--green); animation: pulse 1.5s infinite; }
  .status-dot.error { background: var(--red); }
  @keyframes pulse { 0%,100%{opacity:1} 50%{opacity:.4} }
  .status-text { font-size: 13px; color: var(--muted); }
  .status-time { margin-left: auto; font-size: 12px; color: var(--muted); font-variant-numeric: tabular-nums; }

  /* ── Grid ── */
  .grid { display: grid; grid-template-columns: 1fr 1fr; gap: 20px; margin-bottom: 24px; }
  @media (max-width: 640px) { .grid { grid-template-columns: 1fr; } }

  /* ── Card ── */
  .card {
    background: var(--card); border: 1px solid var(--border);
    border-radius: var(--radius); padding: 20px;
  }
  .card-title {
    font-size: 12px; font-weight: 600; color: var(--muted);
    text-transform: uppercase; letter-spacing: .06em; margin-bottom: 14px;
  }

  /* ── Form ── */
  .form-group { margin-bottom: 14px; }
  label { display: block; font-size: 12px; color: var(--muted); margin-bottom: 5px; }
  input, select, textarea {
    width: 100%;
    background: var(--bg); border: 1px solid var(--border);
    border-radius: 8px; padding: 9px 12px;
    color: var(--text); font-size: 13px; outline: none;
    transition: border-color .2s;
  }
  input:focus, select:focus, textarea:focus { border-color: var(--accent); }
  textarea { resize: vertical; min-height: 60px; }
  select option { background: var(--card); }

  /* ── Buttons ── */
  .btn-row { display: flex; gap: 10px; margin-top: 6px; flex-wrap: wrap; }
  .btn {
    padding: 10px 22px; border-radius: 8px; border: none;
    font-size: 13px; font-weight: 600; cursor: pointer; transition: all .2s;
    display: flex; align-items: center; gap: 6px;
  }
  .btn-primary {
    background: linear-gradient(135deg, var(--accent), var(--accent2));
    color: #fff;
  }
  .btn-primary:hover { opacity: .85; transform: translateY(-1px); }
  .btn-primary:disabled { opacity: .4; cursor: not-allowed; transform: none; }
  .btn-danger {
    background: transparent; border: 1px solid var(--red); color: var(--red);
  }
  .btn-danger:hover { background: var(--red); color: #fff; }
  .btn-danger:disabled { opacity: .3; cursor: not-allowed; }

  /* ── Button loading spinner ── */
  .btn-spinner {
    display: inline-block; width: 14px; height: 14px;
    border: 2px solid rgba(255,255,255,.3);
    border-top-color: #fff; border-radius: 50%;
    animation: spin .7s linear infinite;
  }
  @keyframes spin { to { transform: rotate(360deg); } }

  /* ── Error banner ── */
  #error-banner {
    display: none; padding: 10px 16px; border-radius: var(--radius);
    background: rgba(239,68,68,.12); border: 1px solid var(--red);
    color: var(--red); font-size: 13px; margin-bottom: 16px;
    white-space: pre-wrap;
  }
  #error-banner.show { display: block; }

  /* ── Connection badge ── */
  .conn-badge {
    font-size: 11px; padding: 3px 10px; border-radius: 20px;
    cursor: pointer; user-select: none; transition: all .2s; margin-left: auto;
  }
  .conn-badge.ok { background: rgba(34,197,94,.15); color: var(--green); }
  .conn-badge.fail { background: rgba(239,68,68,.15); color: var(--red); }
  .conn-badge.checking { background: rgba(245,158,11,.15); color: var(--yellow); }

  /* ── Progress Steps ── */
  .steps { display: flex; flex-direction: column; gap: 8px; }
  .step {
    display: flex; align-items: center; gap: 10px;
    padding: 8px 12px; border-radius: 8px;
    font-size: 12px; transition: background .3s;
  }
  .step.active { background: rgba(91,141,238,.1); }
  .step.done { color: var(--green); }
  .step.error { color: var(--red); }
  .step-icon { font-size: 14px; width: 20px; text-align: center; flex-shrink: 0; }
  .step-label { flex: 1; }
  .step-badge {
    font-size: 10px; padding: 2px 7px; border-radius: 20px;
    background: var(--border); color: var(--muted);
  }
  .step.active .step-badge { background: var(--accent); color: #fff; }
  .step.done .step-badge { background: var(--green); color: #fff; }

  /* ── Log ── */
  .log-wrap {
    background: var(--card); border: 1px solid var(--border);
    border-radius: var(--radius); overflow: hidden;
  }
  .log-header {
    display: flex; align-items: center; justify-content: space-between;
    padding: 10px 16px; border-bottom: 1px solid var(--border);
  }
  .log-header span { font-size: 12px; font-weight: 600; color: var(--muted); text-transform: uppercase; letter-spacing: .06em; }
  .log-clear { font-size: 12px; color: var(--muted); cursor: pointer; background: none; border: none; color: var(--muted); }
  .log-clear:hover { color: var(--text); }
  #log-box {
    font-family: 'JetBrains Mono', 'Fira Code', 'Courier New', monospace;
    font-size: 12px; line-height: 1.6;
    padding: 14px 16px;
    height: 340px; overflow-y: auto;
    white-space: pre-wrap; word-break: break-all;
  }
  .log-ok { color: var(--green); }
  .log-err { color: var(--red); }
  .log-warn { color: var(--yellow); }
  .log-info { color: var(--accent); }
  .log-muted { color: var(--muted); }
</style>
</head>
<body>
<div class="container">

  <!-- Header -->
  <div class="header">
    <h1>🎬 短视频工作流 启动器</h1>
    <p>DeepSeek 文案 · Agnes AI 图片视频 · Edge-TTS 配音 · FFmpeg 合成</p>
  </div>

  <!-- Status Bar -->
  <div class="status-bar">
    <div class="status-dot" id="dot"></div>
    <span class="status-text" id="status-text">就绪，等待启动</span>
    <span class="conn-badge" id="conn-badge" onclick="checkConnection()" title="点击检查连接">🔌 检测连接</span>
    <span class="status-time" id="status-time"></span>
  </div>

  <!-- Error Banner -->
  <div id="error-banner"></div>

  <!-- Main Grid -->
  <div class="grid">

    <!-- 参数配置 -->
    <div class="card">
      <div class="card-title">📋 任务参数</div>

      <div class="form-group">
        <label>主题 <span style="color:var(--red)">*</span></label>
        <input id="topic" type="text" placeholder="例：DeepSeek 使用技巧、量化投资入门">
      </div>
      <div class="form-group">
        <label>目标平台</label>
        <select id="platform">
          <option value="抖音">抖音</option>
          <option value="快手">快手</option>
          <option value="视频号">视频号</option>
          <option value="YouTube Shorts">YouTube Shorts</option>
        </select>
      </div>
      <div class="form-group">
        <label>内容定位</label>
        <select id="positioning">
          <option value="知识科普" selected>知识科普</option>
          <option value="教程演示">教程演示</option>
          <option value="带货">带货</option>
          <option value="品牌宣传">品牌宣传</option>
        </select>
      </div>
      <div class="form-group">
        <label>视觉风格</label>
        <select id="visual_style">
          <option value="写实科幻">写实科幻</option>
          <option value="商务简洁">商务简洁</option>
          <option value="自然生活">自然生活</option>
          <option value="动感潮流">动感潮流</option>
        </select>
      </div>
      <div class="form-group">
        <label>目标时长（秒）</label>
        <input id="duration" type="number" value="55" min="30" max="90">
      </div>
      <div class="form-group">
        <label style="color:var(--muted)">选题偏好（可选，留空自动取最佳）</label>
        <input id="topic_id" type="number" placeholder="填 1-10，指定用第几个选题" min="1" max="10">
      </div>

      <div class="btn-row">
        <button class="btn btn-primary" id="btn-start" onclick="startPipeline()">
          <span>▶</span> 开始生成
        </button>
        <button class="btn btn-danger" id="btn-stop" onclick="stopPipeline()" disabled>
          <span>■</span> 停止
        </button>
      </div>
    </div>

    <!-- 进度步骤 -->
    <div class="card">
      <div class="card-title">🚀 执行进度</div>
      <div class="steps" id="steps">
        <div class="step" id="s1"><span class="step-icon">📝</span><span class="step-label">生成选题方案</span><span class="step-badge">等待</span></div>
        <div class="step" id="s2"><span class="step-icon">✍️</span><span class="step-label">撰写口播文案</span><span class="step-badge">等待</span></div>
        <div class="step" id="s3"><span class="step-icon">🎬</span><span class="step-label">生成分镜脚本</span><span class="step-badge">等待</span></div>
        <div class="step" id="s4"><span class="step-icon">🖼️</span><span class="step-label">生成分镜图片</span><span class="step-badge">等待</span></div>
        <div class="step" id="s5"><span class="step-icon">🎙️</span><span class="step-label">生成配音音频</span><span class="step-badge">等待</span></div>
        <div class="step" id="s6"><span class="step-icon">🎥</span><span class="step-label">生成视频片段</span><span class="step-badge">等待</span></div>
        <div class="step" id="s7"><span class="step-icon">✂️</span><span class="step-label">FFmpeg 合成</span><span class="step-badge">等待</span></div>
        <div class="step" id="s8"><span class="step-icon">🏁</span><span class="step-label">输出最终视频</span><span class="step-badge">等待</span></div>
      </div>

      <div style="margin-top:20px; padding-top:16px; border-top:1px solid var(--border);">
        <div class="card-title">📁 输出文件</div>
        <div id="output-file" style="font-size:12px; color:var(--muted); margin-top:6px;">暂无</div>
      </div>
    </div>
  </div>

  <!-- 日志 -->
  <div class="log-wrap">
    <div class="log-header">
      <span>🖥 实时日志</span>
      <button class="log-clear" onclick="clearLog()">清空</button>
    </div>
    <div id="log-box"><span class="log-muted">等待启动...\n</span></div>
  </div>

</div>

<script>
let evtSource = null;
let elapsed = 0;
let timer = null;
let stepMap = {
  '[步骤1]': 's1', '[步骤2]': 's2', '[步骤3]': 's3',
  '[步骤4]': 's4', '[步骤5]': 's5', '[步骤6]': 's6',
  '[步骤7]': 's7', '[步骤8]': 's8',
};

function showError(msg) {
  const banner = document.getElementById('error-banner');
  banner.textContent = msg;
  banner.classList.add('show');
}
function hideError() {
  document.getElementById('error-banner').classList.remove('show');
}

function appendLog(text, cls) {
  const box = document.getElementById('log-box');
  const span = document.createElement('span');
  if (cls) span.className = cls;
  span.textContent = text + '\n';
  box.appendChild(span);
  box.scrollTop = box.scrollHeight;
}

function clearLog() {
  document.getElementById('log-box').innerHTML = '';
}

function setStatus(running, text) {
  document.getElementById('dot').className = 'status-dot' + (running ? ' running' : '');
  document.getElementById('status-text').textContent = text;
  document.getElementById('btn-start').disabled = running;
  document.getElementById('btn-stop').disabled = !running;
}

function setStep(id, state) {
  const el = document.getElementById(id);
  if (!el) return;
  el.className = 'step ' + state;
  const badge = el.querySelector('.step-badge');
  const labels = { active: '进行中', done: '完成', error: '失败' };
  badge.textContent = labels[state] || '等待';
}

function resetSteps() {
  for (let i = 1; i <= 8; i++) {
    const el = document.getElementById('s' + i);
    if (el) { el.className = 'step'; el.querySelector('.step-badge').textContent = '等待'; }
  }
}

function startTimer() {
  elapsed = 0;
  clearInterval(timer);
  document.getElementById('status-time').textContent = '⏱ 00:00';
  timer = setInterval(() => {
    elapsed++;
    const m = String(Math.floor(elapsed/60)).padStart(2,'0');
    const s = String(elapsed%60).padStart(2,'0');
    document.getElementById('status-time').textContent = `⏱ ${m}:${s}`;
  }, 1000);
}

function stopTimer() { clearInterval(timer); }

function checkConnection() {
  const badge = document.getElementById('conn-badge');
  badge.className = 'conn-badge checking';
  badge.textContent = '⏳ 检测中...';
  fetch('/status').then(r => r.json()).then(d => {
    if (d.running) {
      badge.className = 'conn-badge ok';
      badge.textContent = '✅ 运行中';
    } else {
      badge.className = 'conn-badge ok';
      badge.textContent = '✅ 已就绪';
    }
  }).catch(() => {
    badge.className = 'conn-badge fail';
    badge.textContent = '❌ 连接失败';
    showError('无法连接到服务 (http://localhost:7788)。\n请双击桌面「短视频工作流启动器.command」重启服务。');
  });
}

function startPipeline() {
  hideError();
  const topic = document.getElementById('topic').value.trim();
  if (!topic) { showError('请填写主题后再点击开始生成'); return; }

  // ▸▸▸ 按钮立即显示加载动效 ◂◂◂
  const btn = document.getElementById('btn-start');
  btn.innerHTML = '<span class="btn-spinner"></span> 启动中...';
  btn.disabled = true;

  // 先做一个快速连接测试
  fetch('/status').then(r => r.json()).then(statusData => {
    // 连接成功 → 正式开始
    const params = {
      topic: topic,
      features: '',
      platform: document.getElementById('platform').value,
      positioning: document.getElementById('positioning').value,
      visual_style: document.getElementById('visual_style').value,
      duration: parseInt(document.getElementById('duration').value) || 55,
      topic_id: document.getElementById('topic_id').value ? parseInt(document.getElementById('topic_id').value) : null,
    };

    clearLog();
    resetSteps();
    setStatus(true, '正在启动工作流...');
    startTimer();
    document.getElementById('output-file').textContent = '生成中...';
    appendLog('[启动] 连接正常，正在启动工作流...', 'log-info');
    appendLog('[启动] 主题：' + params.topic, '');

    // 订阅 SSE 日志流
    evtSource = new EventSource('/stream');
    evtSource.onmessage = (e) => {
      const line = e.data;

      let cls = '';
      if (line.includes('[OK]') || line.includes('✅') || line.includes('保存 →') || line.includes('通过')) cls = 'log-ok';
      else if (line.includes('错误') || line.includes('失败') || line.includes('Error')) cls = 'log-err';
      else if (line.includes('警告') || line.includes('跳过')) cls = 'log-warn';
      else if (line.startsWith('[步骤')) cls = 'log-info';
      appendLog(line, cls);

      for (const [key, sid] of Object.entries(stepMap)) {
        if (line.includes(key)) {
          const idx = parseInt(sid.replace('s',''));
          for (let i = 1; i < idx; i++) {
            const prev = document.getElementById('s'+i);
            if (prev && prev.className === 'step active') setStep('s'+i, 'done');
          }
          setStep(sid, 'active');
        }
      }
      if (line.includes('final_') && line.includes('.mp4')) {
        document.getElementById('output-file').textContent = line.trim();
      }
      if (line.includes('__DONE__')) {
        evtSource.close();
        setStatus(false, '✅ 生成完成！');
        stopTimer();
        btn.innerHTML = '<span>▶</span> 开始生成';
        for (let i = 1; i <= 8; i++) {
          const el = document.getElementById('s'+i);
          if (el && (el.className.includes('active') || el.className === 'step')) setStep('s'+i, 'done');
        }
      }
      if (line.includes('__ERROR__')) {
        evtSource.close();
        setStatus(false, '❌ 运行出错，查看日志');
        stopTimer();
        btn.innerHTML = '<span>▶</span> 开始生成';
        showError('工作流出错，请查看下方日志了解详情。');
      }
    };
    evtSource.onerror = () => {
      // SSE 断开不一定是错误（可能是正常的 __DONE__），先观察
    };

    // 发送启动请求
    setStatus(true, '工作流运行中...');
    fetch('/start', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(params)
    }).then(r => r.json()).then(data => {
      if (!data.ok) {
        appendLog('❌ 启动失败: ' + data.error, 'log-err');
        setStatus(false, '启动失败');
        stopTimer();
        btn.innerHTML = '<span>▶</span> 开始生成';
        showError('启动失败：' + data.error);
      }
    }).catch(err => {
      appendLog('❌ 网络错误: ' + err.message, 'log-err');
      setStatus(false, '连接失败');
      stopTimer();
      btn.innerHTML = '<span>▶</span> 开始生成';
      showError('无法连接到后端服务，请刷新页面后重试。');
    });
  }).catch(() => {
    // 连接测试失败
    btn.innerHTML = '<span>▶</span> 开始生成';
    btn.disabled = false;
    showError('❌ 无法连接到服务端 (localhost:7788)\n请双击桌面「短视频工作流启动器.command」重启服务。');
    checkConnection(); // 更新连接指示器
  });
}

function stopPipeline() {
  fetch('/stop', {method:'POST'}).then(r => r.json()).then(() => {
    setStatus(false, '已停止');
    stopTimer();
    if (evtSource) evtSource.close();
    appendLog('--- 用户手动停止 ---', 'log-warn');
    document.getElementById('btn-start').innerHTML = '<span>▶</span> 开始生成';
  });
}

// 页面加载后自动检测连接
window.addEventListener('load', checkConnection);
</script>
</body>
</html>"""

# ── 全局进程句柄 ──────────────────────────────────────────────
_proc: subprocess.Popen = None
_log_lines: list = []


def _enqueue_output(proc: subprocess.Popen):
    """在后台线程读取子进程 stdout，放入队列"""
    try:
        for line in iter(proc.stdout.readline, ""):
            line = line.rstrip("\n")
            _log_lines.append(line)
            log_queue.put(line)
        proc.stdout.close()
    except Exception:
        pass
    finally:
        proc.wait()
        run_state["running"] = False
        if proc.returncode == 0:
            log_queue.put("__DONE__")
        else:
            log_queue.put("__ERROR__")


@app.route("/")
def index():
    return render_template_string(HTML)


@app.route("/start", methods=["POST"])
def start():
    global _proc, _log_lines

    if run_state["running"]:
        return jsonify({"ok": False, "error": "已有任务运行中"})

    data = request.get_json()
    topic = data.get("topic", "AI工具")
    features = data.get("features", "")
    platform = data.get("platform", "抖音")
    positioning = data.get("positioning", "带货")
    visual_style = data.get("visual_style", "写实科幻")
    duration = int(data.get("duration", 55))
    topic_id = data.get("topic_id")  # None 或 int

    # 构建环境变量传参
    env = os.environ.copy()
    env["PYTHONUNBUFFERED"] = "1"  # 关键：强制子进程 stdout 实时输出
    env["PIPELINE_TOPIC"] = topic
    env["PIPELINE_FEATURES"] = features
    env["PIPELINE_PLATFORM"] = platform
    env["PIPELINE_POSITIONING"] = positioning
    env["PIPELINE_VISUAL_STYLE"] = visual_style
    env["PIPELINE_DURATION"] = str(duration)
    env["PIPELINE_TOPIC_ID"] = str(topic_id) if topic_id else ""

    _log_lines = []
    # 清空队列
    while not log_queue.empty():
        try:
            log_queue.get_nowait()
        except queue.Empty:
            break

    try:
        _proc = subprocess.Popen(
            [PYTHON, str(BASE_DIR / "pipeline.py")],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
            cwd=str(BASE_DIR),
            env=env,
        )
        run_state["running"] = True
        run_state["pid"] = _proc.pid
        run_state["start_time"] = datetime.now().isoformat()

        t = threading.Thread(target=_enqueue_output, args=(_proc,), daemon=True)
        t.start()

        return jsonify({"ok": True, "pid": _proc.pid})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)})


@app.route("/stop", methods=["POST"])
def stop():
    global _proc
    if _proc and _proc.poll() is None:
        _proc.terminate()
        time.sleep(0.5)
        if _proc.poll() is None:
            _proc.kill()
    run_state["running"] = False
    return jsonify({"ok": True})


@app.route("/stream")
def stream():
    """SSE 日志流"""
    def generate():
        while True:
            try:
                line = log_queue.get(timeout=30)
                yield f"data: {line}\n\n"
                if line in ("__DONE__", "__ERROR__"):
                    break
            except queue.Empty:
                yield "data: \n\n"  # keepalive
    return Response(generate(), mimetype="text/event-stream",
                    headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.route("/status")
def status():
    return jsonify(run_state)


if __name__ == "__main__":
    print("=" * 50)
    print("  短视频工作流 启动器")
    print("  访问 http://localhost:7788")
    print("=" * 50)
    app.run(host="0.0.0.0", port=7788, debug=False, threaded=True)
