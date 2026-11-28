"""Check whether an export retained the approved spoken timeline."""

import argparse
import json
import math
from pathlib import Path
import subprocess


def probe(path):
    data = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries",
         "format=duration:stream=codec_type,duration", "-of", "json", str(path)],
        check=True, capture_output=True, text=True,
    )
    info = json.loads(data.stdout)
    total = float(info["format"]["duration"])
    if not math.isfinite(total) or total <= 0:
        raise ValueError(f"无效时长：{path}")
    durations = {"总时长": total}
    for stream in info.get("streams", []):
        label = {"video": "画面", "audio": "音轨"}.get(stream["codec_type"])
        if label is None or label in durations:
            continue
        value = stream.get("duration")
        durations[label] = total if value in (None, "N/A") else float(value)
    if "画面" not in durations or "音轨" not in durations:
        raise ValueError(f"文件必须有画面和口播音轨：{path}")
    return durations


def check(source, output, expected=None, fps=30):
    if not math.isfinite(fps) or fps <= 0:
        raise ValueError("fps 必须大于零")
    if expected is not None and (not math.isfinite(expected) or expected <= 0):
        raise ValueError("已获授权的目标时长必须大于零")
    original = probe(source)
    rendered = probe(output)
    tolerance = 1 / fps
    differences = []
    for label, actual in rendered.items():
        target = original[label] if expected is None else expected
        if not math.isfinite(actual) or abs(actual - target) > tolerance + 1e-6:
            differences.append(f"{label} {actual:.3f}s，预期 {target:.3f}s")
    if differences:
        raise ValueError("时长校验未通过：" + "；".join(differences))
    return original, rendered


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="原始口播文件")
    parser.add_argument("output", type=Path, help="待查口播底片或封装后成片")
    parser.add_argument("--approved-duration", type=float, help="已获授权的剪句或变速目标时长（秒）")
    parser.add_argument("--fps", type=float, default=30, help="成片帧率，用于计算一帧的容差")
    args = parser.parse_args()
    try:
        original, rendered = check(args.source, args.output, args.approved_duration, args.fps)
    except (OSError, subprocess.CalledProcessError, KeyError, ValueError) as error:
        parser.exit(1, f"{error}\n")
    for label, actual in rendered.items():
        target = original[label] if args.approved_duration is None else args.approved_duration
        print(f"{label}：预期 {target:.3f}s，实际 {actual:.3f}s")


if __name__ == "__main__":
    main()

