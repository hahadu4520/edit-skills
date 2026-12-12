#!/usr/bin/env python3
"""
shared/vfx3d/render_vfx.py — Unified CLI for edit-skills 3D Portrait VFX Engine.

Usage:
  python render_vfx.py --list
  python render_vfx.py --effect prop_burst   --theme christmas --input raw.mp4 --start 0.0 --duration 2.67 --out N01.mp4
  python render_vfx.py --effect orbit_3d     --theme christmas --input raw.mp4 --start 2.67 --duration 2.90 --out N02.mp4
  python render_vfx.py --effect vehicle_road --theme christmas --input raw.mp4 --start 5.57 --duration 4.57 --out N03.mp4
  python render_vfx.py --effect vehicle_sky  --theme christmas --input raw.mp4 --start 5.57 --duration 7.00 --freeze-at 3.7 --out N03_sky.mp4
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if os.path.dirname(HERE) not in sys.path:
    sys.path.insert(0, os.path.dirname(HERE))

from vfx3d.core import (
    probe_video, resolve_rvm_model, decode_segment, run_rvm_matting,
)
from vfx3d.effects import EFFECT_REGISTRY


def find_theme_roots():
    """Search theme packs in local skill/themes/ and repo plugins/festive-3d-vfx/."""
    roots = []
    # When synced into plugins/<name>/skills/<name>/scripts/vfx3d/
    skill_root = os.path.normpath(os.path.join(HERE, "..", ".."))
    roots.append(os.path.join(skill_root, "themes"))
    # When run directly from shared/vfx3d/
    repo_root = os.path.normpath(os.path.join(HERE, "..", ".."))
    roots.append(os.path.join(repo_root, "plugins", "festive-3d-vfx", "skills", "festive-3d-vfx", "themes"))
    return [r for r in roots if os.path.isdir(r)]


def resolve_theme(theme_name_or_dir):
    if os.path.isdir(theme_name_or_dir) and os.path.isfile(os.path.join(theme_name_or_dir, "theme.json")):
        tdir = os.path.abspath(theme_name_or_dir)
        return json.load(open(os.path.join(tdir, "theme.json"), encoding="utf-8")), tdir
    for root in find_theme_roots():
        cand = os.path.join(root, theme_name_or_dir)
        if os.path.isfile(os.path.join(cand, "theme.json")):
            return json.load(open(os.path.join(cand, "theme.json"), encoding="utf-8")), cand
    raise FileNotFoundError(f"Theme '{theme_name_or_dir}' not found in {find_theme_roots()}")


def list_all():
    print("=== Available 3D Portrait VFX Effects ===")
    for k, meta in EFFECT_REGISTRY.items():
        print(f"  - {k:14s} : {meta['title']}")
    print("\n=== Available Themes ===")
    seen = set()
    for root in find_theme_roots():
        for name in sorted(os.listdir(root)):
            tf = os.path.join(root, name, "theme.json")
            if os.path.isfile(tf) and name not in seen:
                seen.add(name)
                cfg = json.load(open(tf, encoding="utf-8"))
                print(f"  - {name:14s} : {cfg.get('title', name)} ({os.path.join(root, name)})")


def main():
    p = argparse.ArgumentParser(description="edit-skills 3D Portrait VFX Engine (RVM + 3D Compositing)")
    p.add_argument("--list", action="store_true", help="List available effects and themes")
    p.add_argument("--effect", choices=sorted(EFFECT_REGISTRY.keys()), help="Effect ID to render")
    p.add_argument("--theme", default="christmas", help="Theme name or path to folder with theme.json")
    p.add_argument("--input", help="Source portrait video path")
    p.add_argument("--start", type=float, default=0.0, help="Start time in seconds")
    p.add_argument("--duration", type=float, default=4.0, help="Output duration in seconds")
    p.add_argument("--frames", type=int, default=None, help="Exact frame count (overrides --duration)")
    p.add_argument("--fps", type=int, default=None, help="Output FPS (defaults to source video FPS, rounded)")
    p.add_argument("--width", type=int, default=None, help="Output width (defaults to source width)")
    p.add_argument("--height", type=int, default=None, help="Output height (defaults to source height)")
    p.add_argument("--out", help="Output MP4 path (libx264, yuv420p, -an)")
    p.add_argument("--qa-strip", default=None, help="Optional 6-frame QA contact sheet JPG output path")
    p.add_argument("--rvm-model", default=None, help="Explicit path to rvm_mobilenetv3_fp32.onnx")
    p.add_argument("--side", choices=["right", "left"], default="right", help="Hand side for prop_burst")
    p.add_argument("--trigger-sec", type=float, default=None, help="Pop-open trigger time (s) for prop_burst")
    p.add_argument("--freeze-at", type=float, default=None, help="Smile freeze timestamp (s from clip start) for vehicle_sky")
    args = p.parse_args()

    if args.list:
        list_all()
        return

    if not args.effect or not args.input or not args.out:
        p.error("--effect, --input, and --out are required (or use --list)")

    src_w, src_h, src_fps, _ = probe_video(args.input)
    w = args.width or src_w
    h = args.height or src_h
    fps = args.fps or max(1, int(round(src_fps)))
    n_frames = args.frames if args.frames is not None else max(1, int(round(args.duration * fps)))

    theme_cfg, theme_dir = resolve_theme(args.theme)
    skill_root = os.path.normpath(os.path.join(HERE, "..", ".."))
    rvm_path = resolve_rvm_model(args.rvm_model, skill_root=skill_root)

    # For vehicle_sky, decode source clip up to max(duration, freeze_at+0.5) so frozen frame is valid
    decode_n = n_frames
    if args.effect == "vehicle_sky" and args.freeze_at is not None:
        decode_n = max(12, min(n_frames, int(round((args.freeze_at + 0.5) * fps))))

    print(f"[vfx3d] effect={args.effect} theme={args.theme} canvas={w}x{h}@{fps}fps frames={n_frames}")
    frames = decode_segment(args.input, args.start, decode_n, w, h, fps)
    alphas = run_rvm_matting(frames, rvm_path)

    opts = {
        "side": args.side,
        "duration": n_frames / float(fps),
        "freeze_sec": args.freeze_at,
    }
    if args.trigger_sec is not None:
        opts["trigger_sec"] = args.trigger_sec

    fn = EFFECT_REGISTRY[args.effect]["fn"]
    fn(frames, alphas, fps, theme_cfg, theme_dir, args.out, qa_path=args.qa_strip, options=opts)
    print(f"[vfx3d] Done -> {args.out}")


if __name__ == "__main__":
    main()
