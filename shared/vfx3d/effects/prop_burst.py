"""prop_burst: Hand-tracked 3D prop elastic pop-open + golden stardust burst."""
import math
import cv2
import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter1d

from ..core import (
    clamp, smoothstep, ease_out_cubic, ease_out_back,
    start_ffmpeg_writer, composite_rgba_onto_rgb, add_glow_onto_rgb,
    make_star_sprite, make_bokeh_sprite, make_radial_glow, save_qa_strip,
)


def _track_hand_roi(frames, side="right"):
    """Track moving hand skin pixels in lower-right (or lower-left) ROI, normalized to any WxH."""
    n, h, w, _ = frames.shape
    f0 = frames[0].astype(np.float32)
    x0 = int(w * (0.56 if side == "right" else 0.04))
    x1 = int(w * (0.96 if side == "right" else 0.44))
    y0, y1 = int(h * 0.54), int(h * 0.94)

    def_x = w * (0.76 if side == "right" else 0.24)
    def_y = h * 0.72
    rx = np.full(n, def_x, dtype=np.float32)
    ry = np.full(n, def_y, dtype=np.float32)
    valid = np.zeros(n, dtype=bool)
    min_px = int((x1 - x0) * (y1 - y0) * 0.045)

    for i in range(n):
        roi = frames[i, y0:y1, x0:x1]
        ycrcb = cv2.cvtColor(roi, cv2.COLOR_RGB2YCrCb)
        skin = (
            (ycrcb[:, :, 1] >= 138) & (ycrcb[:, :, 1] <= 180) &
            (ycrcb[:, :, 2] >= 92) & (ycrcb[:, :, 2] <= 134) &
            (ycrcb[:, :, 0] > 75)
        )
        diff = np.mean(np.abs(roi.astype(np.float32) - f0[y0:y1, x0:x1]), axis=2) > 16.0
        m = skin & diff
        if i >= int(n * 0.15) and int(m.sum()) > min_px:
            yy, xx = np.where(m)
            rx[i] = float(np.median(xx)) + x0
            ry[i] = float(np.percentile(yy, 35)) + y0
            valid[i] = True

    idx_ok = np.where(valid)[0]
    if len(idx_ok) > 0:
        idx = np.arange(n)
        rx = np.interp(idx, idx_ok, rx[idx_ok])
        ry = np.interp(idx, idx_ok, ry[idx_ok])
    rx = np.clip(gaussian_filter1d(rx, sigma=3.5, mode="nearest"), w * (0.68 if side == "right" else 0.18), w * (0.82 if side == "right" else 0.32))
    ry = np.clip(gaussian_filter1d(ry, sigma=3.5, mode="nearest"), h * 0.66, h * 0.76)
    return np.stack([rx, ry], axis=1)


def _transform_rgba(arr, sx, sy, rot_deg):
    h, w = arr.shape[:2]
    im = Image.fromarray(arr, "RGBA").resize((max(4, int(round(w * sx))), max(4, int(round(h * sy)))), Image.LANCZOS)
    if abs(rot_deg) > 0.05:
        im = im.rotate(rot_deg, resample=Image.BICUBIC, expand=True)
    return np.array(im)


def render_prop_burst(frames, alphas, fps, theme_cfg, theme_dir, out_mp4, qa_path=None, options=None):
    options = options or {}
    n, h, w, _ = frames.shape
    dur = n / float(fps)
    sub_safe_y = h * 0.855  # strictly above 14% bottom subtitle zone

    prop_file = theme_cfg["effects"]["prop_burst"]["prop_rgba"]
    prop_rgba = np.array(Image.open(f"{theme_dir}/{prop_file}").convert("RGBA"))
    accent_rgb = tuple(theme_cfg.get("accent_rgb", [255, 210, 110]))

    side = options.get("side", "right")
    hands = _track_hand_roi(frames, side=side)

    # Target prop width ~38% of frame width
    prop_scale = (w * 0.385) / float(prop_rgba.shape[1])
    t_gather = dur * 0.20
    t_pop = float(options.get("trigger_sec", dur * 0.35))
    t_burst = t_pop + 0.22

    glow_bg = make_radial_glow(int(w * 0.88), accent_rgb, power=2.0)
    glow_burst = make_radial_glow(int(w * 0.62), (255, 228, 130), power=2.4)
    star_gold = make_star_sprite(64, (255, 224, 128))
    star_white = make_star_sprite(56, (255, 250, 235))
    bokeh_gold = make_bokeh_sprite(32, (255, 224, 130), blur=1.6)
    bokeh_white = make_bokeh_sprite(32, (255, 255, 255), blur=1.6)

    rng = np.random.default_rng(101)
    ambient = [
        (float(rng.uniform(w * 0.03, w * 0.97)), float(rng.uniform(0, sub_safe_y)),
         float(rng.uniform(-14, 14)), float(rng.uniform(22, 60)),
         int(rng.integers(12, 28)), bool(rng.random() < 0.45),
         bool(rng.random() < 0.5), float(rng.uniform(0, 6.28)))
        for _ in range(58)
    ]
    burst = [
        (float(rng.uniform(-2.85, -0.30)), float(rng.uniform(w * 0.18, w * 0.56)),
         float(rng.uniform(1.5, 2.8)), float(rng.uniform(-60, 55)),
         float(rng.uniform(-50, 50)), float(rng.uniform(0.0, 0.24)),
         float(rng.uniform(0.80, 1.50)), int(rng.integers(18, 46)),
         bool(k % 2 == 0), float(rng.uniform(0, 6.28)))
        for k in range(86)
    ]

    enc = start_ffmpeg_writer(out_mp4, w, h, fps)
    qa_idx = set(np.linspace(0, n - 1, 6, dtype=int).tolist())
    qa_tiles = []

    for i in range(n):
        t = i / float(fps)
        src = frames[i]
        af = alphas[i].astype(np.float32)[..., None] / 255.0
        hx, hy = float(hands[i, 0]), float(hands[i, 1])
        ax = hx - w * 0.03
        ay = min(sub_safe_y - prop_rgba.shape[0] * prop_scale * 0.52, hy - h * 0.10)

        # 1) Background warm glow + back ambient particles
        bg = src.copy()
        add_glow_onto_rgb(bg, glow_bg, ax - glow_bg.shape[1] / 2, ay - glow_bg.shape[0] / 2,
                          intensity=0.22 + 0.34 * smoothstep(t_pop, t_burst + 0.25, t))
        for px0, py0, vx, vy, sz, is_g, behind, ph in ambient:
            if not behind:
                continue
            py = (py0 + vy * t) % sub_safe_y
            px = (px0 + vx * t + 14.0 * math.sin(t * 2.1 + ph)) % w
            spr = cv2.resize(bokeh_gold if is_g else bokeh_white, (sz, sz), interpolation=cv2.INTER_AREA)
            composite_rgba_onto_rgb(bg, spr, px - sz / 2, py - sz / 2, alpha_scale=0.72)

        # 2) RVM foreground speaker
        comp = np.clip(src.astype(np.float32) * af + bg.astype(np.float32) * (1.0 - af), 0, 255).astype(np.uint8)

        # 3) Gathering vortex before pop
        if t_gather <= t <= t_burst + 0.25:
            gp = smoothstep(t_gather, t_pop + 0.05, t)
            gf = 1.0 - smoothstep(t_pop + 0.10, t_burst + 0.25, t)
            for k in range(16):
                a0 = k * (2.0 * math.pi / 16.0) + t * 7.5
                rad = (1.0 - gp) * (w * 0.17) + 16.0
                mx, my = hx + rad * math.cos(a0), hy - h * 0.04 + rad * math.sin(a0) * 0.68
                sz = int(14 + 14 * gp)
                st = cv2.resize(star_gold, (sz, sz), interpolation=cv2.INTER_AREA)
                add_glow_onto_rgb(comp, st, mx - sz / 2, my - sz / 2, intensity=0.85 * gp * gf)

        # 4) Elastic 3D prop pop + floating bob + golden burst particles
        if t >= t_pop:
            up = clamp((t - t_pop) / 0.38)
            ps = ease_out_back(up, overshoot=1.9)
            sq = math.exp(-up * 6.0) * math.sin(up * 14.0) * 0.12
            sx_b = prop_scale * max(0.05, ps * (1.0 + sq))
            sy_b = prop_scale * max(0.05, ps * (1.0 - sq))
            rot = -7.0 + (1.0 - ease_out_cubic(up)) * -15.0 + 1.4 * math.sin((t - t_pop) * 2.5)
            bob = 7.0 * math.sin((t - t_pop) * 3.4) * smoothstep(t_pop + 0.25, t_pop + 0.55, t)

            spr = _transform_rgba(prop_rgba, sx_b, sy_b, rot)
            composite_rgba_onto_rgb(comp, spr, ax - spr.shape[1] / 2, ay + bob - spr.shape[0] / 2, alpha_scale=clamp(up * 2.5))

            if t >= t_burst:
                dt = t - t_burst
                flash = math.exp(-dt * 4.5) * 1.1 + 0.32 * (0.85 + 0.15 * math.sin(dt * 7.0))
                add_glow_onto_rgb(comp, glow_burst, ax - glow_burst.shape[1] / 2, ay + bob - glow_burst.shape[0] / 2, intensity=flash)
                for ang, spd, drg, grav, swl, dly, life, sz0, is_st, ph in burst:
                    pt = dt - dly
                    if pt < 0:
                        continue
                    ct = pt % life
                    u = ct / life
                    dist = spd * (1.0 - math.exp(-drg * ct)) / drg
                    px = ax + dist * math.cos(ang) + swl * math.sin(u * 4.5 + ph)
                    py = ay + bob + dist * math.sin(ang) + 0.5 * grav * (ct ** 2)
                    if py > sub_safe_y:
                        continue
                    fd = smoothstep(0.0, 0.12, u) * (1.0 - smoothstep(0.55, 1.0, u))
                    tw = 0.65 + 0.35 * math.sin(t * 14.0 + ph)
                    sz = max(6, int(sz0 * (1.0 - 0.35 * u)))
                    st_img = cv2.resize(star_gold if is_st else bokeh_gold, (sz, sz), interpolation=cv2.INTER_AREA)
                    if is_st:
                        composite_rgba_onto_rgb(comp, st_img, px - sz / 2, py - sz / 2, alpha_scale=fd * tw * 0.90)
                    add_glow_onto_rgb(comp, st_img, px - sz / 2, py - sz / 2, intensity=fd * tw * 0.95)

        # 5) Foreground ambient sparkles
        for px0, py0, vx, vy, sz, is_g, behind, ph in ambient:
            if behind:
                continue
            py = (py0 + vy * 1.25 * t) % sub_safe_y
            px = (px0 + vx * 1.25 * t + 16.0 * math.sin(t * 2.5 + ph)) % w
            spr = cv2.resize(bokeh_gold if is_g else bokeh_white, (sz, sz), interpolation=cv2.INTER_AREA)
            composite_rgba_onto_rgb(comp, spr, px - sz / 2, py - sz / 2, alpha_scale=0.78)

        enc.stdin.write(comp.tobytes())
        if i in qa_idx:
            qa_tiles.append((f"burst f={i} ({t:.2f}s)", comp.copy()))

    enc.stdin.close()
    if enc.wait() != 0:
        raise RuntimeError(f"ffmpeg failed for {out_mp4}")
    if qa_path:
        save_qa_strip(qa_tiles, qa_path)
