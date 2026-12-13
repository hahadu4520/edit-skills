#!/usr/bin/env python3
"""
shared/motion/assemble.py
L3 增量总装与唯一真源 SRT 字幕烧录引擎：
  - 按 shots/N*.json 严格整数帧归一化 (round(t1*fps) - round(t0*fps))，零累计漂移
  - 封装原片连续未剪断原声（支持插入无声扩展镜时自动转 PCM WAV 无损拼接，杜绝 Non-monotonic DTS）
  - 统一在 L3 用 2x 超采样 Pillow 预渲染得意黑(SmileySans-Oblique) + Inter 单块透明圆角胶囊字幕轨并叠加，
    彻底根治 libass BorderStyle=4 双层黑框叠压与字体回退问题
"""
import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter, ImageFont

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_FONTS_DIR = REPO_ROOT / "plugins" / "motion-koubo-edit" / "skills" / "motion-koubo-edit" / "fonts"


def _srt_to_sec(ts: str) -> float:
    h, m, rest = ts.strip().split(":")
    s, ms = rest.replace(".", ",").split(",")
    return int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000.0


def _parse_srt(srt_path: Path, fps: int, shift_after: float = None, shift_sec: float = 0.0):
    raw = srt_path.read_text(encoding="utf-8-sig")
    cues = []
    for bl in re.split(r"\n\s*\n", raw.strip()):
        lines = [l.strip() for l in bl.strip().splitlines() if l.strip()]
        if len(lines) >= 3 and "-->" in lines[1]:
            t0, t1 = [_srt_to_sec(x) for x in lines[1].split("-->")]
            if shift_after is not None and shift_sec > 0:
                if t0 >= shift_after - 0.15:
                    t0 += shift_sec
                    t1 += shift_sec
                elif t1 > shift_after:
                    t1 = shift_after
            zh = lines[2]
            en = lines[3] if len(lines) >= 4 else ""
            cues.append((int(round(t0 * fps)), int(round(t1 * fps)), zh, en))
    return cues


def _render_pill_strip(w: int, strip_h: int, zh: str, en: str, f_zh, f_en) -> bytes:
    """2x supersampled rounded translucent dark-slate pill with SmileySans ZH + Inter EN (zero outline blobs)."""
    S = 2
    cw, ch = w * S, strip_h * S
    im = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    sh = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    d, sd = ImageDraw.Draw(im), ImageDraw.Draw(sh)

    zb = d.textbbox((0, 0), zh, font=f_zh)
    zw, zh_h = zb[2] - zb[0], zb[3] - zb[1]
    if en:
        eb = d.textbbox((0, 0), en, font=f_en)
        ew, eh_h = eb[2] - eb[0], eb[3] - eb[1]
    else:
        ew, eh_h = 0, 0

    pad_x, pad_top, pad_bot = 38 * S, 18 * S, 18 * S
    gap = 12 * S if en else 0
    pw = min(cw - 64 * S, max(zw, ew) + pad_x * 2)
    ph = pad_top + zh_h + gap + eh_h + pad_bot
    px0, py0 = (cw - pw) // 2, ch - 44 * S - ph
    rad = 22 * S

    sd.rounded_rectangle([px0, py0 + 8 * S, px0 + pw, py0 + ph + 8 * S], radius=rad, fill=(10, 12, 18, 110))
    sh = sh.filter(ImageFilter.GaussianBlur(10 * S))
    d.rounded_rectangle([px0, py0, px0 + pw, py0 + ph], radius=rad, fill=(22, 26, 36, 214), outline=(255, 255, 255, 42), width=S)
    d.text(((cw - zw) // 2 - zb[0], py0 + pad_top - zb[1]), zh, font=f_zh, fill=(255, 255, 255, 255))
    if en:
        d.text(((cw - ew) // 2 - eb[0], py0 + pad_top + zh_h + gap - eb[1]), en, font=f_en, fill=(224, 229, 238, 255))
    return Image.alpha_composite(sh, im).resize((w, strip_h), Image.LANCZOS).tobytes()


def _build_wav_audio(src_media: Path, work_dir: Path, split_sec: float = None, silence_sec: float = 0.0) -> Path:
    """Extract clean 44.1kHz stereo PCM WAV (optionally inserting lossless silence for extension shots)."""
    wav_out = work_dir / ".cache" / "_audio_master.wav"
    if split_sec is None or silence_sec <= 0:
        subprocess.run([
            "ffmpeg", "-y", "-v", "error", "-i", str(src_media),
            "-vn", "-ar", "44100", "-ac", "2", "-c:a", "pcm_s16le", str(wav_out)
        ], check=True)
        return wav_out

    a1, a2, a3 = work_dir / ".cache" / "_a1.wav", work_dir / ".cache" / "_a2.wav", work_dir / ".cache" / "_a3.wav"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(src_media), "-t", f"{split_sec:.4f}", "-vn", "-ar", "44100", "-ac", "2", str(a1)], check=True)
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-t", f"{silence_sec:.4f}", str(a2)], check=True)
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", f"{split_sec:.4f}", "-i", str(src_media), "-vn", "-ar", "44100", "-ac", "2", str(a3)], check=True)
    alist = work_dir / ".cache" / "_a_concat.txt"
    alist.write_text("\n".join(f"file '{p.resolve().as_posix()}'" for p in (a1, a2, a3)) + "\n", encoding="utf-8")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(alist), "-c:a", "pcm_s16le", str(wav_out)], check=True)
    return wav_out


def assemble(project_path: Path, out_mp4: Path, burn_srt: bool = True, fonts_dir: Path = DEFAULT_FONTS_DIR) -> None:
    project = json.loads(project_path.read_text(encoding="utf-8"))
    work_dir = project_path.parent
    canvas = project.get("canvas", {"width": 1080, "height": 1440, "fps": 30})
    w, h, fps = int(canvas["width"]), int(canvas["height"]), int(canvas["fps"])
    src_media = Path(project["source_video"])
    srt_path = Path(project["subtitle_srt"]) if project.get("subtitle_srt") else None
    ext = project.get("audio_extension", {})
    split_sec = ext.get("insert_at_sec")
    silence_sec = float(ext.get("silence_sec", 0.0))

    norm_dir = work_dir / ".cache" / "norm_clips"
    norm_dir.mkdir(parents=True, exist_ok=True)
    concat_lines, total_frames = [], 0

    for idx, sid in enumerate(project["shot_order"]):
        shot = json.loads((work_dir / "shots" / f"{sid}.json").read_text(encoding="utf-8"))
        clip = work_dir / "renders" / f"{sid}.mp4"
        if not clip.exists():
            sys.exit(f"Missing rendered shot video: {clip}")
        n_frames = max(1, round(float(shot["t1"]) * fps) - round(float(shot["t0"]) * fps))
        total_frames += n_frames
        norm_p = norm_dir / f"{idx:03d}_{sid}.mp4"
        vf = f"scale={w}:{h}:flags=lanczos,fps={fps},tpad=stop_mode=clone:stop_duration=0.25,trim=start_frame=0:end_frame={n_frames},setpts=PTS-STARTPTS,format=yuv420p"
        subprocess.run([
            "ffmpeg", "-y", "-v", "error", "-i", str(clip), "-an", "-vf", vf,
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "16",
            "-video_track_timescale", str(fps * 1000), str(norm_p)
        ], check=True)
        concat_lines.append(f"file '{norm_p.resolve().as_posix()}'")

    concat_txt = work_dir / ".cache" / "concat.txt"
    concat_txt.write_text("\n".join(concat_lines) + "\n", encoding="utf-8")
    tmp_vid = work_dir / ".cache" / "_concat_video_only.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(concat_txt), "-c:v", "copy", str(tmp_vid)], check=True)

    wav_audio = _build_wav_audio(src_media, work_dir, split_sec=split_sec, silence_sec=silence_sec)
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    target_dur = total_frames / float(fps)

    if burn_srt and srt_path and srt_path.exists():
        strip_h = 220
        f_zh = ImageFont.truetype(str(fonts_dir / "SmileySans-Oblique.ttf"), 46 * 2)
        f_en = ImageFont.truetype(str(fonts_dir / "Inter-SemiBold.otf"), 24 * 2)
        cues = _parse_srt(srt_path, fps, shift_after=split_sec, shift_sec=silence_sec)
        empty_b = bytes(w * strip_h * 4)
        frame_map = [empty_b] * total_frames
        for f0, f1, zh, en in cues:
            pill = _render_pill_strip(w, strip_h, zh, en, f_zh, f_en)
            for f in range(max(0, f0), min(total_frames, f1)):
                frame_map[f] = pill

        cmd = [
            "ffmpeg", "-y", "-v", "error",
            "-i", str(tmp_vid),
            "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{w}x{strip_h}", "-r", str(fps), "-i", "pipe:0",
            "-i", str(wav_audio),
            "-filter_complex", f"[0:v][1:v]overlay=0:{h - strip_h}:format=auto:shortest=1[v]",
            "-map", "[v]", "-map", "2:a:0",
            "-c:v", "libx264", "-preset", "medium", "-crf", "17", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", str(out_mp4)
        ]
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        for b in frame_map:
            proc.stdin.write(b)
        proc.stdin.close()
        if proc.wait() != 0:
            sys.exit("ffmpeg pill-subtitle assembly failed")
    else:
        subprocess.run([
            "ffmpeg", "-y", "-v", "error", "-i", str(tmp_vid), "-i", str(wav_audio),
            "-map", "0:v:0", "-map", "1:a:0", "-t", f"{target_dur:.3f}",
            "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(out_mp4)
        ], check=True)
    print(f"Assembled {len(project['shot_order'])} shots ({total_frames} frames, {target_dur:.3f}s) -> {out_mp4}")


def main() -> None:
    parser = argparse.ArgumentParser(description="L3 per-shot incremental assembler with 2x Pillow SmileySans pill subtitles")
    parser.add_argument("--project", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--no-srt", action="store_true", help="Skip SRT burn-in")
    parser.add_argument("--fonts-dir", type=Path, default=DEFAULT_FONTS_DIR)
    args = parser.parse_args()
    assemble(args.project, args.out, burn_srt=not args.no_srt, fonts_dir=args.fonts_dir)


if __name__ == "__main__":
    main()
