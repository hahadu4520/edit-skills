#!/usr/bin/env python3
"""
motion-ref-lib/scripts/ingest.py (v2.0)
Ingests a reference video clip (or a trimmed highlight module from a long video)
into motion-ref-lib/cases/<case_id>/:
  1. Optional --start / --end trimming to extract a 2-20s highlight shot
  2. Optional --auto-crop (detects active video band in mobile screen recordings)
     or manual --crop W:H:X:Y
  3. Writes clean ref.mp4 + extracts metadata via ffprobe
  4. Renders timestamped contact_sheet.jpg (4x3 overview)
  5. Optional --dense / --dense-fps renders dense_sheet.jpg for action-phase easing inspection
  6. Computes per-frame motion energy & stillness ratio on the cropped ref.mp4
  7. Scaffolds v2.0 breakdown.json (with L1/L2 block spec & social safe zones) and replica.html
"""

import argparse
import json
import math
import shutil
import subprocess
import sys
from pathlib import Path


def run(cmd: list[str], capture: bool = False) -> str:
    res = subprocess.run(
        cmd,
        check=True,
        stdout=subprocess.PIPE if capture else None,
        stderr=subprocess.PIPE if capture else None,
        text=True,
    )
    return res.stdout if capture else ""


def parse_timecode(val: str | None) -> float | None:
    if val is None:
        return None
    s = str(val).strip()
    if not s:
        return None
    if ":" not in s:
        return float(s)
    parts = [float(p) for p in s.split(":")]
    if len(parts) == 2:
        return parts[0] * 60.0 + parts[1]
    if len(parts) == 3:
        return parts[0] * 3600.0 + parts[1] * 60.0 + parts[2]
    raise ValueError(f"Unsupported timecode format: {val}")


def probe_video(video_path: Path) -> dict:
    out = run(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=width,height,r_frame_rate,duration",
            "-show_entries",
            "format=duration",
            "-of",
            "json",
            str(video_path),
        ],
        capture=True,
    )
    data = json.loads(out)
    stream = data["streams"][0]
    num, den = stream["r_frame_rate"].split("/")
    fps = round(float(num) / max(1.0, float(den)), 2)
    duration = float(stream.get("duration") or data["format"].get("duration") or 0)
    return {
        "width": int(stream["width"]),
        "height": int(stream["height"]),
        "fps": fps,
        "duration_sec": round(duration, 3),
    }


def detect_active_crop(
    video_path: Path,
    src_w: int,
    src_h: int,
    start_sec: float | None = None,
    end_sec: float | None = None,
) -> str | None:
    """
    Detects the active video rectangle inside mobile screen recordings
    (e.g. portrait 9:16 captures with black letterbox + static bottom social UI chrome).
    Returns ffmpeg crop string 'W:H:X:Y' or None if no crop is needed.
    """
    sw = 160
    sh = int(round(src_h * sw / src_w))
    sh = sh if sh % 2 == 0 else sh + 1

    # Sample up to 6 frames across the target segment
    meta = probe_video(video_path)
    t0 = start_sec if start_sec is not None else 0.0
    t1 = end_sec if end_sec is not None else meta["duration_sec"]
    span = max(0.5, t1 - t0)
    sample_fps = max(0.25, min(2.0, 6.0 / span))

    cmd = ["ffmpeg", "-v", "error"]
    if start_sec is not None:
        cmd += ["-ss", f"{t0:.3f}"]
    cmd += ["-i", str(video_path)]
    if end_sec is not None:
        cmd += ["-t", f"{span:.3f}"]
    cmd += [
        "-vf",
        f"fps={sample_fps:.4f},scale={sw}:{sh},format=gray",
        "-frames:v",
        "6",
        "-f",
        "rawvideo",
        "-",
    ]
    proc = subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    raw = proc.stdout
    frame_size = sw * sh
    n_frames = len(raw) // frame_size
    if n_frames < 1:
        return None

    row_nonzero = [0.0] * sh
    row_tdiff = [0.0] * sh

    for y in range(sh):
        nz = 0
        for f in range(n_frames):
            base = f * frame_size + y * sw
            row = raw[base : base + sw]
            nz += sum(1 for px in row if px > 18)
        row_nonzero[y] = nz / (n_frames * sw)

        if n_frames >= 2:
            td = 0
            for f in range(1, n_frames):
                b0 = (f - 1) * frame_size + y * sw
                b1 = f * frame_size + y * sw
                r0 = raw[b0 : b0 + sw]
                r1 = raw[b1 : b1 + sw]
                td += sum(abs(a - b) for a, b in zip(r0, r1))
            row_tdiff[y] = td / ((n_frames - 1) * sw)

    # A row is part of the active video if it has broad content (>30% width lit)
    # or noticeable temporal motion (>1.8 avg gray delta across the row).
    active = [
        (row_nonzero[y] > 0.30) or (row_tdiff[y] > 1.8)
        for y in range(sh)
    ]

    # Bridge tiny dark gaps (<= 3 scaled rows) inside the active video
    i = 0
    while i < sh:
        if not active[i]:
            j = i
            while j < sh and not active[j]:
                j += 1
            if i > 0 and j < sh and (j - i) <= 3:
                for k in range(i, j):
                    active[k] = True
            i = j
        else:
            i += 1

    # Extract contiguous active vertical bands
    bands: list[tuple[int, int, float]] = []
    i = 0
    while i < sh:
        if active[i]:
            j = i
            while j < sh and active[j]:
                j += 1
            h_band = j - i
            if h_band >= max(16, int(sh * 0.16)):
                avg_td = sum(row_tdiff[i:j]) / h_band
                avg_nz = sum(row_nonzero[i:j]) / h_band
                # Favor bands with real motion + solid horizontal fill
                score = h_band * (0.5 + avg_nz) * (1.0 + avg_td * 0.8)
                bands.append((i, j, score))
            i = j
        else:
            i += 1

    if not bands:
        return None

    best_y0, best_y1, _ = max(bands, key=lambda b: b[2])
    # If the band already covers >92% of the frame height, no crop needed
    if (best_y1 - best_y0) / sh > 0.92:
        return None

    scale_y = src_h / sh
    y0 = max(0, int(round(best_y0 * scale_y)))
    y1 = min(src_h, int(round(best_y1 * scale_y)))
    h = y1 - y0
    # Make even dimensions for yuv420p compatibility
    y0 = y0 - (y0 % 2)
    h = h - (h % 2)
    w = src_w - (src_w % 2)
    if h < 120:
        return None
    return f"{w}:{h}:0:{y0}"


def prepare_ref_clip(
    src_video: Path,
    dst_video: Path,
    start_sec: float | None,
    end_sec: float | None,
    crop_box: str | None,
) -> None:
    needs_process = (start_sec is not None) or (end_sec is not None) or bool(crop_box)
    if not needs_process:
        if src_video.resolve() != dst_video.resolve():
            shutil.copy2(src_video, dst_video)
        return

    cmd = ["ffmpeg", "-y", "-v", "error"]
    if start_sec is not None:
        cmd += ["-ss", f"{start_sec:.3f}"]
    cmd += ["-i", str(src_video)]
    if end_sec is not None:
        dur = max(0.2, end_sec - (start_sec or 0.0))
        cmd += ["-t", f"{dur:.3f}"]
    if crop_box:
        cmd += ["-vf", f"crop={crop_box}"]
    cmd += [
        "-c:v",
        "libx264",
        "-preset",
        "fast",
        "-crf",
        "18",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-b:a",
        "128k",
        str(dst_video),
    ]
    run(cmd)


def make_contact_sheet(
    video_path: Path,
    out_jpg: Path,
    duration: float,
    cols: int = 4,
    rows: int = 3,
    tile_width: int = 480,
) -> None:
    total = cols * rows
    sample_fps = max(0.2, total / max(0.5, duration))
    vf = (
        f"fps={sample_fps:.4f},"
        f"scale={tile_width}:-1,"
        f"drawtext=text='%{{pts\\:hms}}':x=10:y=10:fontsize=18:fontcolor=white:box=1:boxcolor=black@0.65,"
        f"tile={cols}x{rows}"
    )
    try:
        run(["ffmpeg", "-y", "-v", "error", "-i", str(video_path), "-vf", vf, "-frames:v", "1", str(out_jpg)])
    except subprocess.CalledProcessError:
        vf_plain = f"fps={sample_fps:.4f},scale={tile_width}:-1,tile={cols}x{rows}"
        run(["ffmpeg", "-y", "-v", "error", "-i", str(video_path), "-vf", vf_plain, "-frames:v", "1", str(out_jpg)])


def make_dense_sheet(
    video_path: Path,
    out_jpg: Path,
    duration: float,
    dense_fps: float | None = None,
) -> tuple[float, int, int]:
    """Renders a high-density action-phase contact sheet (4 columns, up to 24 frames)."""
    if dense_fps is not None and dense_fps > 0:
        fps = dense_fps
        total_frames = max(4, min(24, int(math.ceil(duration * fps))))
    else:
        total_frames = 16 if duration <= 12.0 else 20
        fps = max(0.5, total_frames / max(0.5, duration))

    cols = 4
    rows = max(1, int(math.ceil(total_frames / cols)))
    vf = (
        f"fps={fps:.4f},"
        f"scale=420:-1,"
        f"drawtext=text='%{{pts\\:flt}}s':x=8:y=8:fontsize=16:fontcolor=yellow:box=1:boxcolor=black@0.7,"
        f"tile={cols}x{rows}"
    )
    try:
        run(["ffmpeg", "-y", "-v", "error", "-i", str(video_path), "-vf", vf, "-frames:v", "1", str(out_jpg)])
    except subprocess.CalledProcessError:
        vf_plain = f"fps={fps:.4f},scale=420:-1,tile={cols}x{rows}"
        run(["ffmpeg", "-y", "-v", "error", "-i", str(video_path), "-vf", vf_plain, "-frames:v", "1", str(out_jpg)])
    return round(fps, 2), cols, rows


def compute_motion_profile(video_path: Path, sample_fps: int = 10) -> dict:
    """Computes lightweight frame-to-frame L1 pixel diff energy on tiny 64x36 grayscale frames."""
    cmd = [
        "ffmpeg",
        "-v",
        "error",
        "-i",
        str(video_path),
        "-vf",
        f"fps={sample_fps},scale=64:36,format=gray",
        "-f",
        "rawvideo",
        "-",
    ]
    proc = subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    raw = proc.stdout
    frame_size = 64 * 36
    n_frames = len(raw) // frame_size
    if n_frames < 2:
        return {"sample_fps": sample_fps, "stillness_ratio": 0.0, "peak_energy": 0.0, "energies": []}

    energies = []
    still_count = 0
    for i in range(1, n_frames):
        prev = raw[(i - 1) * frame_size : i * frame_size]
        curr = raw[i * frame_size : (i + 1) * frame_size]
        diff = sum(abs(a - b) for a, b in zip(prev, curr)) / (frame_size * 255.0)
        energies.append({"t": round(i / sample_fps, 2), "energy": round(diff, 4)})
        if diff < 0.006:
            still_count += 1

    return {
        "sample_fps": sample_fps,
        "stillness_ratio": round(still_count / max(1, len(energies)), 3),
        "peak_energy": round(max((e["energy"] for e in energies), default=0.0), 4),
        "energies": energies,
    }


REPLICA_TEMPLATE = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8" />
  <title>Replica · __CASE_ID__</title>
  <style>
    * { box-sizing: border-box; margin: 0; padding: 0; }
    html, body { width: 100%; height: 100%; overflow: hidden; background: #090d16; color: #f8fafc; }
    #stage { position: relative; width: 100%; height: 100%; display: flex; align-items: center; justify-content: center; font-family: -apple-system, "PingFang SC", sans-serif; }
  </style>
</head>
<body>
  <div id="stage">
    <div id="placeholder" style="font-family:monospace;font-size:14px;opacity:0.7;">__CASE_ID__ · replica placeholder (t=0.00s)</div>
  </div>
  <script>
    const DURATION = __DURATION__;
    const ph = document.getElementById("placeholder");
    window.__seek = (t) => {
      const clamped = Math.max(0, Math.min(DURATION, Number(t) || 0));
      ph.textContent = `__CASE_ID__ · replica ready (t=${clamped.toFixed(2)}s / ${DURATION.toFixed(2)}s)`;
    };
    window.__seek(0);
  </script>
</body>
</html>
"""


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Ingest a reference clip or highlight module into motion-ref-lib (v2.0)."
    )
    parser.add_argument("video", type=Path, help="Path to reference video file")
    parser.add_argument("--id", required=True, help="Case ID, e.g. 009-roster-spotlight")
    parser.add_argument("--module-id", default="", help="Optional module key, e.g. roster_spotlight")
    parser.add_argument("--start", default=None, help="Start time (seconds or MM:SS)")
    parser.add_argument("--end", default=None, help="End time (seconds or MM:SS)")
    parser.add_argument(
        "--auto-crop",
        action="store_true",
        help="Auto-detect and crop active video band from mobile screen recordings",
    )
    parser.add_argument("--crop", default=None, help="Manual ffmpeg crop box W:H:X:Y (overrides --auto-crop)")
    parser.add_argument(
        "--dense",
        action="store_true",
        help="Also generate dense_sheet.jpg for action-phase easing inspection",
    )
    parser.add_argument(
        "--dense-fps",
        type=float,
        default=None,
        help="Explicit FPS for dense_sheet.jpg (implies --dense)",
    )
    parser.add_argument(
        "--category",
        default="explainer-module",
        choices=[
            "chart",
            "big-number",
            "frameless-overlay",
            "concept-flow",
            "editorial-quote",
            "3d-broll",
            "talking-head-pack",
            "explainer-module",
        ],
    )
    parser.add_argument(
        "--info-pattern",
        default="other",
        choices=[
            "causal_flow",
            "roster_spotlight",
            "profile_trait_stage",
            "metric_shift",
            "review_gate",
            "contrast_flash",
            "brand_trait",
            "ab_compare",
            "step_list",
            "concept_metaphor",
            "other",
        ],
    )
    parser.add_argument(
        "--tier",
        default="2d",
        choices=["2d", "2.5d", "webgl-fx", "3d-three"],
    )
    args = parser.parse_args()

    if not args.video.exists():
        sys.exit(f"Video not found: {args.video}")

    start_sec = parse_timecode(args.start)
    end_sec = parse_timecode(args.end)
    if start_sec is not None and end_sec is not None and end_sec <= start_sec:
        sys.exit(f"--end ({end_sec}) must be greater than --start ({start_sec})")

    src_meta = probe_video(args.video)
    crop_box = args.crop
    if not crop_box and args.auto_crop:
        crop_box = detect_active_crop(args.video, src_meta["width"], src_meta["height"], start_sec, end_sec)
        if crop_box:
            print(f"[auto-crop] Detected active video band: {crop_box}")
        else:
            print("[auto-crop] Full frame is already active; skipping crop.")

    root = Path(__file__).resolve().parent.parent
    case_dir = root / "cases" / args.id
    case_dir.mkdir(parents=True, exist_ok=True)

    ref_dst = case_dir / "ref.mp4"
    prepare_ref_clip(args.video, ref_dst, start_sec, end_sec, crop_box)

    meta = probe_video(ref_dst)
    make_contact_sheet(ref_dst, case_dir / "contact_sheet.jpg", meta["duration_sec"])

    dense_info = None
    if args.dense or args.dense_fps is not None:
        dfps, dcols, drows = make_dense_sheet(ref_dst, case_dir / "dense_sheet.jpg", meta["duration_sec"], args.dense_fps)
        dense_info = {"fps": dfps, "grid": f"{dcols}x{drows}"}

    profile = compute_motion_profile(ref_dst)
    (case_dir / "motion_profile.json").write_text(
        json.dumps(
            {
                "meta": meta,
                "source_crop": crop_box or "",
                "dense_sheet": dense_info,
                "motion": profile,
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    breakdown_path = case_dir / "breakdown.json"
    if not breakdown_path.exists():
        module_key = args.module_id or args.info_pattern
        seg_start = round(start_sec, 2) if start_sec is not None else 0.0
        seg_end = round(end_sec, 2) if end_sec is not None else round(src_meta["duration_sec"], 2)
        breakdown = {
            "schema_version": "2.0",
            "case_id": args.id,
            "module_id": module_key,
            "source_url": "",
            "source_clip": {
                "file": str(args.video.resolve()),
                "segment_sec": [seg_start, seg_end],
                "crop_box": crop_box or "",
            },
            "category": args.category,
            "info_pattern": args.info_pattern,
            "secondary_patterns": [],
            "dimension_tier": args.tier,
            "duration_sec": meta["duration_sec"],
            "social_layout": {
                "mode": "full_cutaway",
                "aspect_ratios": ["16:9", "9:16", "3:4"],
                "safe_zone": {
                    "bottom_subtitle_reserve_pct": 14,
                    "top_chapter_bar_pct": 10,
                    "speaker_pip_slot": "bottom_right_optional",
                },
            },
            "why_it_looks_good": [],
            "composition": {
                "framed_or_frameless": "full-canvas",
                "whitespace_ratio": 0.45,
                "font_size_contrast_ratio": 3.5,
                "focal_point_strategy": "",
            },
            "beats": [
                {"t0": 0.0, "t1": round(meta["duration_sec"], 2), "action": "TBD", "stillness": False, "carry": ""}
            ],
            "camera_and_depth": {
                "camera_move": "",
                "perspective_3d": args.tier != "2d",
                "depth_of_field": "",
                "parallax_layers": 1,
            },
            "look_and_texture": {
                "palette": [],
                "lighting_vignette": "",
                "surface_grain_or_shader": "",
                "motion_blur": False,
            },
            "motion_physics": {"primary_curve": "expoOut", "stagger_ms": 60, "overshoot": False},
            "split_into_blocks": {
                "l1_primitives": [],
                "l2_module": {
                    "key": module_key,
                    "name": "",
                    "voiceover_triggers": [],
                    "props_schema": {},
                    "phase_timing_sec": {},
                    "skins": ["pixel_dark", "newcut_editorial", "dark_launch"],
                },
            },
            "reuse_for_launch_video": True,
            "promotion_verdict": "pending",
            "sfx_notes": "",
            "extracted_principles": [],
        }
        breakdown_path.write_text(json.dumps(breakdown, indent=2, ensure_ascii=False), encoding="utf-8")

    replica_path = case_dir / "replica.html"
    if not replica_path.exists():
        replica_path.write_text(
            REPLICA_TEMPLATE.replace("__CASE_ID__", args.id).replace("__DURATION__", str(meta["duration_sec"])),
            encoding="utf-8",
        )

    print(f"Ingested {args.id} -> {case_dir}")
    print(f"  Resolution: {meta['width']}x{meta['height']} @ {meta['fps']}fps, {meta['duration_sec']}s")
    if crop_box:
        print(f"  Crop box: {crop_box}")
    print(f"  Stillness ratio: {profile['stillness_ratio'] * 100:.1f}%")
    print(f"  Contact sheet: {case_dir / 'contact_sheet.jpg'}")
    if dense_info:
        print(f"  Dense sheet: {case_dir / 'dense_sheet.jpg'} ({dense_info['grid']} @ {dense_info['fps']}fps)")


if __name__ == "__main__":
    main()
