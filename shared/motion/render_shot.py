#!/usr/bin/env python3
"""
shared/motion/render_shot.py
L3 单镜隔离渲染引擎（Per-Shot Isolation + 内容哈希增量缓存）
用法：
  python render_shot.py --project work/project.json --shot N10 --mode keyframe
  python render_shot.py --project work/project.json --shot N10 --mode video
  python render_shot.py --project work/project.json --all --mode keyframe
"""
import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path


def resolve_repo_root() -> Path:
    here = Path(__file__).resolve().parent
    if (here.parent.parent / "templates" / "blocks").exists():
        return here.parent.parent
    if (here / "library" / "templates" / "blocks").exists():
        return here / "library"
    return here.parent.parent


def compute_shot_hash(shot_data: dict, block_html: Path, mode: str, canvas: dict) -> str:
    h = hashlib.sha256()
    h.update(mode.encode("utf-8"))
    h.update(json.dumps(canvas, sort_keys=True, ensure_ascii=False).encode("utf-8"))
    h.update(json.dumps(shot_data, sort_keys=True, ensure_ascii=False).encode("utf-8"))
    if block_html.exists():
        h.update(block_html.read_bytes())
    return h.hexdigest()[:16]


def render_one_shot(repo_root: Path, project_path: Path, shot_id: str, mode: str, force: bool = False) -> Path:
    project = json.loads(project_path.read_text(encoding="utf-8"))
    work_dir = project_path.parent
    shot_path = work_dir / "shots" / f"{shot_id}.json"
    if not shot_path.exists():
        sys.exit(f"Shot JSON not found: {shot_path}")

    shot = json.loads(shot_path.read_text(encoding="utf-8"))
    block_id = shot["block_id"]
    block_html = repo_root / "templates" / "blocks" / block_id / "block.html"
    if not block_html.exists():
        sys.exit(f"L2 block not found: {block_html}")

    canvas = project.get("canvas", {"width": 1080, "height": 1440, "fps": 30})
    skin = shot.get("skin") or project.get("skin", "editorial_grid_dark")
    t0 = float(shot.get("t0", 0.0))
    t1 = float(shot.get("t1", 5.0))
    dur = round(max(0.1, t1 - t0), 3)
    kf_at = float(shot.get("keyframe_at", round(dur * 0.75, 2)))

    out_dir = work_dir / ("keyframes" if mode == "keyframe" else "renders")
    cache_dir = work_dir / ".cache"
    out_dir.mkdir(parents=True, exist_ok=True)
    cache_dir.mkdir(parents=True, exist_ok=True)

    ext = "jpg" if mode == "keyframe" else "mp4"
    out_file = out_dir / f"{shot_id}.{ext}"
    hash_file = cache_dir / f"{shot_id}.{mode}.sha256"
    cur_hash = compute_shot_hash(shot, block_html, mode, canvas)

    if not force and out_file.exists() and hash_file.exists():
        if hash_file.read_text(encoding="utf-8").strip() == cur_hash:
            print(f"[CACHE HIT] {shot_id} ({mode}) -> {out_file}")
            return out_file

    props_tmp = cache_dir / f"{shot_id}.props.json"
    props_tmp.write_text(json.dumps(shot.get("props", {}), ensure_ascii=False), encoding="utf-8")

    cdp_script = Path(__file__).resolve().parent / "cdp_renderer.mjs"
    target_out = out_file if (mode == "keyframe" or not shot.get("mascot")) else (cache_dir / f"{shot_id}.base.mp4")

    cmd = [
        "node", str(cdp_script),
        "--html", str(block_html),
        "--out", str(target_out),
        "--mode", mode,
        "--width", str(canvas.get("width", 1080)),
        "--height", str(canvas.get("height", 1440)),
        "--fps", str(canvas.get("fps", 30)),
        "--duration", f"{dur:.3f}",
        "--at", f"{kf_at:.3f}",
        "--skin", skin,
        "--props-file", str(props_tmp),
    ]
    subprocess.run(cmd, check=True)

    # Optional L1 mascot overlay (contract: enter_t defaults to 0.0 -> Frame 1 presence!)
    mascot = shot.get("mascot")
    if mode == "video" and mascot and mascot.get("clip"):
        m_clip = Path(mascot["clip"])
        enter_t = float(mascot.get("enter_t", 0.0))
        mx, my = int(mascot.get("x", 780)), int(mascot.get("y", 860))
        mw, mh = int(mascot.get("w", 186)), int(mascot.get("h", 356))
        fc = (
            f"[1:v]scale={mw}:{mh}:flags=lanczos,setpts=PTS-STARTPTS+{enter_t:.3f}/TB[m];"
            f"[0:v][m]overlay=x={mx}:y={my}:enable='gte(t,{enter_t:.3f})':shortest=0[v]"
        )
        subprocess.run([
            "ffmpeg", "-y", "-v", "error",
            "-i", str(target_out), "-i", str(m_clip),
            "-filter_complex", fc, "-map", "[v]",
            "-t", f"{dur:.3f}",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "17",
            "-r", str(canvas.get("fps", 30)),
            str(out_file),
        ], check=True)

    hash_file.write_text(cur_hash, encoding="utf-8")
    return out_file


def main() -> None:
    parser = argparse.ArgumentParser(description="Per-shot isolated L3 renderer with hash caching")
    parser.add_argument("--project", type=Path, required=True, help="Path to work/<proj>/project.json")
    parser.add_argument("--shot", default="", help="Single shot ID (e.g. N10)")
    parser.add_argument("--all", action="store_true", help="Render all shots listed in project.json")
    parser.add_argument("--mode", choices=["keyframe", "video"], default="keyframe")
    parser.add_argument("--force", action="store_true", help="Ignore hash cache")
    args = parser.parse_args()

    repo_root = resolve_repo_root()
    project = json.loads(args.project.read_text(encoding="utf-8"))
    shot_ids = project.get("shot_order", []) if args.all else [args.shot]
    if not shot_ids or not shot_ids[0]:
        sys.exit("Provide --shot <ID> or --all")

    for sid in shot_ids:
        render_one_shot(repo_root, args.project, sid, args.mode, force=args.force)


if __name__ == "__main__":
    main()
