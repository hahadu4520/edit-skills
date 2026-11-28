#!/usr/bin/env python3
"""去 AI 味 / 去 PPT 感 静态样式与编排扫描器（anti_ai_lint.py）。

供 shared/plan/plan.py validate 调用，也可独立扫描渲染脚本（.html / .css / .js）：
  python anti_ai_lint.py <file_or_dir> [--forbid-colors "#FFE600"]
"""
import os
import re
import sys

# 1. 拦截典型 AI 生成 UI 的「单侧粗色条边框」（如 border-left: 6px solid #EF4444; border-top: 4px solid ...）
SINGLE_SIDE_BORDER_RE = re.compile(
    r"border-(left|top|right|bottom)\s*:\s*(\d+(?:\.\d+)?)px\s+solid\s+([^;\"'}]+)",
    re.IGNORECASE,
)
TRANSLUCENT_SEAM_RE = re.compile(r"^rgba\(\s*255\s*,\s*255\s*,\s*255\s*,", re.IGNORECASE)

# 2. 拦截跨镜重复的 PPT 式顶栏页眉类名
SLIDE_HEADER_CLASS_RE = re.compile(r'class\s*=\s*["\'][^"\']*\b(hud-top|slide-header|ppt-header)\b', re.IGNORECASE)

# 3. 拦截裸居中大黄字 / 单调居中大字块模式
CENTERED_NAKED_STAT_TEMPLATES = {"centered-naked-stat", "centered-single-line", "dead-center-yellow"}

STATIC_IMG_EXTS = (".jpg", ".jpeg", ".png", ".webp", ".bmp")
VIDEO_EXTS = (".mp4", ".mov", ".webm", ".mkv")


def lint_markup_text(content, filename="<markup>", rules=None):
    """扫描 HTML / CSS / JS 渲染源码中的典型 AI 味与 PPT 母版坏味道。"""
    rules = rules or {}
    errs = []

    if rules.get("forbid_single_side_thick_border", True):
        for m in SINGLE_SIDE_BORDER_RE.finditer(content):
            # 允许报纸双横线/表格细线 (<3px) 及全屏分屏半透明白缝线 (<=3px rgba(255,255,255,...))；彩色单侧粗条一律拦截
            px = float(m.group(2))
            col_expr = m.group(3).strip()
            if px < 3.0 or (px <= 3.0 and TRANSLUCENT_SEAM_RE.match(col_expr)):
                continue
            line_no = content[: m.start()].count("\n") + 1
            snippet = m.group(0).strip()
            errs.append(
                f"{filename}:{line_no} 检测到单侧粗色条边框 `{snippet}`（典型 AI 卡片样式，已禁用！请改为四边等宽 1~1.5px 细描边 + 圆角胶囊/瓷白板）。"
            )

    if rules.get("forbid_repeated_slide_header", True):
        hits = list(SLIDE_HEADER_CLASS_RE.finditer(content))
        if len(hits) > 2:
            errs.append(
                f"{filename}: 检测到 {len(hits)} 处重复的固定顶栏页眉（如 `.hud-top`），会导致强烈 PPT 母版套娃感！请取消跨镜固定页眉。"
            )

    for col in rules.get("forbidden_colors", []):
        pat = re.compile(re.escape(col), re.IGNORECASE)
        for m in pat.finditer(content):
            line_no = content[: m.start()].count("\n") + 1
            errs.append(
                f"{filename}:{line_no} 检测到禁用刺眼色值 `{col}`（请改用风格定义的白/深墨/财经红/钴蓝/翠绿等克制语义色，并用非对称参照组件承载数字）。"
            )

    return errs


def lint_plan_rules(plan_obj, style_obj, broll_receipts=None):
    """针对 plan.json 的编排结构执行去 PPT / 去呆板规则检查。"""
    errs = []
    rules = style_obj.get("rules", {})
    shots = plan_obj.get("shots", [])
    if not shots:
        return ["shots 列表为空"]

    max_subcut = float(rules.get("max_subcut_sec", 5.5))
    max_open_wait = float(rules.get("opening_max_static_wait_sec", 0.5))
    req_live_vid = bool(rules.get("require_live_video_for_entities", False))
    forbid_metaphor_slam = bool(rules.get("forbid_literal_title_on_metaphor_video", True))
    forbid_centered = bool(rules.get("forbid_centered_naked_stat", True))
    max_angled = rules.get("max_angled_3d_sandbox_shots")
    forbid_adj_cam = bool(rules.get("forbid_adjacent_same_camera_preset", False))

    # 1. 开场防假死门禁（检查首镜第 1 刀是否在 0.5s 内就有动态视频或动作进场）
    s0 = shots[0]
    sc0 = (s0.get("sub_cuts") or [{}])[0]
    if sc0:
        mtype0 = sc0.get("media_type", "")
        anims0 = sc0.get("mg_animations") or []
        if mtype0 in ("market_chart_3d", "mg_canvas"):
            # 若首刀直接上图表，检查是否有晚于 max_open_wait 才触发的首个动作
            late_triggers = []
            for a in anims0:
                m = re.search(r"(\d+(?:\.\d+)?)\s*s", a.get("trigger_cue", ""))
                if m and float(m.group(1)) - s0["t0"] > max_open_wait:
                    late_triggers.append(float(m.group(1)))
            if anims0 and len(late_triggers) == len(anims0):
                errs.append(
                    f"{s0['id']}.{sc0.get('sub_id','1A')}: 首镜开场所有图表动作均晚于 {min(late_triggers):.2f}s 启动（超出上限 {max_open_wait}s），会导致开头画面像卡死！请先用 1.2~1.5s/刀动态实景快切铺垫钩子句，或在 t=0 立即启动曲线绘制。"
                )

    angled_count = 0
    prev_cam = None

    for s in shots:
        sid = s["id"]
        cam = s.get("camera_preset", "")
        if cam == "angled_sandbox":
            angled_count += 1
        # 对纯 3D 图表镜头检查相邻机位重复（live_documentary / full_portrait / split_portrait_right 除外）
        if forbid_adj_cam and prev_cam and cam == prev_cam and cam not in (
            "live_documentary", "full_portrait", "split_portrait_right"
        ):
            errs.append(
                f"{sid}: 3D 空间机位 `{cam}` 与上一镜完全重复！请交替切换平视立体柱、Z轴景深叠压、穿框隧道、斜切分屏或实景浮卡。"
            )
        prev_cam = cam

        for sc in s.get("sub_cuts", []):
            cid = f"{sid}.{sc.get('sub_id', '?')}"
            dur = float(sc["t1"]) - float(sc["t0"])
            mtype = sc.get("media_type", "")
            tmpl = sc.get("template_id", "")
            asrc = (sc.get("asset_src") or "").strip()

            # 2. 单刀防钉死门禁（录屏演示与真人纯口播可适当放宽，解说混剪严格执行）
            limit = max_subcut * 1.6 if mtype in ("screen_rec", "portrait") else max_subcut
            if dur > limit + 0.05:
                errs.append(
                    f"{cid}: 单子切刀时长达 {dur:.2f}s（超过上限 {limit:.1f}s），长时间盯同一画面会产生 PPT 感！请按句中具象名词继续拆分子切刀。"
                )

            # 3. 实物素材严禁静态图片充数
            if req_live_vid and mtype in ("live_video", "metaphor_video"):
                if not asrc:
                    errs.append(f"{cid}: media_type 为 `{mtype}`，必须填写动态视频路径 `asset_src`（.mp4/.mov/.webm）。")
                elif asrc.lower().endswith(STATIC_IMG_EXTS):
                    errs.append(
                        f"{cid}: 实物/实景槽位使用了静态图片 `{asrc}`！静态图缩放仍有强烈 PPT 贴图感，请替换为 30fps 真动态实拍视频（.mp4）。"
                    )
                elif broll_receipts is not None and asrc.lower().endswith(VIDEO_EXTS):
                    norm = os.path.basename(asrc)
                    if norm not in broll_receipts and asrc not in broll_receipts:
                        errs.append(
                            f"{cid}: 动态视频 `{norm}` 缺少双帧运动核验回执！请先运行 `plan.py inspect-broll <workdir>` 抽帧确认画面对题且前后帧真在动。"
                        )

            # 4. 强视觉隐喻视频上禁止叠同义大字解释
            if forbid_metaphor_slam and mtype == "metaphor_video":
                for a in sc.get("mg_animations") or []:
                    if a.get("primitive") in ("slam", "kinetic-beat-slam", "scale_punch"):
                        errs.append(
                            f"{cid}: 隐喻实景视频上禁止再叠加冲击大字 `{a.get('target')}`（不要在蹦极/俯冲实拍上再砸『高开蹦极』大字，留给动态画面本身达意）。"
                        )

            # 5. 禁止呆板的居中裸数字/居中单行干字
            if forbid_centered and tmpl in CENTERED_NAKED_STAT_TEMPLATES:
                errs.append(
                    f"{cid}: 禁止使用呆板的居中裸数字/单行字模板 `{tmpl}`！请改用 `stat-scale-plus-gauge`、`breadth-matrix-100`、`scale-bar-tower`、`slant-dual-hypothesis` 或 `chapter-parallax-left`。"
                )
            desc_txt = (sc.get("visual_desc") or "") + " " + " ".join(
                (a.get("recipe") or "") + " " + (a.get("target") or "") for a in (sc.get("mg_animations") or [])
            )
            for col in rules.get("forbidden_colors", []):
                if col.lower() in desc_txt.lower():
                    errs.append(f"{cid}: 视觉描述或动效配方中出现了禁用刺眼色值 `{col}`。")

    if max_angled is not None and angled_count > int(max_angled):
        errs.append(
            f"全片使用了 {angled_count} 次斜侧 3D 沙盘视角（`angled_sandbox`），超过上限 {max_angled} 次！过多斜角会造成视觉疲劳。"
        )

    return errs


def main():
    args = sys.argv[1:]
    if not args:
        print("用法: python anti_ai_lint.py <html_or_js_or_css_path> [--forbid-colors '#FFE600']")
        sys.exit(0)
    target = args[0]
    fcols = ["#FFE600"]
    if "--forbid-colors" in args:
        idx = args.index("--forbid-colors")
        if idx + 1 < len(args):
            fcols = [c.strip() for c in args[idx + 1].split(",") if c.strip()]
    rules = {"forbid_single_side_thick_border": True, "forbid_repeated_slide_header": True, "forbidden_colors": fcols}

    files = []
    if os.path.isdir(target):
        for r, _, fns in os.walk(target):
            for fn in fns:
                if fn.endswith((".html", ".css", ".js", ".jsx", ".tsx")):
                    files.append(os.path.join(r, fn))
    else:
        files = [target]

    all_errs = []
    for fp in files:
        with open(fp, encoding="utf-8", errors="ignore") as f:
            all_errs.extend(lint_markup_text(f.read(), os.path.basename(fp), rules))

    if all_errs:
        print(f"❌ Anti-AI 样式扫描发现 {len(all_errs)} 处违规：")
        for e in all_errs:
            print("  -", e)
        sys.exit(1)
    print(f"✅ Anti-AI 样式扫描通过（共检查 {len(files)} 个文件）。")


if __name__ == "__main__":
    main()
