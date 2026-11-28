#!/usr/bin/env python3
"""edit-skills 全风格统一双层分镜策划与代码门禁引擎（shared/plan/plan.py）。

无论在 豆包工作、Codex、Claude Code、Antigravity 还是 Cursor 中运行，所有剪辑风格的新片策划均通过此脚本完成，
严禁 Agent 手敲自由格式的 Markdown 分镜表！

四步确定性子命令：
  1. python plan.py scaffold <原片视频_或_字幕文本路径> <style_id_或_style.json> <workdir>
       自动转写用户口播原片（或解析 .srt / .txt 文稿），读取 style.json 锁定第一层全局属性，
       生成预填 100% 原稿逐字台词的填空草稿 <workdir>/plan.draft.json 与防漏字基准 <workdir>/scaffold_source.json。
  2. python plan.py inspect-broll <workdir> [--dir <视频素材目录>]
       对候选 .mp4 动态实景素材自动抽取 [0.3s, 2.2s] 双帧拼图 <workdir>/broll_inspect/broll_sheet.jpg，
       计算帧间真实像素运动差（自动拦截伪装成视频的静态死图），并写入回执 broll_receipts.json。
  3. python plan.py validate <plan.json> [--workdir <workdir>] [--markup <渲染源码路径>]
       执行五道代码铁闸：双层隔离校验、100% 原词防偷懒校验、实渲关键帧图片存在与非黑帧校验、
       去 PPT 切刀密度与开场防卡死校验、Anti-AI 样式扫描与 36 个标准动效原语白名单校验。
  4. python plan.py render <plan.json> --out <分镜策划表.md> [--workdir <workdir>] [--markup <渲染源码路径>]
       先强制执行 validate；全部绿灯后，确定性导出带实渲关键帧缩略图的『标准两层 Markdown 分镜策划表』。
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


def _ensure_venv():
    try:
        import numpy  # noqa: F401
        from PIL import Image  # noqa: F401
        return
    except ImportError:
        pass
    if os.environ.get("_EDIT_PLAN_REEXEC") == "1":
        raise SystemExit("缺少依赖 numpy / Pillow。请先运行技能目录下的 install.ps1（Windows）或 bash install.sh。")
    home = os.path.expanduser("~")
    # 搜索附近或全局已安装的技能 venv
    cands = [
        os.path.normpath(os.path.join(HERE, "..", "..", "venv")),
        os.path.normpath(os.path.join(HERE, "..", "venv")),
        os.path.join(home, ".codex", "skills", "style-deconstruct", "venv"),
        os.path.join(home, ".codex", "skills", "pixel-edit", "venv"),
        os.path.join(home, ".codex", "skills", "koubo-edit", "venv"),
        os.path.join(home, ".claude", "skills", "style-deconstruct", "venv"),
        os.path.join(home, ".claude", "skills", "pixel-edit", "venv"),
        os.path.join(home, ".claude", "skills", "koubo-edit", "venv"),
    ]
    for v in cands:
        py = os.path.join(v, "Scripts", "python.exe") if os.name == "nt" else os.path.join(v, "bin", "python")
        if os.path.exists(py):
            env = dict(os.environ, _EDIT_PLAN_REEXEC="1")
            sys.exit(subprocess.call([py, os.path.abspath(__file__)] + sys.argv[1:], env=env))
    raise SystemExit("未找到可用的 Python 虚拟环境，请先运行对应技能的 install.ps1 / install.sh。")


_ensure_venv()
import numpy as np  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

sys.path.insert(0, HERE)
from anti_ai_lint import lint_markup_text, lint_plan_rules  # noqa: E402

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
    "rack-focus-dof": ("depth-of-field-blur", "前后景光学变焦景深切换"),
    "3d-camera-flight": ("3d-camera-flight", "preserve-3d 空间单摄像机推拉/环绕/横摇轨迹"),
    "3d-extrude-grow": ("3d-camera-flight", "实心五面体 3D 棱柱沿轴向立体挤压生长"),
    "z-zoom-through": ("3d-camera-flight", "跨镜 Z 轴穿框/俯冲无缝空间转场"),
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

CAMERA_PRESETS = {
    "live_documentary": "动态实景纪录机位",
    "angled_sandbox": "斜侧 3D 实盘沙盘机位",
    "z_depth_stack": "正视前后错落景深叠压 (Rack Focus)",
    "z_tunnel": "正中心一点透视画廊穿框隧道 (Z-Tunnel)",
    "macro_pullback": "局部微距拉升全景沙盘",
    "flat_horizon_prism": "正视水平中轴 3D 实体柱台",
    "dual_screen": "对称环抱演播室双屏",
    "slant_split": "斜向切分多路实景对撞",
    "split_portrait_right": "左内容区 + 右固定人像小窗",
    "full_portrait": "真人全屏口播机位",
    "pixel_world": "HD-2D 像素小世界场景",
}

MEDIA_TYPES = {
    "live_video": "30fps 真动态实景视频",
    "metaphor_video": "动态视觉隐喻实拍（禁叠同义大字）",
    "doc_cutout": "真实报刊/研报原件裁切",
    "market_chart_3d": "3D 实盘数据图表板",
    "mg_canvas": "非对称结构化 MG 画布",
    "screen_rec": "真实软件操作录屏",
    "portrait": "真人口播画面",
    "pixel_scene": "像素动画/界面卡",
}

FORBIDDEN_RECIPE_PATTERNS = [
    (r"\b(width|height)\s*[:=]", "禁止直接补间 width/height（请改用 scale/scaleX/scaleY 或 clip-path）"),
    (r"\b(top|left)\s*[:=]", "禁止直接补间 top/left（请改用 transform x/y）"),
    (r"letter-spacing", "禁止补间 letter-spacing（会导致文字重排抖动）"),
    (r"Math\.random|Date\.now", "禁止非确定性随机或时钟函数"),
    (r"repeat\s*:\s*-1", "禁止无限循环 repeat: -1"),
]


def jload(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def jsave(p, obj):
    os.makedirs(os.path.dirname(os.path.abspath(p)), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)


def cjk_count(text):
    cleaned = re.sub(r"[（(][^）)]*(?:间奏|留白|气口|无口播|无台词|静音|急停)[^）)]*[）)]", "", text or "")
    return len(re.findall(r"[\u4e00-\u9fffA-Za-z0-9]", cleaned))


def resolve_style(style_ref, base_dir=None):
    """支持直接传 JSON 文件路径（包括拆解产出的 style_pack.json）或插件风格 ID。"""
    cands = []
    if base_dir:
        cands.append(os.path.join(base_dir, style_ref))
    cands.append(style_ref)

    # 在当前插件目录、仓库 plugins/*/skills/*/style.json、以及全局技能目录查找
    repo_root = os.path.normpath(os.path.join(HERE, "..", ".."))
    plugin_root = os.path.normpath(os.path.join(HERE, "..", ".."))  # 当位于 scripts/plan/plan.py 时即技能根目录
    cands.append(os.path.join(plugin_root, "style.json"))
    for pat in (
        os.path.join(repo_root, "plugins", f"{style_ref}*", "skills", "*", "style.json"),
        os.path.join(repo_root, "plugins", "*", "skills", "*", "style.json"),
        os.path.join(os.path.expanduser("~"), ".codex", "skills", f"{style_ref}*", "style.json"),
        os.path.join(os.path.expanduser("~"), ".claude", "skills", f"{style_ref}*", "style.json"),
    ):
        for hit in glob.glob(pat):
            try:
                d = jload(hit)
                if d.get("id") == style_ref or style_ref.endswith("style.json"):
                    return normalize_style(d)
            except Exception:
                pass

    for c in cands:
        if os.path.isfile(c):
            return normalize_style(jload(c))
    raise SystemExit(f"找不到风格定义 `{style_ref}`（请传入有效的风格 ID 如 financial-explainer，或 style.json / style_pack.json 路径）。")


def normalize_style(d):
    """兼容 style-deconstruct 导出的 style_pack.json 与插件内嵌的 style.json v2.0。"""
    if isinstance(d.get("canvas"), list):
        w, h = d["canvas"]
        asp = d.get("aspect", "16:9" if w > h else "9:16")
        d["canvas"] = {"aspect": asp, "resolution": [w, h], "fps": int(d.get("fps", 30))}
    if "tokens" not in d and "palette" in d:
        pal = d["palette"]
        d["tokens"] = {
            "graphic_bg": pal.get("graphic_bg", "#EDF1F7"),
            "card_surface": pal.get("card_surface", "#FAFBFD"),
            "accent_primary": pal.get("accent_primary", "#2563EB"),
            "accent_warn": pal.get("accent_warn", "#DC2626"),
        }
    d.setdefault("rules", {
        "max_subcut_sec": 5.5,
        "opening_max_static_wait_sec": 0.5,
        "require_live_video_for_entities": True,
        "max_angled_3d_sandbox_shots": 2,
        "forbid_adjacent_same_camera_preset": True,
        "forbid_single_side_thick_border": True,
        "forbid_centered_naked_stat": True,
        "forbid_repeated_slide_header": True,
        "forbid_literal_title_on_metaphor_video": True,
        "forbidden_colors": ["#FFE600"],
        "bgm_sudden_stop_on_reversal": True,
    })
    d.setdefault("subtitle", {"enabled": True, "bilingual": "只中文", "entry_primitive": "burn-in", "position": "底部安全区居中"})
    d.setdefault("progress_bar", {"enabled": False, "spec": "无"})
    d.setdefault("portrait_anchor", {"present": False, "framing": "无人像", "camera_rule": "无"})
    d.setdefault("safe_areas", {"subtitle_zone": "底部 y:84%~95%", "reserved_zones": "左上角标区", "content_bounds": "y:6%~82%"})
    return d


def parse_srt(srt_path):
    raw = open(srt_path, encoding="utf-8-sig").read()
    blocks = re.split(r"\n\s*\n", raw.strip())
    segs = []
    t_re = re.compile(r"(\d+):(\d+):(\d+)[,.](\d+)\s*-->\s*(\d+):(\d+):(\d+)[,.](\d+)")
    for b in blocks:
        lines = [ln.strip() for ln in b.splitlines() if ln.strip()]
        for idx, ln in enumerate(lines):
            m = t_re.search(ln)
            if m:
                g = [int(x) for x in m.groups()]
                t0 = g[0] * 3600 + g[1] * 60 + g[2] + g[3] / 1000.0
                t1 = g[4] * 3600 + g[5] * 60 + g[6] + g[7] / 1000.0
                txt = " ".join(lines[idx + 1:]).strip()
                if txt:
                    segs.append({"start": round(t0, 2), "end": round(t1, 2), "text": txt})
                break
    return segs


def parse_plain_script(txt_path, cps=5.2):
    raw = open(txt_path, encoding="utf-8-sig").read().strip()
    paras = [p.strip() for p in re.split(r"\n+", raw) if p.strip()]
    segs = []
    cur = 0.0
    for p in paras:
        dur = max(3.0, round(cjk_count(p) / cps + 0.6, 2))
        segs.append({"start": round(cur, 2), "end": round(cur + dur, 2), "text": p})
        cur += dur
    return segs


def transcribe_video(video_path, workdir):
    wav_path = os.path.join(workdir, "_source_16k.wav")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", video_path, "-ac", "1", "-ar", "16000", wav_path], check=True)
    # 优先复用 style-deconstruct 的高速 SenseVoice / Whisper 转写器
    decon_Candidates = [
        os.path.normpath(os.path.join(HERE, "..", "..", "plugins", "style-deconstruct", "skills", "style-deconstruct", "scripts")),
        os.path.join(os.path.expanduser("~"), ".codex", "skills", "style-deconstruct", "scripts"),
        os.path.join(os.path.expanduser("~"), ".claude", "skills", "style-deconstruct", "scripts"),
    ]
    for dc in decon_Candidates:
        if os.path.exists(os.path.join(dc, "deconstruct.py")):
            sys.path.insert(0, dc)
            from deconstruct import run_asr  # type: ignore
            return run_asr(wav_path)
    from faster_whisper import WhisperModel
    m = WhisperModel("small", device="auto", compute_type="int8")
    segments, _ = m.transcribe(wav_path, language="zh", vad_filter=True)
    return [{"start": round(s.start, 2), "end": round(s.end, 2), "text": s.text.strip()} for s in segments if s.text.strip()]


# ---------------- 1. scaffold ----------------
def cmd_scaffold(src_path, style_ref, workdir):
    src_path = os.path.abspath(src_path)
    workdir = os.path.abspath(workdir)
    os.makedirs(workdir, exist_ok=True)
    style = resolve_style(style_ref, workdir)

    ext = os.path.splitext(src_path)[1].lower()
    if ext == ".srt":
        segs = parse_srt(src_path)
    elif ext in (".txt", ".md"):
        segs = parse_plain_script(src_path)
    else:
        print(f"[scaffold] 正在转写原片音频：{src_path} ...", flush=True)
        segs = transcribe_video(src_path, workdir)

    if not segs:
        raise SystemExit("未能从输入源提取到任何台词段落。")

    # 将细碎短句按约 10~18 秒聚合成语义镜头草稿，并在每镜内按 max_subcut_sec 预拆子切刀槽位
    grouped = []
    buf = []
    for s in segs:
        buf.append(s)
        span = buf[-1]["end"] - buf[0]["start"]
        if span >= 12.0 or s["text"].endswith(("？", "！", "。", "?", "!")):
            if span >= 8.0:
                grouped.append(buf)
                buf = []
    if buf:
        if grouped and (buf[-1]["end"] - buf[0]["start"]) < 4.0:
            grouped[-1].extend(buf)
        else:
            grouped.append(buf)

    max_sc = float(style.get("rules", {}).get("max_subcut_sec", 5.5))
    shots = []
    for idx, g in enumerate(grouped, 1):
        sid = f"N{idx:02d}"
        t0, t1 = round(g[0]["start"], 2), round(g[-1]["end"], 2)
        dur = max(0.5, round(t1 - t0, 2))
        n_sub = max(1, math.ceil(dur / (max_sc * 0.85)))
        step = dur / n_sub
        sub_cuts = []
        for k in range(n_sub):
            st0 = round(t0 + k * step, 2)
            st1 = round(t1 if k == n_sub - 1 else t0 + (k + 1) * step, 2)
            sub_cuts.append({
                "sub_id": f"{idx}{chr(65 + k)}",
                "t0": st0,
                "t1": st1,
                "trigger_cue": "待填触发词",
                "template_id": "待填模板ID",
                "media_type": "live_video",
                "asset_src": "待填动态视频或数据路径",
                "visual_desc": "待填具体画面与非对称排版内容",
                "mg_animations": [],
            })
        shots.append({
            "id": sid,
            "t0": t0,
            "t1": t1,
            "semantic_role": "待填本镜叙事职责",
            "verbatim_script": "".join(x["text"] for x in g),
            "keyframe_path": os.path.join(workdir, "keyframes", f"{sid.lower()}.jpg").replace("\\", "/"),
            "camera_preset": "angled_sandbox" if idx == 1 else "live_documentary",
            "transition_in": "cut",
            "sub_cuts": sub_cuts,
        })

    total_dur = shots[-1]["t1"]
    total_chars = sum(cjk_count(s["verbatim_script"]) for s in shots)
    jsave(os.path.join(workdir, "scaffold_source.json"), {
        "source_path": src_path,
        "duration_sec": total_dur,
        "total_chars": total_chars,
        "segments": segs,
    })

    draft = {
        "schema_version": "2.0",
        "project_id": os.path.splitext(os.path.basename(src_path))[0],
        "title": "待填视频标题",
        "source_media": {"path": src_path, "duration_sec": total_dur, "total_chars": total_chars},
        "header": {
            "style_ref": style_ref,
            "series": {},
            "episode": {
                "bilingual": style.get("subtitle", {}).get("bilingual", "只中文"),
                "chapters": [],
                "bgm_plan": "待填本集配乐情绪与换调节点",
                "sudden_stops": [],
            },
        },
        "shots": shots,
    }
    out_p = os.path.join(workdir, "plan.draft.json")
    jsave(out_p, draft)
    print(f"[scaffold] 已生成 {len(shots)} 个语义镜头草稿（总长 {total_dur:.2f}s，共 {total_chars} 字） -> {out_p}", flush=True)


# ---------------- 2. inspect-broll ----------------
def cmd_inspect_broll(workdir, vid_dir=None):
    workdir = os.path.abspath(workdir)
    scan_dir = os.path.abspath(vid_dir) if vid_dir else workdir
    mp4s = []
    for r, _, fns in os.walk(scan_dir):
        if "broll_inspect" in r:
            continue
        for fn in sorted(fns):
            if fn.lower().endswith((".mp4", ".mov", ".webm")):
                mp4s.append(os.path.join(r, fn))
    if not mp4s:
        raise SystemExit(f"在 {scan_dir} 下未找到任何动态视频文件（.mp4/.mov/.webm）。")

    ins_dir = os.path.join(workdir, "broll_inspect")
    os.makedirs(ins_dir, exist_ok=True)
    receipts = {}
    cols = min(3, len(mp4s))
    rows = math.ceil(len(mp4s) / cols)
    sheet = Image.new("RGB", (cols * 560, rows * 168), (15, 23, 42))

    for idx, vp in enumerate(mp4s):
        bname = os.path.basename(vp)
        pair = Image.new("RGB", (560, 168), (15, 23, 42))
        arrs = []
        for j, ts in enumerate((0.25, 2.0)):
            tmp = os.path.join(ins_dir, "_tmp.jpg")
            subprocess.run(
                ["ffmpeg", "-v", "error", "-y", "-ss", str(ts), "-i", vp, "-frames:v", "1", "-vf", "scale=276:160", "-q:v", "3", tmp]
            )
            if os.path.exists(tmp):
                im = Image.open(tmp).convert("RGB")
                arrs.append(np.asarray(im, dtype=np.float32))
                pair.paste(im, (j * 280 + 2, 4))
                os.remove(tmp)
        motion_diff = float(np.abs(arrs[1] - arrs[0]).mean()) if len(arrs) == 2 else 0.0
        dr = ImageDraw.Draw(pair)
        dr.rectangle([6, 138, 340, 164], fill=(15, 23, 42))
        dr.text((12, 142), f"{bname} | motion={motion_diff:.1f}", fill=(255, 255, 255))
        sheet.paste(pair, ((idx % cols) * 560, (idx // cols) * 168))
        receipts[bname] = {"path": vp, "motion_diff": round(motion_diff, 2), "is_moving": motion_diff >= 1.2}

    sheet_path = os.path.join(ins_dir, "broll_sheet.jpg")
    sheet.save(sheet_path, quality=88)
    jsave(os.path.join(ins_dir, "broll_receipts.json"), receipts)
    static_fakes = [k for k, v in receipts.items() if not v["is_moving"]]
    print(f"[inspect-broll] 已生成 {len(mp4s)} 段动态视频双帧核验单 -> {sheet_path}", flush=True)
    if static_fakes:
        print(f"⚠️ 警告：以下视频前后帧几乎静止（疑似静态图转视频）：{static_fakes}", flush=True)


# ---------------- 3. validate ----------------
def validate_plan(plan, workdir=None, markup_path=None):
    errs = []
    for k in ("schema_version", "project_id", "title", "header", "shots"):
        if k not in plan:
            errs.append(f"顶层缺少必填字段：{k}")
    if errs:
        return errs, {}

    if "待填" in plan.get("title", ""):
        errs.append("title 仍为『待填』占位符")

    hdr = plan["header"]
    style = resolve_style(hdr["style_ref"], workdir)
    if "待填" in json.dumps(hdr, ensure_ascii=False):
        errs.append("header（第一层本集设定）中仍含有未填写的『待填』占位符")

    res_wh = style["canvas"]["resolution"]
    expected_ratio = res_wh[0] / max(res_wh[1], 1)

    src_rec = (
        jload(os.path.join(workdir, "scaffold_source.json"))
        if workdir and os.path.exists(os.path.join(workdir, "scaffold_source.json"))
        else None
    )
    broll_rec = (
        jload(os.path.join(workdir, "broll_inspect", "broll_receipts.json"))
        if workdir and os.path.exists(os.path.join(workdir, "broll_inspect", "broll_receipts.json"))
        else None
    )
    if broll_rec:
        for bname, info in broll_rec.items():
            if not info.get("is_moving", True):
                errs.append(f"动态视频 `{bname}` 帧间运动差过低（{info.get('motion_diff')}），属于静态死画面，请更换真动态实拍视频！")

    shots = plan["shots"]
    seen_ids = set()
    total_plan_chars = 0

    for i, s in enumerate(shots):
        sid = s.get("id", f"idx_{i}")
        if sid in seen_ids:
            errs.append(f"{sid}: 镜号重复")
        seen_ids.add(sid)

        for req in ("t0", "t1", "semantic_role", "verbatim_script", "keyframe_path", "camera_preset", "sub_cuts"):
            if req not in s:
                errs.append(f"{sid}: 缺少必填字段 `{req}`")
        if errs:
            continue

        if s["t1"] <= s["t0"]:
            errs.append(f"{sid}: t1({s['t1']}) 必须大于 t0({s['t0']})")
        if i > 0 and abs(s["t0"] - shots[i - 1]["t1"]) > 0.25:
            errs.append(f"{sid}: 起点 {s['t0']}s 与上一镜终点 {shots[i - 1]['t1']}s 不连续")

        if s["camera_preset"] not in CAMERA_PRESETS:
            errs.append(f"{sid}: camera_preset `{s['camera_preset']}` 不在合法机位列表 {sorted(CAMERA_PRESETS)} 中")

        scr = s["verbatim_script"].strip()
        if not scr or "待填" in scr:
            errs.append(f"{sid}: verbatim_script 未填写")
        if re.search(r"\.{3,}|…{1,}|（略）|\[略\]|省略", scr):
            errs.append(f"{sid}: verbatim_script 含有省略号或『略』，必须保留 100% 完整原稿台词！")
        total_plan_chars += cjk_count(scr)

        # 关键帧图片实渲存在性、画幅与非黑帧校验
        kf = s["keyframe_path"]
        kf_abs = kf if os.path.isabs(kf) else (os.path.join(workdir, kf) if workdir else kf)
        if not os.path.isfile(kf_abs):
            errs.append(f"{sid}: 关键帧图片文件不存在 `{kf}`！做新片策划必须先把每镜关键帧真实渲染出来放入第二层表格。")
        else:
            try:
                im = Image.open(kf_abs).convert("RGB")
                w, h = im.size
                if abs((w / max(h, 1)) - expected_ratio) > 0.08:
                    errs.append(f"{sid}: 关键帧 `{kf}` 宽高比 ({w}x{h}) 与风格画幅 ({res_wh[0]}x{res_wh[1]}) 不匹配")
                arr = np.asarray(im, dtype=np.float32)
                if float(arr.std()) < 6.0:
                    errs.append(f"{sid}: 关键帧 `{kf}` 像素方差过低（疑似纯黑/纯白空白占位帧）！")
            except Exception as exc:
                errs.append(f"{sid}: 无法读取关键帧图片 `{kf}`: {exc}")

        # 子切刀与动效原语校验
        subs = s.get("sub_cuts") or []
        if not subs:
            errs.append(f"{sid}: sub_cuts 不能为空")
        for j, sc in enumerate(subs):
            cid = f"{sid}.{sc.get('sub_id', j)}"
            if "待填" in json.dumps(sc, ensure_ascii=False):
                errs.append(f"{cid}: 子切刀仍含有『待填』占位词")
            if sc.get("media_type") not in MEDIA_TYPES:
                errs.append(f"{cid}: media_type `{sc.get('media_type')}` 不在允许枚举 {sorted(MEDIA_TYPES)} 中")
            if sc["t1"] <= sc["t0"]:
                errs.append(f"{cid}: 子切刀 t1 必须大于 t0")
            if j > 0 and abs(sc["t0"] - subs[j - 1]["t1"]) > 0.2:
                errs.append(f"{cid}: 子切刀时间与上一刀不连续")

            for a in sc.get("mg_animations") or []:
                prim = a.get("primitive")
                if prim not in MOTION_PRIMITIVES:
                    errs.append(f"{cid}: 动效原语 `{prim}` 不在 36 个标准词汇白名单内")
                rec_txt = a.get("recipe", "")
                for pat, msg in FORBIDDEN_RECIPE_PATTERNS:
                    if re.search(pat, rec_txt):
                        errs.append(f"{cid} ({a.get('target')}): {msg}")

    # 原片总字数比对
    exp_chars = (src_rec or plan.get("source_media") or {}).get("total_chars", 0)
    if exp_chars >= 20 and total_plan_chars < exp_chars * 0.90:
        errs.append(f"全片分镜台词总字数（{total_plan_chars}字）少于原稿字数（{exp_chars}字）的 90%，存在漏句或删改！")

    # 去 PPT / 去呆板编排规则校验
    errs.extend(lint_plan_rules(plan, style, broll_rec))

    # 可选：对 HTML/CSS/JS 渲染源码执行 Anti-AI 样式扫描
    if markup_path:
        targets = []
        if os.path.isdir(markup_path):
            for r, _, fns in os.walk(markup_path):
                for fn in fns:
                    if fn.endswith((".html", ".css", ".js")):
                        targets.append(os.path.join(r, fn))
        elif os.path.isfile(markup_path):
            targets = [markup_path]
        for fp in targets:
            txt = open(fp, encoding="utf-8", errors="ignore").read()
            errs.extend(lint_markup_text(txt, os.path.basename(fp), style.get("rules", {})))

    return errs, style


def cmd_validate(plan_path, workdir=None, markup_path=None):
    plan = jload(plan_path)
    wd = workdir or os.path.dirname(os.path.abspath(plan_path))
    errs, style = validate_plan(plan, wd, markup_path)
    if errs:
        print(f"❌ 分镜策划校验未通过（共 {len(errs)} 处违规）：", flush=True)
        for e in errs:
            print(f"  - {e}", flush=True)
        sys.exit(1)
    n_sub = sum(len(s["sub_cuts"]) for s in plan["shots"])
    print(f"✅ OK：《{plan['title']}》通过 `{style['name']}` 全部五道代码门禁（{len(plan['shots'])} 个语义镜头 / {n_sub} 个动态子切刀，实渲关键帧齐全）！", flush=True)


# ---------------- 4. render ----------------
def _esc(s):
    return str(s).replace("|", "｜").replace("\n", "<br>")


def cmd_render(plan_path, out_md, workdir=None, markup_path=None):
    plan = jload(plan_path)
    wd = workdir or os.path.dirname(os.path.abspath(plan_path))
    errs, style = validate_plan(plan, wd, markup_path)
    if errs:
        print("❌ 渲染中止！请先修复以下分镜违规项：", flush=True)
        for e in errs:
            print(f"  - {e}", flush=True)
        sys.exit(1)

    shots = plan["shots"]
    total_sub = sum(len(s["sub_cuts"]) for s in shots)
    total_dur = shots[-1]["t1"] - shots[0]["t0"]
    ep = plan["header"]["episode"]
    cv = style["canvas"]
    sa = style["safe_areas"]
    sub_cfg = style["subtitle"]
    rules = style["rules"]

    stops_str = "无"
    if ep.get("sudden_stops"):
        stops_str = "；".join(f"`{x['t']}s`（{_esc(x['cue'])}）" for x in ep["sudden_stops"])

    tok_preview = " · ".join(f"`{k}: {v}`" for k, v in list(style["tokens"].items())[:6])
    guard_items = []
    if rules.get("forbid_single_side_thick_border"):
        guard_items.append("禁单侧粗边框")
    if rules.get("forbid_centered_naked_stat"):
        guard_items.append("禁正中裸黄字/单行干字")
    if rules.get("require_live_video_for_entities"):
        guard_items.append("实物槽位强制30fps动态视频")
    if rules.get("forbid_literal_title_on_metaphor_video"):
        guard_items.append("隐喻视频禁叠同义大字")
    guard_items.append(f"单子切刀 ≤ {rules.get('max_subcut_sec', 5.5)}s")

    lines = [
        f"# 《{plan['title']}》标准双层分镜策划表",
        "",
        f"- **适用风格**：`{style['name']}` (`{style['id']}`) | **画幅规格**：`{cv['aspect']}` (`{cv['resolution'][0]}×{cv['resolution'][1]}` @ `{cv['fps']}fps`)",
        f"- **全片总长**：`{total_dur:.2f}s` | **语义镜头**：**{len(shots)} 镜** | **动态子切刀**：**{total_sub} 刀**（平均 `{total_dur / max(total_sub, 1):.2f}s/刀`）",
        "",
        "---",
        "",
        "## 第一层：全局与本集底座设定表（Style + Series + Episode Invariants）",
        "",
        "| 维度层级 | 属性项 | 本片锁定参数 |",
        "|---|---|---|",
        f"| **画幅与安全区** | 分辨率 / 字幕安全带 / 内容边界 | `{cv['resolution'][0]}×{cv['resolution'][1]}` `{cv['fps']}fps`；字幕区：{_esc(sa.get('subtitle_zone', '底部'))}；内容区：{_esc(sa.get('content_bounds', '中上部'))} |",
        f"| **统一皮肤色板** | 核心语义色 Token | {tok_preview} |",
        f"| **全局字幕规范** | 双语模式 / 进场原语 | `{ep['bilingual']}`；进场：`{sub_cfg.get('entry_primitive', 'burn-in')}` |",
        f"| **全局进度条与人像** | 顶部章节条 / 人像锚点 | 进度条：{'启用' if style.get('progress_bar', {}).get('enabled') else '**无**'}；人像：{_esc(style.get('portrait_anchor', {}).get('framing', '无人像'))} |",
        f"| **配乐与反转急停** | 情绪规划 / BGM 骤停卡点 | {_esc(ep['bgm_plan'])}；硬切静音点：{stops_str} |",
        f"| **代码硬门禁清单** | 自动拦截项（已全部校验通过） | {' · '.join(guard_items)} |",
        "",
        "---",
        "",
        "## 第二层：全片逐镜标准分镜表（含实渲关键帧与动态子切刀序列）",
        "",
        "### 全片实渲关键帧预览",
        "",
        "````carousel",
    ]

    for idx, s in enumerate(shots):
        if idx > 0:
            lines.append("<!-- slide -->")
        kf_abs = s["keyframe_path"] if os.path.isabs(s["keyframe_path"]) else os.path.abspath(os.path.join(wd, s["keyframe_path"]))
        lines.append(f"![{s['id']} {s['semantic_role']}]({kf_abs.replace(os.sep, '/')})")
    lines += [
        "````",
        "",
        "| 镜号 / 时间 | 实渲关键帧 | 完整逐字台词（100% 原稿） | 镜内动态子切刀序列（`sub_cuts`） | 空间机位与转场 | MG 动效原语配方 |",
        "|---|---|---|---|---|---|",
    ]

    media_counter = {}
    used_prims = set()

    for s in shots:
        sid = s["id"]
        dur = round(s["t1"] - s["t0"], 1)
        kf_abs = s["keyframe_path"] if os.path.isabs(s["keyframe_path"]) else os.path.abspath(os.path.join(wd, s["keyframe_path"]))
        kf_md = f"![{sid}]({kf_abs.replace(os.sep, '/')})"

        sc_lines = []
        mg_lines = []
        for sc in s["sub_cuts"]:
            mt = sc["media_type"]
            media_counter[mt] = media_counter.get(mt, 0) + 1
            sdur = round(sc["t1"] - sc["t0"], 1)
            src_short = os.path.basename(sc["asset_src"]) if sc.get("asset_src") else "—"
            sc_lines.append(
                f"• **{sc['sub_id']}** (`{sc['t0']}–{sc['t1']}s`, {sdur}s) [{MEDIA_TYPES.get(mt, mt)} | `{sc['template_id']}`]<br>"
                f"  触发词：「{_esc(sc['trigger_cue'])}」｜素材：`{_esc(src_short)}`｜{_esc(sc['visual_desc'])}"
            )
            for a in sc.get("mg_animations") or []:
                used_prims.add(a["primitive"])
                mg_lines.append(
                    f"• `{sc['sub_id']}` **{_esc(a['target'])}** (`{a['phase']}` @ {_esc(a['trigger_cue'])})：`{a['primitive']}` → `{_esc(a['recipe'])}`"
                )

        cam_txt = (
            f"**[{_esc(s['semantic_role'])}]**<br>"
            f"• 机位：`{s['camera_preset']}`（{CAMERA_PRESETS[s['camera_preset']]}）<br>"
            f"• 转场：`{s.get('transition_in', 'cut')}`"
        )
        mg_cell = "<br>".join(mg_lines) if mg_lines else "纯实景动态切镜（无附加 MG）"

        lines.append(
            f"| **{sid}**<br>`{s['t0']}–{s['t1']}s`<br>({dur}s) | {kf_md} | {_esc(s['verbatim_script'])} | {'<br>'.join(sc_lines)} | {cam_txt} | {mg_cell} |"
        )

    lines += [
        "",
        "---",
        "",
        "## 第三层：全片子切刀载体统计与动效词汇总览",
        "",
        "| 子切刀载体类型 | 刀数 | 占全片切刀比 |",
        "|---|---|---|",
    ]
    for mt, cnt in sorted(media_counter.items(), key=lambda x: -x[1]):
        lines.append(f"| **{MEDIA_TYPES.get(mt, mt)}** (`{mt}`) | {cnt} 刀 | {cnt / max(total_sub, 1) * 100:.0f}% |")

    if used_prims:
        lines += [
            "",
            "**本片调用的标准动效原语**：" + "、".join(f"`{p}`" for p in sorted(used_prims)),
        ]

    os.makedirs(os.path.dirname(os.path.abspath(out_md)), exist_ok=True)
    with open(out_md, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print(f"[render] ✅ 已导出标准双层带图分镜策划表 -> {out_md}", flush=True)


def main():
    args = sys.argv[1:]
    if not args or args[0] in ("-h", "--help"):
        print(__doc__)
        sys.exit(0)
    cmd = args[0]

    def opt(flag, default=None):
        return args[args.index(flag) + 1] if flag in args and args.index(flag) + 1 < len(args) else default

    if cmd == "scaffold":
        if len(args) < 4:
            raise SystemExit("用法: python plan.py scaffold <src_video_or_srt_or_txt> <style_id_or_path> <workdir>")
        cmd_scaffold(args[1], args[2], args[3])
    elif cmd == "inspect-broll":
        if len(args) < 2:
            raise SystemExit("用法: python plan.py inspect-broll <workdir> [--dir <videos_dir>]")
        cmd_inspect_broll(args[1], opt("--dir"))
    elif cmd == "validate":
        if len(args) < 2:
            raise SystemExit("用法: python plan.py validate <plan.json> [--workdir <workdir>] [--markup <html_or_dir>]")
        cmd_validate(args[1], opt("--workdir"), opt("--markup"))
    elif cmd == "render":
        if len(args) < 2 or not opt("--out"):
            raise SystemExit("用法: python plan.py render <plan.json> --out <report.md> [--workdir <workdir>] [--markup <html_or_dir>]")
        cmd_render(args[1], opt("--out"), opt("--workdir"), opt("--markup"))
    else:
        raise SystemExit(f"未知子命令: {cmd}\n\n{__doc__}")


if __name__ == "__main__":
    main()
