#!/usr/bin/env python3
"""style-deconstruct 核心流水线：把任意参考视频拆解为『全局底座 + 语义镜头（全台词/素材源/动效原语）』标准资产包。

子命令（四步硬门禁）：
  1. python deconstruct.py prep <video.mp4> <workdir> [--crop x,y,w,h] [--asr-json cached.json]
       自动识别正片有效画幅（剔除录屏黑边与静态 App UI 栏）、提取词级时间戳 ASR 与静音段 dB 包络、
       检测排除字幕区的物理切刀（raw_cuts）并生成总览缩略图网格，输出 <workdir>/atoms.json。
  2. python deconstruct.py scaffold <workdir> <shots_plan.json>
       按 Agent 聚合好的语义镜头时间段 [t0, t1]，自动从 atoms.json 切出 100% 逐字台词与气口留白预填入
       <workdir>/breakdown.draft.json（防止大模型手写台词时缩写或漏句）。
  3. python deconstruct.py inspect-mg <workdir> <shot_id> [--t0 X --t1 Y] [--fps 1.5]
       对含 MG 动效的镜头按 1~2fps 抽取逐秒序列帧拼图 <workdir>/mg_inspect/<shot_id>_seq.jpg 并登记回执。
       未跑此命令留痕的镜头，validate 阶段不允许标记含『MG动效』。
  4. python deconstruct.py validate <breakdown.json> [--workdir <workdir>]
       执行 7 项硬规则校验（时间无缝闭合、防物理碎切、逐字台词字数防偷懒、素材源枚举交叉一致性、
       MG 抽帧回执核验、motion-vocabulary 原语白名单与禁补间 width/height 检查、配方覆盖率）。
  5. python deconstruct.py render <breakdown.json> --workdir <workdir> --out <report.md>
       先强制跑 validate；通过后自动截取每镜『起→承→合』三联帧，确定性渲染四层标准 Markdown 拆解表，
       并同步导出供下游剪辑技能直接消费的 <workdir>/style_pack.json。
"""
import glob
import json
import math
import os
import re
import subprocess
import sys
import wave

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL_DIR = os.path.dirname(HERE)


def _ensure_venv():
    """自动切换到带 numpy + PIL 的可用 venv（优先本技能 venv，其次复用兄弟技能 venv）。"""
    try:
        import numpy  # noqa: F401
        from PIL import Image  # noqa: F401
        return
    except ImportError:
        pass
    if os.environ.get("_DECONSTRUCT_REEXEC") == "1":
        raise SystemExit(
            "缺少依赖 numpy / Pillow。请先运行技能目录下的 install.ps1（Windows）或 bash install.sh（macOS/Linux）。"
        )
    home = os.path.expanduser("~")
    cands = [
        os.path.join(SKILL_DIR, "venv"),
        os.path.join(home, ".codex", "skills", "pixel-edit", "venv"),
        os.path.join(home, ".codex", "skills", "koubo-edit", "venv"),
        os.path.join(home, ".claude", "skills", "pixel-edit", "venv"),
        os.path.join(home, ".claude", "skills", "koubo-edit", "venv"),
    ]
    for v in cands:
        py = os.path.join(v, "Scripts", "python.exe") if os.name == "nt" else os.path.join(v, "bin", "python")
        if os.path.exists(py):
            env = dict(os.environ, _DECONSTRUCT_REEXEC="1")
            rc = subprocess.call([py, os.path.abspath(__file__)] + sys.argv[1:], env=env)
            sys.exit(rc)
    raise SystemExit("未找到可用的 Python 虚拟环境，请先运行 install.ps1 / install.sh 安装依赖。")


_ensure_venv()
import numpy as np  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

# ---------------- 常量与白名单 ----------------
ASSET_MIX_ENUM = {
    "纯口播",
    "纯外部素材",
    "纯MG动效",
    "口播 + 外部素材",
    "口播 + MG动效",
    "外部素材 + MG动效",
    "口播 + 外部素材 + MG动效",
}

MOTION_PRIMITIVES = {
    "burn-in": ("discrete-text-sequence", "1帧硬出字，零动画"),
    "fade_in": ("gsap-effects", "透明度柔和显现"),
    "fade_blur": ("focus-blur-resolve", "模糊转清晰显现"),
    "slide_bottom": ("waterfall-entry", "从下方平滑上浮进场"),
    "slide_top": ("waterfall-entry", "从上方平滑下落进场"),
    "slide_left": ("waterfall-entry", "从左侧平滑滑入"),
    "slide_right": ("waterfall-entry", "从右侧平滑滑入"),
    "scale_grow": ("spring-pop-entrance", "平滑缩放进场（power3.out，无回弹）"),
    "scale_punch": ("spring-pop-entrance", "弹性过冲弹出（back.out，限梗字/冲击数）"),
    "slam": ("kinetic-beat-slam", "从放大态重音砸入定格"),
    "kinetic-beat-slam": ("kinetic-beat-slam", "节拍驱动短句砸入"),
    "typewriter": ("discrete-text-sequence", "逐字符阶梯打字显现"),
    "word_reveal": ("dynamic-content-sequencing", "逐词错位显现"),
    "per-word-stagger": ("dynamic-content-sequencing", "多词/多行按口播错位进场"),
    "in-place-token-cycle": ("discrete-text-sequence", "原位数值/词牌阶梯跳变"),
    "swipe-reveal": ("css-marker-patterns", "clip-path 方向性擦除揭示"),
    "nudge-curve": ("nudge-curve", "群组平移腾位重构空间（常配已讲项压暗）"),
    "svg-path-draw": ("svg-path-draw", "SVG 路径/箭头/虚线 strokeDashoffset 自绘"),
    "stat-bars-and-fills": ("stat-bars-and-fills", "柱状图/进度条 scaleY/scaleX 阶梯生长"),
    "counting-dynamic-scale": ("counting-dynamic-scale", "数值代理连续滚动计数（配 tabular-nums）"),
    "chart-scrub-readout": ("chart-scrub-readout", "标尺/图表指针滑动高亮当前读数"),
    "depth-of-field-blur": ("depth-of-field-blur", "背景/非焦点层实时高斯虚化与压暗"),
    "rack-focus-dof": ("depth-of-field-blur", "前后景光学变焦景深切换（叶节点独立 --dof 模糊切换）"),
    "3d-camera-flight": ("3d-camera-flight", "preserve-3d 空间单摄像机推拉/环绕/横摇轨迹"),
    "3d-extrude-grow": ("3d-camera-flight", "实心五面体 3D 棱柱沿轴向立体挤压生长"),
    "z-zoom-through": ("3d-camera-flight", "跨镜 Z 轴穿门/俯冲无缝空间转场"),
    "card-morph-anchor": ("card-morph-anchor", "卡片等比缩放平移回挂至安全区锚点"),
    "fixed-anchor-cycle": ("fixed-anchor-cycle", "前景文字/组件跨多刀锁定不动，仅底层切换"),
    "viewport-pan-scrub": ("viewport-change", "外框裁切、内部轨道长条 translateX 平移"),
    "chromatic-glitch": ("chromatic-glitch", "故障噪点/RGB错位步进闪切"),
    "keyword-glow": ("asr-keyword-glow", "重音词发光缩放包络"),
    "marker-highlight": ("css-marker-patterns", "荧光笔色条 scaleX 横向涂抹"),
    "tracking-callout": ("ai-tracking-box", "人物/目标归一化坐标跟随标签"),
    "scale_pulse": ("sine-wave-loop", "有限次数节拍微脉冲"),
    "subtle-jitter": ("sine-wave-loop", "静止保持期极低幅微颤保活"),
    "fade_out": ("gsap-effects", "透明度平滑退场"),
}

PHASES = {"entry", "development", "emphasis", "hold", "handoff", "exit"}
FORBIDDEN_RECIPE_PATTERNS = [
    (r"\b(width|height)\s*[:=]", "禁止直接补间 width/height（会导致布局重排，请改用 scale/scaleX/scaleY 或 clip-path）"),
    (r"\b(top|left)\s*[:=]", "禁止直接补间 top/left（请改用 transform x/y）"),
    (r"letter-spacing", "禁止补间 letter-spacing（会导致文字重排抖动）"),
    (r"Math\.random|Date\.now", "禁止非确定性随机或时钟函数"),
    (r"repeat\s*:\s*-1", "禁止无限循环 repeat: -1（破坏帧寻址确定性）"),
]


# ---------------- 工具函数 ----------------
def jload(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def jsave(path, obj):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)


def probe_video(path):
    r = subprocess.run(
        [
            "ffprobe", "-v", "error", "-select_streams", "v:0",
            "-show_entries", "stream=width,height,r_frame_rate:format=duration",
            "-of", "json", path,
        ],
        capture_output=True, text=True,
    )
    if r.returncode != 0:
        raise SystemExit(f"ffprobe 读取视频失败：{path}\n{r.stderr}")
    info = json.loads(r.stdout)
    st = info["streams"][0]
    num, den = (st.get("r_frame_rate") or "30/1").split("/")
    fps = round(float(num) / max(float(den), 1.0), 2)
    return float(info["format"]["duration"]), int(st["width"]), int(st["height"]), fps


def detect_active_crop(video_path, dur, w, h):
    """用多帧时域标准差自动剥离手机录屏的上下黑边与静态 App UI 栏。"""
    n_samples = 24
    ts = [dur * (i + 1) / (n_samples + 1) for i in range(n_samples)]
    frames = []
    for t in ts:
        raw = subprocess.run(
            [
                "ffmpeg", "-v", "error", "-ss", f"{t:.2f}", "-i", video_path,
                "-frames:v", "1", "-pix_fmt", "gray", "-f", "rawvideo", "-",
            ],
            capture_output=True,
        ).stdout
        if len(raw) == w * h:
            frames.append(np.frombuffer(raw, np.uint8).reshape(h, w).astype(np.float32))
    if len(frames) < 6:
        return [0, 0, w, h], _guess_aspect(w, h)
    arr = np.stack(frames, axis=0)
    row_std = arr.std(axis=0).mean(axis=1)
    col_std = arr.std(axis=0).mean(axis=0)
    r_idx = np.where(row_std > 8.0)[0]
    c_idx = np.where(col_std > 8.0)[0]
    if len(r_idx) < h * 0.2 or len(c_idx) < w * 0.2:
        return [0, 0, w, h], _guess_aspect(w, h)
    # 找最长的连续高动态行区间（排除顶部偶发通知或底部滚动条）
    gaps = np.where(np.diff(r_idx) > max(6, int(h * 0.03)))[0]
    splits = np.split(r_idx, gaps + 1)
    best_r = max(splits, key=len)
    y0, y1 = int(best_r[0]), int(best_r[-1]) + 1
    x0, x1 = int(c_idx[0]), int(c_idx[-1]) + 1
    # 对齐偶数像素供 ffmpeg 使用
    x0 = (x0 // 2) * 2
    y0 = (y0 // 2) * 2
    cw = ((x1 - x0) // 2) * 2
    ch = ((y1 - y0) // 2) * 2
    if cw >= w * 0.94 and ch >= h * 0.92:
        return [0, 0, w, h], _guess_aspect(w, h)
    # 若宽度接近满宽但高度显著收窄（典型竖屏录横版视频），保持全宽
    if cw >= w * 0.85:
        x0, cw = 0, (w // 2) * 2
    return [x0, y0, cw, ch], _guess_aspect(cw, ch)


def _guess_aspect(w, h):
    r = w / max(h, 1)
    cands = [("16:9", 16 / 9), ("4:3", 4 / 3), ("1:1", 1.0), ("3:4", 3 / 4), ("9:16", 9 / 16)]
    return min(cands, key=lambda kv: abs(kv[1] - r))[0]


def run_asr(wav_path):
    """优先调用本地 sherpa_onnx SenseVoice（词级时间戳最快），其次回退 faster_whisper。"""
    home = os.path.expanduser("~")
    model_dirs = [
        os.path.join(SKILL_DIR, "models", "sherpa-onnx-sense-voice-zh-en-ja-ko-yue-2024-07-17"),
        os.path.join(home, ".codex", "skills", "pixel-edit", "scripts", "sherpa-onnx-sense-voice-zh-en-ja-ko-yue-2024-07-17"),
        os.path.join(home, ".claude", "skills", "pixel-edit", "scripts", "sherpa-onnx-sense-voice-zh-en-ja-ko-yue-2024-07-17"),
    ]
    vad_files = [
        os.path.join(SKILL_DIR, "models", "silero_vad.onnx"),
        os.path.join(home, ".codex", "skills", "pixel-edit", "scripts", "silero_vad.onnx"),
        os.path.join(home, ".claude", "skills", "pixel-edit", "scripts", "silero_vad.onnx"),
    ]
    md = next((p for p in model_dirs if os.path.isdir(p)), None)
    vf = next((p for p in vad_files if os.path.exists(p)), None)
    try:
        import sherpa_onnx
        if md and vf:
            w = wave.open(wav_path)
            sr = w.getframerate()
            x = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768.0
            rec = sherpa_onnx.OfflineRecognizer.from_sense_voice(
                model=os.path.join(md, "model.int8.onnx"),
                tokens=os.path.join(md, "tokens.txt"),
                language="zh", use_itn=True, num_threads=4,
            )
            cfg = sherpa_onnx.VadModelConfig()
            cfg.silero_vad.model = vf
            cfg.silero_vad.min_silence_duration = 0.25
            cfg.silero_vad.min_speech_duration = 0.2
            cfg.silero_vad.max_speech_duration = 15
            cfg.sample_rate = sr
            vad = sherpa_onnx.VoiceActivityDetector(cfg, buffer_size_in_seconds=300)
            segs = []

            def drain():
                while not vad.empty():
                    s = vad.front
                    st = rec.create_stream()
                    st.accept_waveform(sr, s.samples)
                    rec.decode_stream(st)
                    res = st.result
                    t0 = s.start / sr
                    segs.append({
                        "start": round(t0, 2),
                        "end": round(t0 + len(s.samples) / sr, 2),
                        "text": res.text,
                        "tokens": [{"t": tk, "s": round(t0 + ts, 2)} for tk, ts in zip(res.tokens, res.timestamps)],
                    })
                    vad.pop()

            win = cfg.silero_vad.window_size
            for i in range(0, len(x), win):
                vad.accept_waveform(x[i:i + win])
                drain()
            vad.flush()
            drain()
            return segs
    except ImportError:
        pass

    try:
        from faster_whisper import WhisperModel
        m = WhisperModel("small", device="auto", compute_type="int8")
        segments, _ = m.transcribe(wav_path, language="zh", word_timestamps=True, vad_filter=True)
        segs = []
        for s in segments:
            tks = [{"t": wd.word, "s": round(wd.start, 2)} for wd in (s.words or [])]
            if not tks and s.text:
                step = (s.end - s.start) / max(len(s.text), 1)
                tks = [{"t": ch, "s": round(s.start + idx * step, 2)} for idx, ch in enumerate(s.text)]
            segs.append({"start": round(s.start, 2), "end": round(s.end, 2), "text": s.text.strip(), "tokens": tks})
        return segs
    except ImportError:
        raise SystemExit("未检测到 sherpa_onnx 或 faster_whisper，请运行 install.ps1 / install.sh 安装转写依赖，或传入 --asr-json。")


def cjk_count(text):
    """统计有效正文字数（先剔除括号内的无台词气口/间奏说明）。"""
    cleaned = re.sub(r"[（(][^）)]*(?:间奏|留白|气口|无口播|无台词|静音|收片|彩蛋)[^）)]*[）)]", "", text)
    return len(re.findall(r"[\u4e00-\u9fffA-Za-z0-9]", cleaned))


# ---------------- Step 1: prep ----------------
def cmd_prep(video_path, workdir, crop_override=None, asr_json=None):
    video_path = os.path.abspath(video_path)
    workdir = os.path.abspath(workdir)
    os.makedirs(workdir, exist_ok=True)
    dur, w, h, fps = probe_video(video_path)
    if crop_override:
        crop = [int(v) for v in crop_override.split(",")]
        aspect = _guess_aspect(crop[2], crop[3])
    else:
        crop, aspect = detect_active_crop(video_path, dur, w, h)
    cx, cy, cw, ch = crop
    print(f"[prep] 视频时长 {dur:.2f}s | 原始 {w}x{h} @{fps}fps | 有效正片区 crop={crop} ({aspect})", flush=True)

    # 1. 提取音频与词级 ASR + 静音段 dB 包络
    wav_path = os.path.join(workdir, "audio_16k.wav")
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-i", video_path, "-ac", "1", "-ar", "16000", wav_path],
        check=True,
    )
    segs = jload(asr_json) if asr_json and os.path.exists(asr_json) else run_asr(wav_path)

    wf = wave.open(wav_path)
    pcm = np.frombuffer(wf.readframes(wf.getnframes()), np.int16).astype(np.float32) / 32768.0

    def rms_db(a, b):
        s0, s1 = max(0, int(a * 16000)), min(len(pcm), int(b * 16000))
        if s1 <= s0 + 160:
            return -60.0
        seg = pcm[s0:s1]
        return round(float(20 * np.log10(np.sqrt((seg ** 2).mean()) + 1e-9)), 1)

    speech_samples = [pcm[int(s["start"] * 16000):int(s["end"] * 16000)] for s in segs if s["end"] > s["start"]]
    speech_db = round(float(20 * np.log10(np.sqrt((np.concatenate(speech_samples) ** 2).mean()) + 1e-9)), 1) if speech_samples else -20.0
    total_chars = sum(cjk_count(s["text"]) for s in segs)
    total_speech_sec = sum(max(0.0, s["end"] - s["start"]) for s in segs)
    speech_cps = round(total_chars / max(total_speech_sec, 1.0), 2)

    audio_gaps = []
    pts = [(0.0, segs[0]["start"])] if segs and segs[0]["start"] > 0.8 else []
    pts += [(a["end"], b["start"]) for a, b in zip(segs, segs[1:]) if b["start"] - a["end"] >= 0.8]
    if segs and dur - segs[-1]["end"] >= 0.8:
        pts.append((segs[-1]["end"], dur))
    for a, b in pts:
        db = rms_db(a + 0.1, b - 0.1)
        tag = "BGM推高/音效间奏" if db > speech_db - 6 else ("骤停静音留白" if db < -32 else "换气留白")
        audio_gaps.append({"t0": round(a, 2), "t1": round(b, 2), "dur": round(b - a, 2), "rms_db": db, "hint": tag})

    # 2. 排除底部 24% 字幕区的物理切刀检测（15fps 采样兼顾速度与精度）
    sw, sh_px, sfps = 96, 54, 15
    vf_str = f"crop={cw}:{ch}:{cx}:{cy},fps={sfps},scale={sw}:{sh_px}"
    raw = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", video_path, "-vf", vf_str, "-pix_fmt", "rgb24", "-f", "rawvideo", "-"],
        capture_output=True,
    ).stdout
    nf = len(raw) // (sw * sh_px * 3)
    F = np.frombuffer(raw[:nf * sw * sh_px * 3], np.uint8).reshape(nf, sh_px, sw, 3).astype(np.float32)
    F_top = F[:, :int(sh_px * 0.76), :, :]
    diff = np.abs(np.diff(F_top, axis=0)).mean(axis=(1, 2, 3))
    thr = max(11.5, float(np.percentile(diff, 96.5)))
    cut_frames = [0]
    for i in range(1, len(diff) - 1):
        if diff[i] > thr and diff[i] >= diff[i - 1] and diff[i] >= diff[i + 1]:
            if (i + 1) - cut_frames[-1] >= int(0.3 * sfps):
                cut_frames.append(i + 1)
    cut_frames.append(nf)
    raw_cuts = [
        {"idx": k + 1, "t0": round(a / sfps, 2), "t1": round(min(dur, b / sfps), 2), "dur": round(min(dur, b / sfps) - a / sfps, 2)}
        for k, (a, b) in enumerate(zip(cut_frames, cut_frames[1:]))
    ]
    if raw_cuts:
        raw_cuts[-1]["t1"] = round(dur, 2)
        raw_cuts[-1]["dur"] = round(dur - raw_cuts[-1]["t0"], 2)

    # 3. 生成带时间标签的全局缩略图网格（每 5 秒一帧，8x4 每张覆盖 160 秒）
    ov_dir = os.path.join(workdir, "overview")
    os.makedirs(ov_dir, exist_ok=True)
    step_sec = 5
    ov_times = list(range(0, int(dur), step_sec))
    tw, th = 240, max(135, int(240 * ch / max(cw, 1)))
    per_sheet = 32
    sheets = []
    for s_idx in range(0, len(ov_times), per_sheet):
        batch = ov_times[s_idx:s_idx + per_sheet]
        cols = 8
        rows = math.ceil(len(batch) / cols)
        canvas = Image.new("RGB", (cols * tw, rows * th), (18, 18, 22))
        dr = ImageDraw.Draw(canvas)
        for k, t in enumerate(batch):
            tmp = os.path.join(ov_dir, "_t.jpg")
            subprocess.run(
                [
                    "ffmpeg", "-v", "error", "-y", "-ss", str(t), "-i", video_path,
                    "-frames:v", "1", "-vf", f"crop={cw}:{ch}:{cx}:{cy},scale={tw}:{th}", "-q:v", "4", tmp,
                ]
            )
            if os.path.exists(tmp):
                im = Image.open(tmp)
                r_i, c_i = divmod(k, cols)
                canvas.paste(im, (c_i * tw, r_i * th))
                dr.rectangle([c_i * tw, r_i * th, c_i * tw + 68, r_i * th + 18], fill=(0, 0, 0))
                dr.text((c_i * tw + 4, r_i * th + 3), f"{t}s", fill=(255, 235, 59))
                os.remove(tmp)
        sp = os.path.join(ov_dir, f"overview_{s_idx // per_sheet + 1:02d}.jpg")
        canvas.save(sp, quality=85)
        sheets.append(sp)

    atoms = {
        "video": {
            "path": video_path,
            "duration_sec": round(dur, 2),
            "raw_resolution": [w, h],
            "active_crop": crop,
            "effective_aspect": aspect,
            "fps": fps,
        },
        "audio_summary": {
            "speech_db": speech_db,
            "speech_rate_cps": speech_cps,
            "total_chars": total_chars,
            "notable_gaps": audio_gaps,
        },
        "raw_cut_count": len(raw_cuts),
        "raw_cuts": raw_cuts,
        "utterances": segs,
        "overview_sheets": sheets,
    }
    out_atoms = os.path.join(workdir, "atoms.json")
    jsave(out_atoms, atoms)
    print(f"[prep] 完成：{len(raw_cuts)} 个物理切刀，{len(segs)} 段语音，语速 {speech_cps} 字/秒 -> {out_atoms}", flush=True)


# ---------------- Step 2: scaffold ----------------
def slice_verbatim(atoms, t0, t1):
    tokens = [tk for u in atoms["utterances"] for tk in u.get("tokens", [])]
    selected = [tk for tk in tokens if (t0 - 0.04) <= tk["s"] < (t1 - 0.02)]
    text = "".join(tk["t"] for tk in selected).strip()
    gaps = [
        g for g in atoms["audio_summary"]["notable_gaps"]
        if g["t0"] >= t0 - 0.2 and g["t1"] <= t1 + 0.2 and g["dur"] >= 1.2
    ]
    gap_notes = [f"（{g['t0']}–{g['t1']}s {g['hint']}）" for g in gaps]
    if gap_notes:
        text = (text + " " + " ".join(gap_notes)).strip()
    return text or f"（{t0}–{t1}s 纯音乐/画面间奏，无口播）"


def cmd_scaffold(workdir, plan_path):
    atoms = jload(os.path.join(workdir, "atoms.json"))
    plan = jload(plan_path)
    v = atoms["video"]
    shots_in = plan["shots"] if isinstance(plan, dict) else plan
    draft_shots = []
    for s in shots_in:
        t0, t1 = round(float(s["t0"]), 2), round(float(s["t1"]), 2)
        d = max(t1 - t0, 0.3)
        st = s.get("strip_times") or [round(t0 + d * 0.18, 2), round(t0 + d * 0.52, 2), round(t0 + d * 0.85, 2)]
        sub_cuts = [c for c in atoms["raw_cuts"] if c["t0"] >= t0 - 0.15 and c["t1"] <= t1 + 0.15]
        draft_shots.append({
            "id": s["id"],
            "t0": t0,
            "t1": t1,
            "strip_times": st,
            "semantic_role": s.get("semantic_role", "待填语义功能"),
            "pattern_id": s.get("pattern_id", "P1"),
            "verbatim_script": slice_verbatim(atoms, t0, t1),
            "asset_mix": s.get("asset_mix", "口播 + 外部素材"),
            "sources": s.get("sources", {"aroll": "待填", "broll": [], "mg_layer": "无"}),
            "visual_flow": s.get("visual_flow", f"包含约 {max(1, len(sub_cuts))} 个物理子切刀，待补充具体编排顺序"),
            "camera_and_transition": s.get("camera_and_transition", "待填运镜与转场"),
            "mg_animations": s.get("mg_animations", []),
        })
    ref_res = {"16:9": [1920, 1080], "9:16": [1080, 1920], "3:4": [1080, 1440], "4:3": [1440, 1080], "1:1": [1080, 1080]}[v["effective_aspect"]]
    draft = {
        "schema_version": "1.0",
        "style_id": plan.get("style_id", "custom-style") if isinstance(plan, dict) else "custom-style",
        "style_name": plan.get("style_name", "待命名剪辑风格") if isinstance(plan, dict) else "待命名剪辑风格",
        "sample_video": v,
        "global": {
            "canvas": {"aspect": v["effective_aspect"], "reference_resolution": ref_res, "fps": int(round(v["fps"]))},
            "safe_areas": {"subtitle_zone": "待填", "reserved_zones": "待填", "content_bounds": "待填"},
            "subtitle": {
                "enabled": True, "position": "待填", "font_desc": "待填", "fill": "#FFFFFF",
                "stroke": "待填", "background_bar": "无", "bilingual": "只中文",
                "segmentation_rule": "待填", "entry_primitive": "burn-in",
            },
            "progress_bar": {"enabled": False, "spec": "无"},
            "palette": {
                "aroll_tone": "待填", "graphic_bg": "待填", "card_surface": "待填",
                "accent_primary": "待填", "accent_warn": "待填", "contrast_logic": "待填",
            },
            "portrait_anchor": {"present": True, "framing": "待填", "camera_rule": "待填", "jumpcut_policy": "待填"},
            "audio_rhythm": {
                "speech_rate_cps": atoms["audio_summary"]["speech_rate_cps"],
                "cut_trigger_rule": "待填", "bgm_strategy": "待填", "motion_doctrine": "严肃图卡默认 power3.out 平滑落定；仅冲击数与吐槽梗使用 back.out",
            },
        },
        "shots": draft_shots,
        "patterns": [],
    }
    out_p = os.path.join(workdir, "breakdown.draft.json")
    jsave(out_p, draft)
    print(f"[scaffold] 已生成 {len(draft_shots)} 个语义镜头的逐字台词预填草稿 -> {out_p}", flush=True)


# ---------------- Step 3: inspect-mg ----------------
def cmd_inspect_mg(workdir, shot_id, t0_ov=None, t1_ov=None, fps=1.5):
    atoms = jload(os.path.join(workdir, "atoms.json"))
    v = atoms["video"]
    cx, cy, cw, ch = v["active_crop"]
    t0, t1 = t0_ov, t1_ov
    if t0 is None or t1 is None:
        for cand in ("breakdown.json", "breakdown.draft.json"):
            cp = os.path.join(workdir, cand)
            if os.path.exists(cp):
                hit = next((s for s in jload(cp).get("shots", []) if s["id"] == shot_id), None)
                if hit:
                    t0 = t0 if t0 is not None else hit["t0"]
                    t1 = t1 if t1 is not None else hit["t1"]
                    break
    if t0 is None or t1 is None:
        raise SystemExit(f"找不到镜头 {shot_id} 的起止时间，请用 --t0 和 --t1 显式指定。")
    t0, t1 = float(t0), float(t1)
    dur = max(0.5, t1 - t0)
    # 最多采 12 帧拼成 4x3 或 5x2，保证大图清晰可读
    n_frames = min(12, max(4, int(round(dur * fps))))
    ts = [t0 + dur * (k + 0.5) / n_frames for k in range(n_frames)]
    mg_dir = os.path.join(workdir, "mg_inspect")
    os.makedirs(mg_dir, exist_ok=True)
    tw, th = 280, max(158, int(280 * ch / max(cw, 1)))
    cols = min(4, n_frames)
    rows = math.ceil(n_frames / cols)
    sheet = Image.new("RGB", (cols * tw, rows * th), (16, 18, 24))
    dr = ImageDraw.Draw(sheet)
    for k, t in enumerate(ts):
        tmp = os.path.join(mg_dir, "_f.jpg")
        subprocess.run(
            [
                "ffmpeg", "-v", "error", "-y", "-ss", f"{t:.2f}", "-i", v["path"],
                "-frames:v", "1", "-vf", f"crop={cw}:{ch}:{cx}:{cy},scale={tw}:{th}:flags=lanczos", "-q:v", "3", tmp,
            ]
        )
        if os.path.exists(tmp):
            im = Image.open(tmp)
            r_i, c_i = divmod(k, cols)
            sheet.paste(im, (c_i * tw, r_i * th))
            dr.rectangle([c_i * tw, r_i * th, c_i * tw + 82, r_i * th + 20], fill=(0, 0, 0))
            dr.text((c_i * tw + 5, r_i * th + 4), f"t={t:.2f}s", fill=(255, 235, 59))
            os.remove(tmp)
    out_img = os.path.join(mg_dir, f"{shot_id}_seq.jpg")
    sheet.save(out_img, quality=88)
    rec_path = os.path.join(mg_dir, "receipts.json")
    rec = jload(rec_path) if os.path.exists(rec_path) else {}
    rec[shot_id] = {"t0": round(t0, 2), "t1": round(t1, 2), "frames": len(ts), "image": out_img}
    jsave(rec_path, rec)
    print(f"[inspect-mg] 已采样 {len(ts)} 帧生成动效序列图 -> {out_img}（请用读图工具查看后再填写 mg_animations）", flush=True)


# ---------------- Step 4: validate ----------------
def validate_data(bd, workdir=None):
    errs = []
    for k in ("schema_version", "style_id", "style_name", "sample_video", "global", "shots", "patterns"):
        if k not in bd:
            errs.append(f"顶层缺少必填字段：{k}")
    if errs:
        return errs

    g = bd["global"]
    for gk in ("canvas", "safe_areas", "subtitle", "progress_bar", "palette", "portrait_anchor", "audio_rhythm"):
        if gk not in g:
            errs.append(f"global 缺少必填模块：{gk}")
    # 检查是否有未填完的占位词
    g_str = json.dumps(g, ensure_ascii=False)
    if "待填" in g_str:
        errs.append("global 中仍含有未填写的『待填』占位符")

    shots = bd["shots"]
    if not shots:
        errs.append("shots 不能为空")
        return errs

    dur = float(bd["sample_video"]["duration_sec"])
    if shots[0]["t0"] > 0.25:
        errs.append(f"首镜 S01 起点为 {shots[0]['t0']}s，未从 0.0s 开始覆盖全片")
    if abs(shots[-1]["t1"] - dur) > 0.6:
        errs.append(f"末镜 {shots[-1]['id']} 终点为 {shots[-1]['t1']}s，未覆盖到视频总长 {dur}s")

    # 粒度护栏：防止退化成物理碎切刀
    mean_dur = sum(s["t1"] - s["t0"] for s in shots) / len(shots)
    if len(shots) > 6 and mean_dur < 3.0:
        errs.append(
            f"当前平均镜头时长仅 {mean_dur:.2f}s（共 {len(shots)} 镜），疑似按物理换画面碎切！请按『语义意群 + 视觉闭环』合并同类连切与 A-B-A 穿插。"
        )

    atoms = jload(os.path.join(workdir, "atoms.json")) if workdir and os.path.exists(os.path.join(workdir, "atoms.json")) else None
    receipts = (
        jload(os.path.join(workdir, "mg_inspect", "receipts.json"))
        if workdir and os.path.exists(os.path.join(workdir, "mg_inspect", "receipts.json"))
        else None
    )

    seen_ids = set()
    for i, s in enumerate(shots):
        sid = s.get("id", f"idx_{i}")
        if sid in seen_ids:
            errs.append(f"{sid}: 镜号重复")
        seen_ids.add(sid)
        if s["t1"] <= s["t0"]:
            errs.append(f"{sid}: t1({s['t1']}) 必须大于 t0({s['t0']})")
        if i > 0 and abs(s["t0"] - shots[i - 1]["t1"]) > 0.15:
            errs.append(f"{sid}: 起点 {s['t0']}s 与上一镜终点 {shots[i - 1]['t1']}s 不连续（存在时间空洞或重叠）")
        for st in s.get("strip_times", []):
            if not (s["t0"] - 0.05 <= st <= s["t1"] + 0.05):
                errs.append(f"{sid}: strip_times 中的 {st}s 超出该镜头区间 [{s['t0']}, {s['t1']}]")

        # 完整台词防偷懒校验
        scr = s.get("verbatim_script", "").strip()
        if not scr or "待填" in scr:
            errs.append(f"{sid}: verbatim_script 未填写")
        if re.search(r"\.{3,}|…{1,}|（略）|\[略\]|省略", scr):
            errs.append(f"{sid}: verbatim_script 含有省略号或『略』，必须保留该镜头 100% 完整逐字台词！")
        if atoms:
            expected_raw = slice_verbatim(atoms, s["t0"], s["t1"])
            exp_n = cjk_count(expected_raw)
            got_n = cjk_count(scr)
            if exp_n >= 15 and got_n < exp_n * 0.80:
                errs.append(f"{sid}: 台词字数（{got_n}字）明显少于该时段 ASR 识别字数（{exp_n}字），疑似缩写漏句！")

        # 素材来源枚举与交叉一致性校验
        mix = s.get("asset_mix")
        if mix not in ASSET_MIX_ENUM:
            errs.append(f"{sid}: asset_mix『{mix}』不合法，可选：{sorted(ASSET_MIX_ENUM)}")
        else:
            src = s.get("sources", {})
            aroll = (src.get("aroll") or "").strip()
            broll = src.get("broll") or []
            mg_anims = s.get("mg_animations") or []
            has_a = "口播" in mix
            has_b = "外部素材" in mix
            has_m = "MG动效" in mix
            if has_a and (not aroll or aroll == "无"):
                errs.append(f"{sid}: asset_mix 含『口播』，但 sources.aroll 为空或写了『无』")
            if not has_a and aroll not in ("无", "无（仅旁白）", "无（仅人声旁白）", ""):
                errs.append(f"{sid}: asset_mix 不含『口播』，但 sources.aroll 写了『{aroll}』")
            if has_b and len(broll) == 0:
                errs.append(f"{sid}: asset_mix 含『外部素材』，但 sources.broll 清单为空 []")
            if not has_b and len(broll) > 0:
                errs.append(f"{sid}: asset_mix 不含『外部素材』，但 sources.broll 非空")
            if has_m and len(mg_anims) == 0:
                errs.append(f"{sid}: asset_mix 含『MG动效』，但 mg_animations 拆解列表为空 []")
            if not has_m and len(mg_anims) > 0:
                errs.append(f"{sid}: asset_mix 不含『MG动效』，但 mg_animations 却有内容")
            if has_m and receipts is not None and sid not in receipts:
                errs.append(
                    f"{sid}: 标记含『MG动效』但未找到逐秒抽帧回执！请先运行 `deconstruct.py inspect-mg <workdir> {sid}` 查看序列图后再拆解动效。"
                )

        # 动效原语白名单与物理参数校验
        for k, anim in enumerate(s.get("mg_animations", [])):
            prim = anim.get("primitive")
            if prim not in MOTION_PRIMITIVES:
                errs.append(f"{sid}.mg_animations[{k}]: 原语『{prim}』不在 motion-vocabulary 白名单内！可选：{sorted(MOTION_PRIMITIVES)}")
            if anim.get("phase") not in PHASES:
                errs.append(f"{sid}.mg_animations[{k}]: phase『{anim.get('phase')}』不合法，可选：{sorted(PHASES)}")
            for field in ("target", "rule_id", "trigger_cue", "recipe"):
                if not (anim.get(field) or "").strip():
                    errs.append(f"{sid}.mg_animations[{k}]: 缺少必填字段 {field}")
            rec_txt = anim.get("recipe", "")
            for pat, msg in FORBIDDEN_RECIPE_PATTERNS:
                if re.search(pat, rec_txt):
                    errs.append(f"{sid}.mg_animations[{k}] ({anim.get('target')}): {msg}")

    # 编排配方覆盖校验
    patterns = bd.get("patterns", [])
    pat_ids = {p["id"] for p in patterns}
    if not pat_ids:
        errs.append("patterns 编排配方表不能为空（需将逐镜头表聚类为可复刻的标准配方 P1..Pn）")
    for s in shots:
        if s.get("pattern_id") not in pat_ids:
            errs.append(f"{s['id']}: pattern_id『{s.get('pattern_id')}』未在 patterns 列表中定义")
    for p in patterns:
        if not (p.get("fallback_when_no_broll") or "").strip():
            errs.append(f"pattern {p.get('id')}: 必须填写 fallback_when_no_broll（普通用户无外部素材时的自动降级方案）")

    return errs


def cmd_validate(bd_path, workdir=None):
    bd = jload(bd_path)
    errs = validate_data(bd, workdir)
    if errs:
        print(f"❌ 校验未通过（共 {len(errs)} 处违规）：", flush=True)
        for e in errs:
            print(f"  - {e}", flush=True)
        sys.exit(1)
    print(f"✅ OK：{bd['style_name']}（{len(bd['shots'])} 个语义镜头，{len(bd['patterns'])} 种标准配方）全部通过双层 Schema 与动效词汇校验！", flush=True)


# ---------------- Step 5: render ----------------
def _esc(s):
    return str(s).replace("|", "｜").replace("\n", "<br>")


def _generate_strips(bd, workdir):
    v = bd["sample_video"]
    if not os.path.exists(v["path"]):
        return {}
    cx, cy, cw, ch = v.get("active_crop") or [0, 0, v["raw_resolution"][0], v["raw_resolution"][1]]
    sdir = os.path.join(workdir, "strips")
    os.makedirs(sdir, exist_ok=True)
    tw, th = 192, max(108, int(192 * ch / max(cw, 1)))
    out_map = {}
    for s in bd["shots"]:
        sp = os.path.join(sdir, f"{s['id']}.jpg")
        if not os.path.exists(sp):
            strip = Image.new("RGB", (tw * 3 + 8, th), (20, 20, 24))
            dr = ImageDraw.Draw(strip)
            for j, t in enumerate(s["strip_times"]):
                tmp = os.path.join(sdir, "_tmp.jpg")
                subprocess.run(
                    [
                        "ffmpeg", "-v", "error", "-y", "-ss", f"{t:.2f}", "-i", v["path"],
                        "-frames:v", "1", "-vf", f"crop={cw}:{ch}:{cx}:{cy},scale={tw}:{th}:flags=lanczos", "-q:v", "3", tmp,
                    ]
                )
                if os.path.exists(tmp):
                    im = Image.open(tmp)
                    x = j * (tw + 4)
                    strip.paste(im, (x, 0))
                    dr.rectangle([x, 0, x + 54, 17], fill=(0, 0, 0))
                    dr.text((x + 4, 2), f"{t:.1f}s", fill=(255, 230, 50))
                    os.remove(tmp)
            strip.save(sp, quality=85)
        out_map[s["id"]] = sp.replace("\\", "/")
    return out_map


def cmd_render(bd_path, workdir, out_md):
    bd = jload(bd_path)
    errs = validate_data(bd, workdir)
    if errs:
        print("❌ 渲染中止，请先修复以下校验错误：", flush=True)
        for e in errs:
            print(f"  - {e}", flush=True)
        sys.exit(1)

    workdir = os.path.abspath(workdir)
    strips = _generate_strips(bd, workdir)
    v = bd["sample_video"]
    g = bd["global"]
    shots = bd["shots"]

    lines = [
        f"# 「{bd['style_name']}」剪辑与动效风格拆解报告",
        "",
        f"- **参考样片**：[{os.path.basename(v['path'])}](file:///{v['path'].replace(os.sep, '/')})（总长 `{v['duration_sec']}s` · 有效画幅 `{v['effective_aspect']}` · `{v['fps']} fps`）",
        f"- **语义镜头数**：共 **{len(shots)} 镜**（平均每镜 `{v['duration_sec']/len(shots):.1f}s`） | **可复刻标准配方**：**{len(bd['patterns'])} 种**",
        "",
        "---",
        "",
        "## 第一层：全局属性表（Video-Level Invariants）",
        "",
        "| 全局维度 | 属性项 | 拆解设定值 |",
        "|---|---|---|",
        f"| **画幅与基准** | 画幅 / 参考分辨率 / 帧率 | `{g['canvas']['aspect']}`（`{g['canvas']['reference_resolution'][0]}×{g['canvas']['reference_resolution'][1]}`，`{g['canvas']['fps']} fps`） |",
        f"| **安全区规范** | 保留区 / 字幕区 / 内容边界 | 保留区：{_esc(g['safe_areas']['reserved_zones'])}；字幕区：{_esc(g['safe_areas']['subtitle_zone'])}；内容区：{_esc(g['safe_areas']['content_bounds'])} |",
        f"| **全局字幕** | 位置 / 字体描边 / 底条 | 位置：{_esc(g['subtitle']['position'])}；样式：{_esc(g['subtitle']['font_desc'])}（填充 `{g['subtitle']['fill']}`，描边 {_esc(g['subtitle']['stroke'])}，底条：{_esc(g['subtitle']['background_bar'])}） |",
        f"| **字幕切分与动效** | 语言 / 断句规则 / 进场原语 | `{g['subtitle']['bilingual']}`；{_esc(g['subtitle']['segmentation_rule'])}；原语：`{g['subtitle']['entry_primitive']}` |",
        f"| **全局进度条** | 启用状态与样式 | {'启用：' + _esc(g['progress_bar']['spec']) if g['progress_bar']['enabled'] else '**无**（' + _esc(g['progress_bar']['spec']) + '）'} |",
        f"| **全局色板** | 实拍基调 vs 图卡皮肤 | 实拍：{_esc(g['palette']['aroll_tone'])}；图卡底：`{g['palette']['graphic_bg']}`；卡片面：`{g['palette']['card_surface']}`；主强调：`{g['palette']['accent_primary']}`；警示：`{g['palette']['accent_warn']}`（{_esc(g['palette']['contrast_logic'])}） |",
        f"| **全局人像基准** | 景别 / 运镜 / 跳切策略 | {_esc(g['portrait_anchor']['framing'])}；运镜：{_esc(g['portrait_anchor']['camera_rule'])}；跳切策略：{_esc(g['portrait_anchor']['jumpcut_policy'])} |",
        f"| **全局声画律** | 语速 / 切画触发 / 配乐与动效准则 | 语速 `{g['audio_rhythm']['speech_rate_cps']} 字/秒`；切画：{_esc(g['audio_rhythm']['cut_trigger_rule'])}；配乐：{_esc(g['audio_rhythm']['bgm_strategy'])}；动效准则：{_esc(g['audio_rhythm']['motion_doctrine'])} |",
        "",
        "---",
        "",
        f"## 第二层：全片逐镜头拆解表（共 {len(shots)} 个语义镜头）",
        "",
    ]

    # 若有 MG 采样序列图，附上轮播核验区
    mg_seqs = sorted(glob.glob(os.path.join(workdir, "mg_inspect", "*_seq.jpg")))
    if mg_seqs:
        lines += ["### 重点 MG 动效逐秒采样证据", "", "````carousel"]
        for idx, mp in enumerate(mg_seqs):
            if idx > 0:
                lines.append("<!-- slide -->")
            sid = os.path.basename(mp).split("_")[0]
            lines.append(f"![{sid} 逐秒动效采样]({mp.replace(os.sep, '/')})")
        lines += ["````", ""]

    lines += [
        "| 镜号 / 时间 | 起→承→合 三联帧 | 完整逐字台词（100% 原文） | 素材来源构成 | 镜内画面编排与运镜转场 | MG 动效拆解（Vocabulary 原语 + 实现配方） |",
        "|---|---|---|---|---|---|",
    ]

    used_primitives = {}
    mix_buckets = {k: [] for k in ASSET_MIX_ENUM}

    for s in shots:
        sid = s["id"]
        mix_buckets[s["asset_mix"]].append(sid)
        dur = round(s["t1"] - s["t0"], 1)
        img_md = f"![{sid}]({strips[sid]})" if sid in strips else "—"

        src = s["sources"]
        broll_txt = "无" if not src["broll"] else f"{len(src['broll'])} 项（" + "；".join(src["broll"]) + "）"
        src_cell = (
            f"**【{s['asset_mix']}】** · `{s['pattern_id']}`<br>"
            f"• 口播：{_esc(src['aroll'])}<br>"
            f"• 外部素材：{_esc(broll_txt)}<br>"
            f"• MG层：{_esc(src['mg_layer'])}"
        )

        flow_cell = f"**[{_esc(s['semantic_role'])}]**<br>{_esc(s['visual_flow'])}<br>• 运镜/转场：{_esc(s['camera_and_transition'])}"

        if not s["mg_animations"]:
            mg_cell = "**无 MG 动效**"
        else:
            mg_parts = []
            for idx, a in enumerate(s["mg_animations"], 1):
                p = a["primitive"]
                used_primitives.setdefault(p, {"rule_id": a["rule_id"], "shots": [], "sample_recipe": a["recipe"]})
                if sid not in used_primitives[p]["shots"]:
                    used_primitives[p]["shots"].append(sid)
                mg_parts.append(
                    f"{idx}. **{_esc(a['target'])}**（`{a['phase']}` @ {_esc(a['trigger_cue'])}）："
                    f"`{p}` → `{a['rule_id']}`｜{_esc(a['recipe'])}"
                )
            mg_cell = "<br>".join(mg_parts)

        lines.append(
            f"| **{sid}**<br>`{s['t0']}–{s['t1']}s`<br>({dur}s) | {img_md} | {_esc(s['verbatim_script'])} | {src_cell} | {flow_cell} | {mg_cell} |"
        )

    # 第三层：素材来源汇总
    lines += [
        "",
        "---",
        "",
        "## 第三层：全片素材来源构成统计（复刻筹备清单）",
        "",
        "| 素材来源组合类型 | 镜头数 | 占比 | 对应镜号 |",
        "|---|---|---|---|",
    ]
    for mix_name in ["纯口播", "纯外部素材", "纯MG动效", "口播 + 外部素材", "外部素材 + MG动效", "口播 + MG动效", "口播 + 外部素材 + MG动效"]:
        sids = mix_buckets[mix_name]
        if sids:
            lines.append(f"| **{mix_name}** | {len(sids)} 镜 | {len(sids)/len(shots)*100:.0f}% | `{', '.join(sids)}` |")

    # 第四层：动效词汇字典 + 标准编排配方表
    lines += [
        "",
        "---",
        "",
        "## 第四层：本片动效原语复刻字典与标准镜头配方",
        "",
        "### 1. 本片用到的动效原语速查表（Motion Vocabulary → 代码参数）",
        "",
        "| 动效原语 (`primitive`) | 绑定 `rule_id` | 职责说明 | 出现镜号 | 代表性实现参数 (`recipe`) |",
        "|---|---|---|---|---|",
    ]
    for p, info in used_primitives.items():
        desc = MOTION_PRIMITIVES[p][1]
        lines.append(
            f"| `{p}` | `{info['rule_id']}` | {desc} | `{', '.join(info['shots'])}` | `{_esc(info['sample_recipe'])}` |"
        )

    lines += [
        "",
        "### 2. 标准镜头编排配方库（供新文案按语义对号入座）",
        "",
        "| 配方代号 | 名称 | 样片对应镜号 | 画面编排公式 | 新文案触发语义 | 缺外部 B-roll 时的自动降级方案 |",
        "|---|---|---|---|---|---|",
    ]
    for p in bd["patterns"]:
        lines.append(
            f"| **{p['id']}** | {_esc(p['name'])} | `{', '.join(p['shot_ids'])}` | {_esc(p['visual_formula'])} | {_esc(p['semantic_trigger'])} | {_esc(p['fallback_when_no_broll'])} |"
        )

    os.makedirs(os.path.dirname(os.path.abspath(out_md)), exist_ok=True)
    with open(out_md, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")

    # 同步导出下游可直接读取的 style_pack.json（桥接 edit-skills 的 styles/ 与 templates/）
    style_pack = {
        "id": bd["style_id"],
        "name": bd["style_name"],
        "aspect": g["canvas"]["aspect"],
        "canvas": g["canvas"]["reference_resolution"],
        "fps": g["canvas"]["fps"],
        "palette": g["palette"],
        "subtitle": g["subtitle"],
        "progress_bar": g["progress_bar"],
        "portrait_anchor": g["portrait_anchor"],
        "audio_rhythm": g["audio_rhythm"],
        "motion_primitives": {k: {"rule_id": v["rule_id"], "recipe": v["sample_recipe"]} for k, v in used_primitives.items()},
        "patterns": bd["patterns"],
    }
    pack_path = os.path.join(workdir, "style_pack.json")
    jsave(pack_path, style_pack)
    # 同步导出符合 style.schema.json v2.0 的标准 style.json，供 plan-* 直接消费或转正为插件
    style_v2 = {
        "schema_version": "2.0",
        "id": bd["style_id"],
        "name": bd["style_name"],
        "summary": f"由参考样片 {os.path.basename(v['path'])} 自动拆解归纳的剪辑风格参数单",
        "canvas": {"aspect": g["canvas"]["aspect"], "resolution": g["canvas"]["reference_resolution"], "fps": g["canvas"]["fps"]},
        "safe_areas": g["safe_areas"],
        "tokens": {
            "graphic_bg": g["palette"]["graphic_bg"],
            "card_surface": g["palette"]["card_surface"],
            "accent_primary": g["palette"]["accent_primary"],
            "accent_warn": g["palette"]["accent_warn"],
        },
        "fonts": {"subtitle": ["fonts/SmileySans-Oblique.ttf"], "display": ["fonts/SourceHanSansSC-Heavy.otf"]},
        "subtitle": g["subtitle"],
        "progress_bar": g["progress_bar"],
        "portrait_anchor": g["portrait_anchor"],
        "templates": {"shots": {}, "sequences": {}},
        "patterns": bd["patterns"],
        "rules": {
            "max_subcut_sec": 5.5 if not g["portrait_anchor"]["present"] else 8.5,
            "opening_max_static_wait_sec": 0.5,
            "require_live_video_for_entities": True,
            "max_angled_3d_sandbox_shots": 2,
            "forbid_adjacent_same_camera_preset": True,
            "forbid_single_side_thick_border": True,
            "forbid_centered_naked_stat": True,
            "forbid_repeated_slide_header": True,
            "forbid_literal_title_on_metaphor_video": True,
            "forbidden_colors": ["#FFE600"],
            "bgm_sudden_stop_on_reversal": "骤停" in g["audio_rhythm"].get("bgm_strategy", ""),
        },
    }
    style_v2_path = os.path.join(workdir, "style.json")
    jsave(style_v2_path, style_v2)
    print(f"[render] 已生成四层拆解报告 -> {out_md}", flush=True)
    print(f"[render] 已导出标准风格参数单 -> {style_v2_path} (及兼容包 {pack_path})", flush=True)


def main():
    args = sys.argv[1:]
    if not args or args[0] in ("-h", "--help"):
        print(__doc__)
        sys.exit(0)
    cmd = args[0]

    def opt(flag, default=None):
        return args[args.index(flag) + 1] if flag in args and args.index(flag) + 1 < len(args) else default

    if cmd == "prep":
        if len(args) < 3:
            raise SystemExit("用法：python deconstruct.py prep <video.mp4> <workdir> [--crop x,y,w,h] [--asr-json path]")
        cmd_prep(args[1], args[2], opt("--crop"), opt("--asr-json"))
    elif cmd == "scaffold":
        if len(args) < 3:
            raise SystemExit("用法：python deconstruct.py scaffold <workdir> <shots_plan.json>")
        cmd_scaffold(args[1], args[2])
    elif cmd == "inspect-mg":
        if len(args) < 3:
            raise SystemExit("用法：python deconstruct.py inspect-mg <workdir> <shot_id> [--t0 X --t1 Y] [--fps 1.5]")
        t0 = opt("--t0")
        t1 = opt("--t1")
        fps = float(opt("--fps", "1.5"))
        cmd_inspect_mg(args[1], args[2], float(t0) if t0 else None, float(t1) if t1 else None, fps)
    elif cmd == "validate":
        if len(args) < 2:
            raise SystemExit("用法：python deconstruct.py validate <breakdown.json> [--workdir <workdir>]")
        cmd_validate(args[1], opt("--workdir"))
    elif cmd == "render":
        if len(args) < 2 or not opt("--workdir") or not opt("--out"):
            raise SystemExit("用法：python deconstruct.py render <breakdown.json> --workdir <workdir> --out <report.md>")
        cmd_render(args[1], opt("--workdir"), opt("--out"))
    elif cmd in ("plan-scaffold", "inspect-broll", "plan-validate", "plan-render"):
        plan_py = os.path.join(HERE, "plan", "plan.py")
        if not os.path.isfile(plan_py):
            plan_py = os.path.normpath(os.path.join(HERE, "..", "..", "..", "..", "..", "shared", "plan", "plan.py"))
        sub_cmd = cmd.replace("plan-", "")
        rc = subprocess.call([sys.executable, plan_py, sub_cmd] + args[1:])
        sys.exit(rc)
    else:
        raise SystemExit(f"未知子命令：{cmd}\n\n{__doc__}")


if __name__ == "__main__":
    main()
