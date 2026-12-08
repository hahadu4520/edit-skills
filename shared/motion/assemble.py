#!/usr/bin/env python3
"""
shared/motion/assemble.py
L3 增量总装与唯一真源 SRT 字幕烧录引擎：
  - 按 shots/N*.json 严格整数帧归一化 (round(t1*fps) - round(t0*fps))，零累计漂移
  - 封装原片连续未剪断原声，零切口爆音
  - 统一在 L3 从 .srt 精确时间戳烧录字幕，彻底解耦 L2 积木与字幕（改错字零重渲）
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path


def assemble(project_path: Path, out_mp4: Path, burn_srt: bool = True) -> None:
    project = json.loads(project_path.read_text(encoding="utf-8"))
    work_dir = project_path.parent
    canvas = project.get("canvas", {"width": 1080, "height": 1440, "fps": 30})
    w, h, fps = int(canvas["width"]), int(canvas["height"]), int(canvas["fps"])
    src_media = project["source_video"]
    srt_path = project.get("subtitle_srt", "")

    norm_dir = work_dir / ".cache" / "norm_clips"
    norm_dir.mkdir(parents=True, exist_ok=True)
    concat_lines = []
    total_frames = 0

    for idx, sid in enumerate(project["shot_order"]):
        shot = json.loads((work_dir / "shots" / f"{sid}.json").read_text(encoding="utf-8"))
        clip = work_dir / "renders" / f"{sid}.mp4"
        if not clip.exists():
            sys.exit(f"Missing rendered shot video: {clip} (run render_shot.py --shot {sid} --mode video)")

        f0 = round(float(shot["t0"]) * fps)
        f1 = round(float(shot["t1"]) * fps)
        n_frames = max(1, f1 - f0)
        total_frames += n_frames

        norm_p = norm_dir / f"{idx:03d}_{sid}.mp4"
        vf = (
            f"scale={w}:{h}:flags=lanczos,fps={fps},"
            f"tpad=stop_mode=clone:stop_duration=0.25,"
            f"trim=start_frame=0:end_frame={n_frames},setpts=PTS-STARTPTS,format=yuv420p"
        )
        subprocess.run([
            "ffmpeg", "-y", "-v", "error", "-i", str(clip),
            "-an", "-vf", vf,
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "16",
            "-video_track_timescale", str(fps * 1000),
            str(norm_p),
        ], check=True)
        concat_lines.append(f"file '{norm_p.resolve().as_posix()}'")

    concat_txt = work_dir / ".cache" / "concat.txt"
    concat_txt.write_text("\n".join(concat_lines) + "\n", encoding="utf-8")

    tmp_vid = work_dir / ".cache" / "_concat_video_only.mp4"
    subprocess.run([
        "ffmpeg", "-y", "-v", "error",
        "-f", "concat", "-safe", "0", "-i", str(concat_txt),
        "-c:v", "copy", str(tmp_vid),
    ], check=True)

    target_dur = total_frames / float(fps)
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    vf_final = []
    if burn_srt and srt_path and Path(srt_path).exists():
        esc = Path(srt_path).resolve().as_posix().replace(":", r"\:")
        style = (
            "FontName=Smiley Sans,FontSize=17,PrimaryColour=&H00FFFFFF,"
            "BackColour=&HD62A170F,BorderStyle=4,Outline=0,Shadow=0,MarginV=24"
        )
        vf_final = ["-vf", f"subtitles='{esc}':force_style='{style}'"]

    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-i", str(tmp_vid), "-i", str(src_media),
            "-map", "0:v:0", "-map", "1:a:0",
            "-t", f"{target_dur:.3f}",
        ]
        + vf_final
        + [
            "-c:v", "libx264", "-preset", "medium", "-crf", "17", "-pix_fmt", "yuv420p",
            "-movflags", "+faststart",
            "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-ac", "2",
            str(out_mp4),
        ],
        check=True,
    )
    print(f"Assembled {len(project['shot_order'])} shots ({total_frames} frames, {target_dur:.3f}s) -> {out_mp4}")


def main() -> None:
    parser = argparse.ArgumentParser(description="L3 per-shot incremental assembler with unified SRT subtitle burn-in")
    parser.add_argument("--project", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--no-srt", action="store_true", help="Skip SRT burn-in")
    args = parser.parse_args()
    assemble(args.project, args.out, burn_srt=not args.no_srt)


if __name__ == "__main__":
    main()
