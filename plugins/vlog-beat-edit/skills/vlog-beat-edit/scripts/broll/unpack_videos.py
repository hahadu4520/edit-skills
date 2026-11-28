#!/usr/bin/env python3
"""30fps 动态视频素材无掉帧预解码工具（shared/broll/unpack_videos.py）。

解决浏览器 <video> 随机寻帧异步卡顿与掉帧问题：
将候选 .mp4 / .mov / .webm 实景视频预先用 ffmpeg 解码为等帧率（默认 30fps）的序列帧目录，
并生成 manifest.json 供多进程渲染器通过 <img class="vframe"> + img.decode() 零延迟精确寻帧。

用法：
  python unpack_videos.py <videos_dir> <out_frames_dir> [--fps 30] [--max-sec 10] [--size 1600x900]
"""
import json
import os
import shutil
import subprocess
import sys


def unpack_all(vid_dir, out_dir, fps=30, max_sec=10.0, size="1600x900"):
    w, h = [int(x) for x in size.lower().split("x")]
    if os.path.exists(out_dir):
        shutil.rmtree(out_dir)
    os.makedirs(out_dir, exist_ok=True)

    manifest = {}
    for fn in sorted(os.listdir(vid_dir)):
        if not fn.lower().endswith((".mp4", ".mov", ".webm", ".mkv")):
            continue
        key = os.path.splitext(fn)[0]
        src = os.path.join(vid_dir, fn)
        dst = os.path.join(out_dir, key)
        os.makedirs(dst, exist_ok=True)
        vf = f"fps={fps},scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h}"
        subprocess.run(
            ["ffmpeg", "-v", "error", "-y", "-i", src, "-t", str(max_sec), "-vf", vf, "-q:v", "3", os.path.join(dst, "f_%03d.jpg")],
            check=True,
        )
        cnt = len([x for x in os.listdir(dst) if x.endswith(".jpg")])
        manifest[key] = cnt
        print(f"[unpack] {key}: {cnt} 帧 @ {fps}fps ({w}x{h})", flush=True)

    man_path = os.path.join(out_dir, "manifest.json")
    with open(man_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
    print(f"✅ 完成：共预解 {len(manifest)} 段动态视频 -> {man_path}", flush=True)


def main():
    args = sys.argv[1:]
    if len(args) < 2:
        print(__doc__)
        sys.exit(0)
    fps = int(args[args.index("--fps") + 1]) if "--fps" in args else 30
    max_sec = float(args[args.index("--max-sec") + 1]) if "--max-sec" in args else 10.0
    size = args[args.index("--size") + 1] if "--size" in args else "1600x900"
    unpack_all(args[0], args[1], fps=fps, max_sec=max_sec, size=size)


if __name__ == "__main__":
    main()
