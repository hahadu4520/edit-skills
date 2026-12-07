#!/usr/bin/env python3
"""
shared/motion/render_block.py
L2 动效积木统一入口：
  1. --list              列出当前仓库/插件下所有可用的 L2 积木及其状态（✓ / △）
  2. --block <id> --style <style> --out <out.mp4>
     调用本地 Playwright + ffmpeg 按 30/60fps 逐帧调用 window.__seek(t) 渲染无损 MP4
"""

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def resolve_root() -> Path:
    here = Path(__file__).resolve().parent
    # When running from repo root shared/motion/
    if (here.parent.parent / "templates" / "blocks").exists():
        return here.parent.parent
    # When synced inside plugins/<p>/skills/<p>/scripts/motion/
    if (here / "library" / "templates" / "blocks").exists():
        return here / "library"
    return here.parent.parent


def list_blocks(root: Path) -> None:
    blocks_dir = root / "templates" / "blocks"
    if not blocks_dir.exists():
        print("No templates/blocks directory found.")
        return
    print(f"L2 Motion Blocks in {blocks_dir}:")
    for bdir in sorted(blocks_dir.iterdir()):
        meta_p = bdir / "block.json"
        if not meta_p.exists():
            continue
        meta = json.loads(meta_p.read_text(encoding="utf-8"))
        l2 = meta.get("split_into_blocks", {}).get("l2_module", {})
        print(f"  - {bdir.name:24s} | {l2.get('name', '')} | {meta.get('duration_sec', '?')}s | {meta.get('promotion_verdict', '')}")


def render_mp4(root: Path, block_id: str, style_id: str, out_mp4: Path, fps: int, copy_key: str) -> None:
    block_html = root / "templates" / "blocks" / block_id / "block.html"
    meta_p = root / "templates" / "blocks" / block_id / "block.json"
    style_p = root / "styles" / f"{style_id}.json"

    if not block_html.exists():
        sys.exit(f"Block not found: {block_html}")
    meta = json.loads(meta_p.read_text(encoding="utf-8"))
    duration = float(meta.get("duration_sec", 6.0))
    skin_id = "pixel_dark"
    if style_p.exists():
        style_data = json.loads(style_p.read_text(encoding="utf-8"))
        skin_id = style_data.get("motion", {}).get("skin_id", skin_id)

    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        sys.exit("Playwright not installed. Run: pip install playwright && playwright install chromium")

    total_frames = max(1, int(round(duration * fps)))
    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        with sync_playwright() as p:
            browser = p.chromium.launch()
            page = browser.new_page(viewport={"width": 1280, "height": 720})
            page.goto(block_html.resolve().as_uri(), wait_until="load")
            page.evaluate(
                """([skin, copy]) => {
                    document.body.classList.add('in-iframe');
                    if (window.__setSkin) window.__setSkin(skin);
                    if (window.__setCopy && copy) window.__setCopy(copy);
                }""",
                [skin_id, copy_key],
            )
            for i in range(total_frames):
                t = i / fps
                page.evaluate("(t) => window.__seek && window.__seek(t)", t)
                page.screenshot(path=str(tmp_dir / f"frame_{i:05d}.png"))
            browser.close()

        out_mp4.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            [
                "ffmpeg", "-y", "-v", "error",
                "-framerate", str(fps),
                "-i", str(tmp_dir / "frame_%05d.png"),
                "-c:v", "libx264", "-preset", "fast", "-crf", "16",
                "-pix_fmt", "yuv420p",
                str(out_mp4),
            ],
            check=True,
        )
    print(f"Rendered {block_id} (style={style_id}, skin={skin_id}, {total_frames} frames @ {fps}fps) -> {out_mp4}")


def main() -> None:
    parser = argparse.ArgumentParser(description="edit-skills shared/motion L2 block renderer")
    parser.add_argument("--list", action="store_true", help="List available L2 motion blocks")
    parser.add_argument("--block", default="", help="Block ID in templates/blocks/")
    parser.add_argument("--style", default="pixel", help="Style ID in styles/ (e.g. pixel, koubo)")
    parser.add_argument("--copy", default="orig", help="Copy preset key inside block.html")
    parser.add_argument("--fps", type=int, default=30, help="Output FPS (default: 30)")
    parser.add_argument("--out", type=Path, default=None, help="Output MP4 path")
    args = parser.parse_args()

    root = resolve_root()
    if args.list or not args.block:
        list_blocks(root)
        return
    if not args.out:
        sys.exit("Please provide --out /path/to/output.mp4")
    render_mp4(root, args.block, args.style, args.out, args.fps, args.copy)


if __name__ == "__main__":
    main()
