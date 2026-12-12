"""
shared/vfx3d/core.py — Resolution- & video-agnostic 3D Portrait VFX core engine.

Capabilities:
  - ffprobe source video inspection (auto WxH, FPS, duration)
  - Sequential full-res RVM (MobileNetV3 ONNX) portrait matting with recurrent state
  - Automatic body-landmark detection from RVM alpha silhouette:
      * Head crown (cx, top_y, head_w) for hats/headwear
      * Shoulder line (cx, y_shoulder, shoulder_w) for 3D orbital effects
      * Hand gesture ROI tracking (hx, hy) for prop pop-open effects
  - Reusable 3D compositing, additive glow, particle sprites, & libx264 writer
"""
import os
import json
import math
import subprocess
import cv2
import numpy as np
import onnxruntime as ort
from PIL import Image, ImageDraw, ImageFilter
from scipy.ndimage import gaussian_filter1d


RVM_DEFAULT_URL = (
    "https://github.com/PeterL1n/RobustVideoMatting/releases/download/v1.0.0/"
    "rvm_mobilenetv3_fp32.onnx"
)


def clamp(x, lo=0.0, hi=1.0):
    return lo if x < lo else (hi if x > hi else x)


def smoothstep(edge0, edge1, x):
    t = clamp((x - edge0) / max(1e-6, edge1 - edge0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def ease_out_cubic(x):
    t = clamp(x)
    return 1.0 - (1.0 - t) ** 3


def ease_in_out_cubic(x):
    t = clamp(x)
    return 4.0 * t * t * t if t < 0.5 else 1.0 - ((-2.0 * t + 2.0) ** 3) / 2.0


def ease_out_back(x, overshoot=1.70158):
    t = clamp(x)
    c1 = overshoot
    c3 = c1 + 1.0
    return 1.0 + c3 * ((t - 1.0) ** 3) + c1 * ((t - 1.0) ** 2)


def probe_video(path):
    """Return (width, height, fps_float, duration_sec) from ffprobe."""
    cmd = [
        "ffprobe", "-v", "error", "-select_streams", "v:0",
        "-show_entries", "stream=width,height,r_frame_rate,duration",
        "-of", "json", path,
    ]
    info = json.loads(subprocess.check_output(cmd).decode("utf-8"))
    st = info["streams"][0]
    w, h = int(st["width"]), int(st["height"])
    num, den = st["r_frame_rate"].split("/")
    fps = float(num) / max(1.0, float(den))
    dur = float(st.get("duration", 0.0))
    return w, h, fps, dur


def resolve_rvm_model(explicit_path=None, skill_root=None):
    """Locate rvm_mobilenetv3_fp32.onnx across explicit arg, env var, skill models/, or common cache."""
    candidates = []
    if explicit_path:
        candidates.append(explicit_path)
    if os.environ.get("RVM_ONNX_PATH"):
        candidates.append(os.environ["RVM_ONNX_PATH"])
    if skill_root:
        candidates.append(os.path.join(skill_root, "models", "rvm_mobilenetv3_fp32.onnx"))
    candidates.extend([
        os.path.join(os.path.expanduser("~"), ".edit-skills", "models", "rvm_mobilenetv3_fp32.onnx"),
        r"D:\视频\12.06-短剧\work_motion_koubo\assets\rvm_mobilenetv3_fp32.onnx",
    ])
    for c in candidates:
        if c and os.path.isfile(c):
            return c
    raise FileNotFoundError(
        "rvm_mobilenetv3_fp32.onnx not found. Run install.ps1 / install.sh in the skill directory "
        f"or pass --rvm-model <path>. Official URL: {RVM_DEFAULT_URL}"
    )


def decode_segment(src_video, start_sec, n_frames, width, height, fps):
    """Decode exact n_frames RGB24 uint8 array starting at start_sec."""
    cmd = ["ffmpeg"]
    if start_sec > 0.001:
        cmd += ["-ss", f"{start_sec:.6f}"]
    cmd += [
        "-i", src_video,
        "-vf", f"fps={fps},scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height}",
        "-frames:v", str(n_frames),
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-loglevel", "error", "-"
    ]
    raw = subprocess.check_output(cmd)
    got = len(raw) // (width * height * 3)
    if got == 0:
        raise RuntimeError(f"Failed to decode frames from {src_video} at {start_sec}s")
    arr = np.frombuffer(raw[:got * width * height * 3], dtype=np.uint8).reshape((got, height, width, 3)).copy()
    if got < n_frames:
        # Pad with last frame if clip reached EOF slightly early
        pad = np.repeat(arr[-1:], n_frames - got, axis=0)
        arr = np.concatenate([arr, pad], axis=0)
    return arr


def run_rvm_matting(frames, rvm_model_path, dsr=0.25):
    """Run temporally consistent sequential RVM matting over (N, H, W, 3) frames."""
    n, h, w, _ = frames.shape
    sess = ort.InferenceSession(rvm_model_path, providers=["CPUExecutionProvider"])
    rec = [np.zeros((1, 1, 1, 1), dtype=np.float32)] * 4
    dsr_arr = np.array([dsr], dtype=np.float32)

    inp0 = frames[0].astype(np.float32).transpose(2, 0, 1)[None] / 255.0
    for _ in range(5):
        _, _, *rec = sess.run(None, {
            "src": inp0, "r1i": rec[0], "r2i": rec[1], "r3i": rec[2], "r4i": rec[3],
            "downsample_ratio": dsr_arr,
        })

    alphas = np.empty((n, h, w), dtype=np.uint8)
    for i in range(n):
        inp = frames[i].astype(np.float32).transpose(2, 0, 1)[None] / 255.0
        _, pha, *rec = sess.run(None, {
            "src": inp, "r1i": rec[0], "r2i": rec[1], "r3i": rec[2], "r4i": rec[3],
            "downsample_ratio": dsr_arr,
        })
        a = np.clip((pha[0, 0] - 0.10) / 0.80, 0.0, 1.0)
        alphas[i] = (a * 255.0).astype(np.uint8)
    return alphas


def detect_head_boxes(alphas):
    """Auto-detect smooth head crown (cx, top_y, width) across all frames from RVM alpha."""
    n, h, w = alphas.shape
    cx_arr = np.full(n, w * 0.5, dtype=np.float32)
    top_arr = np.full(n, h * 0.10, dtype=np.float32)
    w_arr = np.full(n, w * 0.40, dtype=np.float32)

    y_search = int(h * 0.50)
    band_lo_off = int(h * 0.04)
    band_hi_off = int(h * 0.22)
    for i in range(n):
        m = alphas[i] > 140
        ys, _ = np.where(m[:y_search, :])
        if len(ys) > 300:
            y_top = float(np.percentile(ys, 1.0))
            b0 = int(y_top + band_lo_off)
            b1 = min(y_search, int(y_top + band_hi_off))
            _, bxs = np.where(m[b0:b1, :])
            if len(bxs) > 150:
                xl, xr = float(np.percentile(bxs, 4.0)), float(np.percentile(bxs, 96.0))
                cx_arr[i] = 0.5 * (xl + xr)
                w_arr[i] = clamp(xr - xl, w * 0.22, w * 0.55)
            top_arr[i] = y_top

    return (
        gaussian_filter1d(cx_arr, sigma=2.5, mode="nearest"),
        gaussian_filter1d(top_arr, sigma=2.5, mode="nearest"),
        gaussian_filter1d(w_arr, sigma=3.0, mode="nearest"),
    )


def detect_shoulder_anchor(alphas):
    """Auto-detect portrait shoulder center (cx, y_shoulder, rx) from RVM silhouette."""
    n, h, w = alphas.shape
    mid = alphas[n // 2] > 140
    # Measure width per row to find neck->shoulder widening transition
    row_widths = np.zeros(h, dtype=np.float32)
    row_centers = np.full(h, w * 0.5, dtype=np.float32)
    for y in range(int(h * 0.08), int(h * 0.85)):
        xs = np.where(mid[y])[0]
        if len(xs) > 20:
            row_widths[y] = float(xs[-1] - xs[0])
            row_centers[y] = 0.5 * float(xs[0] + xs[-1])
    ys_fg = np.where(row_widths > w * 0.10)[0]
    if len(ys_fg) < 20:
        return w * 0.5, h * 0.585, w * 0.42
    y_top = int(ys_fg[0])
    # Shoulders sit roughly 45% of body height below crown (or where width exceeds 55% of max width)
    max_w = float(np.max(row_widths))
    cand = np.where((np.arange(h) > y_top + int(h * 0.28)) & (row_widths >= max_w * 0.68))[0]
    y_sh = float(cand[0]) if len(cand) else float(min(h * 0.65, y_top + h * 0.48))
    y_sh = clamp(y_sh, h * 0.42, h * 0.68)
    cx = float(np.median(row_centers[max(0, int(y_sh) - 40):min(h, int(y_sh) + 40)]))
    rx = clamp(max_w * 0.52, w * 0.34, w * 0.44)
    return cx, y_sh, rx


def start_ffmpeg_writer(out_path, width, height, fps):
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    cmd = [
        "ffmpeg", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
        "-s", f"{width}x{height}", "-r", str(fps), "-i", "-",
        "-c:v", "libx264", "-preset", "medium", "-crf", "17",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart",
        "-an", "-loglevel", "error", out_path,
    ]
    return subprocess.Popen(cmd, stdin=subprocess.PIPE)


def composite_rgba_onto_rgb(dst_rgb, src_rgba, x=0, y=0, alpha_scale=1.0):
    if alpha_scale <= 0.001:
        return
    dh, dw = dst_rgb.shape[:2]
    sh, sw = src_rgba.shape[:2]
    ix, iy = int(round(x)), int(round(y))
    x0, y0 = max(0, ix), max(0, iy)
    x1, y1 = min(dw, ix + sw), min(dh, iy + sh)
    if x0 >= x1 or y0 >= y1:
        return
    patch = src_rgba[y0 - iy:y1 - iy, x0 - ix:x1 - ix]
    a = patch[:, :, 3:4].astype(np.float32) * (alpha_scale / 255.0)
    fg = patch[:, :, :3].astype(np.float32)
    bg = dst_rgb[y0:y1, x0:x1].astype(np.float32)
    dst_rgb[y0:y1, x0:x1] = np.clip(fg * a + bg * (1.0 - a), 0, 255).astype(np.uint8)


def add_glow_onto_rgb(dst_rgb, glow_rgba, x=0, y=0, intensity=1.0):
    if intensity <= 0.001:
        return
    dh, dw = dst_rgb.shape[:2]
    gh, gw = glow_rgba.shape[:2]
    ix, iy = int(round(x)), int(round(y))
    x0, y0 = max(0, ix), max(0, iy)
    x1, y1 = min(dw, ix + gw), min(dh, iy + gh)
    if x0 >= x1 or y0 >= y1:
        return
    patch = glow_rgba[y0 - iy:y1 - iy, x0 - ix:x1 - ix]
    a = patch[:, :, 3:4].astype(np.float32) / 255.0
    src = patch[:, :, :3].astype(np.float32) * a * intensity
    bg = dst_rgb[y0:y1, x0:x1].astype(np.float32)
    dst_rgb[y0:y1, x0:x1] = np.clip(bg + src * (1.0 - bg / 310.0), 0, 255).astype(np.uint8)


def make_star_sprite(size=64, color=(255, 224, 128)):
    cx = cy = size / 2.0
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32)
    dx = np.abs(xx - cx) / (size * 0.45)
    dy = np.abs(yy - cy) / (size * 0.45)
    r = np.sqrt(dx * dx + dy * dy) + 1e-4
    ray = np.exp(-dy * 9.0) * np.exp(-dx * 2.2) + np.exp(-dx * 9.0) * np.exp(-dy * 2.2)
    core = np.exp(-r * r * 14.0)
    val = np.clip(ray + core * 1.3 + np.exp(-r * 3.8) * 0.45, 0.0, 1.0)
    arr = np.zeros((size, size, 4), dtype=np.uint8)
    cw = np.clip(core * 1.2, 0.0, 1.0)
    for c in range(3):
        arr[:, :, c] = np.clip(color[c] * (1.0 - cw) + 255.0 * cw, 0, 255).astype(np.uint8)
    arr[:, :, 3] = (val * 255.0).astype(np.uint8)
    return arr


def make_bokeh_sprite(size=36, color=(255, 255, 255), blur=1.6):
    im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    pad = int(size * 0.22)
    d.ellipse((pad, pad, size - pad, size - pad), fill=(color[0], color[1], color[2], 245))
    return np.array(im.filter(ImageFilter.GaussianBlur(blur)))


def make_radial_glow(size, rgb, power=2.2):
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32)
    c = (size - 1) / 2.0
    r = np.sqrt((xx - c) ** 2 + (yy - c) ** 2) / (size * 0.5)
    out = np.zeros((size, size, 4), dtype=np.uint8)
    out[:, :, 0], out[:, :, 1], out[:, :, 2] = rgb
    out[:, :, 3] = (np.clip(1.0 - r, 0.0, 1.0) ** power * 255.0).astype(np.uint8)
    return out


def save_qa_strip(qa_tiles, out_path):
    if not qa_tiles:
        return
    h0, w0 = qa_tiles[0][1].shape[:2]
    tw = 320
    th = int(round(tw * h0 / w0))
    sheet = Image.new("RGB", (tw * len(qa_tiles), th), (16, 18, 26))
    d = ImageDraw.Draw(sheet)
    for idx, (lbl, arr) in enumerate(qa_tiles):
        sheet.paste(Image.fromarray(arr).resize((tw, th), Image.BILINEAR), (idx * tw, 0))
        d.rectangle([idx * tw + 4, 4, idx * tw + 180, 28], fill=(0, 0, 0))
        d.text((idx * tw + 8, 8), lbl, fill=(255, 225, 110))
    sheet.save(out_path, quality=90)
