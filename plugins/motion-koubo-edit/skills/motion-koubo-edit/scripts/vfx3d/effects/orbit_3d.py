"""orbit_3d: RVM portrait middle layer + 4 3D sprites orbiting at auto-detected shoulder height."""
import math
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from ..core import (
    clamp, smoothstep, ease_out_cubic, ease_out_back,
    detect_shoulder_anchor, start_ffmpeg_writer,
    composite_rgba_onto_rgb, add_glow_onto_rgb,
    make_star_sprite, make_bokeh_sprite, make_radial_glow, save_qa_strip,
)


def _project_orbit(phi, cx, cy, rx, rz, d_cam, sin_tilt=0.25):
    x3 = rx * math.sin(phi)
    z3 = rz * math.cos(phi)
    persp = d_cam / (d_cam - z3)
    return cx + x3 * persp, cy + (z3 * sin_tilt) * persp, z3, persp


def _draw_ribbon(dst_rgb, t, is_front, appear, cx, cy, rx, rz, d_cam):
    if appear <= 0.01:
        return
    h, w = dst_rgb.shape[:2]
    ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    gl = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    do, dg = ImageDraw.Draw(ov), ImageDraw.Draw(gl)
    prev = None
    for s in range(121):
        phi = (s / 120.0) * 2.0 * math.pi
        sx, sy, z3, p = _project_orbit(phi, cx, cy, rx, rz, d_cam)
        if (z3 > 0.0) == is_front and prev is not None:
            pulse = 0.72 + 0.28 * math.sin(phi * 3.0 - t * 6.5)
            ab = (230 if is_front else 145) * appear * pulse
            wc = max(3, int(round((9.0 if is_front else 5.5) * p * (w / 1080.0))))
            wh = max(7, int(round((26.0 if is_front else 15.0) * p * (w / 1080.0))))
            do.line([prev, (sx, sy)], fill=(255, 214, 92, int(ab)), width=wc)
            dg.line([prev, (sx, sy)], fill=(238, 162, 42, int(ab * 0.62)), width=wh)
        prev = (sx, sy) if ((z3 > 0.0) == is_front) else None
    gl = gl.filter(ImageFilter.GaussianBlur(7.0 if is_front else 5.0))
    ov = ov.filter(ImageFilter.GaussianBlur(1.0 if is_front else 2.2))
    composite_rgba_onto_rgb(dst_rgb, np.array(gl), 0, 0, alpha_scale=0.80 if is_front else 0.62)
    add_glow_onto_rgb(dst_rgb, np.array(gl), 0, 0, intensity=0.60 if is_front else 0.42)
    composite_rgba_onto_rgb(dst_rgb, np.array(ov), 0, 0, alpha_scale=1.0)


def render_orbit_3d(frames, alphas, fps, theme_cfg, theme_dir, out_mp4, qa_path=None, options=None):
    options = options or {}
    n, h, w, _ = frames.shape
    dur = n / float(fps)
    sub_safe_y = h * 0.855

    spr_file = theme_cfg["effects"]["orbit_3d"]["orbit_sprite_rgba"]
    spr_r = np.array(Image.open(f"{theme_dir}/{spr_file}").convert("RGBA"))
    spr_l = np.ascontiguousarray(spr_r[:, ::-1, :])
    spr_l_blur = np.array(Image.fromarray(spr_l, "RGBA").filter(ImageFilter.GaussianBlur(1.2)))
    sh0, sw0 = spr_r.shape[:2]

    # Auto-detect speaker shoulder line (or use explicit override)
    auto_cx, auto_cy, auto_rx = detect_shoulder_anchor(alphas)
    cx = float(options.get("orbit_cx", auto_cx))
    cy = float(options.get("orbit_cy", auto_cy))
    rx = float(options.get("orbit_rx", max(auto_rx, w * 0.415)))
    rz = rx * 0.96
    d_cam = w * 1.25
    count = int(options.get("count", 4))
    turns = float(options.get("turns", 1.12))
    omega = (2.0 * math.pi * turns) / max(0.5, dur)
    base_scale = (w * 0.215) / float(sw0)

    bg_glow = make_radial_glow(int(w * 0.85), (255, 198, 95), power=2.1)
    star_gold = make_star_sprite(56, (255, 202, 68))
    star_white = make_star_sprite(48, (255, 240, 178))
    bokeh_gold = make_bokeh_sprite(32, (255, 196, 62), blur=1.4)
    bokeh_white = make_bokeh_sprite(32, (255, 255, 255), blur=1.5)

    rng = np.random.default_rng(2026)
    trail_cfg = [
        (float(rng.uniform(0.06, 0.70)), float(rng.uniform(-22, 22)),
         float(rng.uniform(-16, 16)), int(rng.integers(14, 32)),
         bool(k % 2 == 0), float(rng.uniform(0, 6.28)))
        for k in range(16)
    ]
    snow = [
        (float(rng.uniform(w * 0.03, w * 0.97)), float(rng.uniform(0, sub_safe_y)),
         float(rng.uniform(-15, 15)), float(rng.uniform(24, 58)),
         int(rng.integers(10, 22)), bool(rng.random() < 0.42),
         bool(rng.random() < 0.55), float(rng.uniform(0, 6.28)))
        for _ in range(42)
    ]

    enc = start_ffmpeg_writer(out_mp4, w, h, fps)
    qa_idx = set(np.linspace(0, n - 1, 6, dtype=int).tolist())
    qa_tiles = []

    for i in range(n):
        t = i / float(fps)
        src = frames[i]
        af = alphas[i].astype(np.float32)[..., None] / 255.0
        r_prog = ease_out_cubic(t / 0.42)

        back_objs, front_objs, back_dust, front_dust = [], [], [], []
        for idx in range(count):
            et = (t - idx * 0.045) / 0.42
            if et <= 0.0:
                continue
            sc_e = ease_out_back(et, overshoot=1.65)
            phi = math.radians(24.0) + idx * (2.0 * math.pi / count) + omega * t
            sx, sy, z3, p = _project_orbit(phi, cx, cy, rx, rz, d_cam)
            gallop = -16.0 * (w / 1080.0) * abs(math.sin(t * 7.4 + idx * 1.45)) * p
            pitch = 7.5 * math.cos(t * 7.4 + idx * 1.45)
            cp = math.cos(phi)
            facing_r = (cp >= 0.0)
            foreshorten = 0.28 + 0.72 * smoothstep(0.0, 0.16, abs(cp))
            sc = base_scale * p * sc_e
            item = (z3, sx, sy + gallop, sw0 * sc * foreshorten, sh0 * sc, pitch, facing_r)
            (back_objs if z3 <= 0.0 else front_objs).append(item)

            for dp, jx, jy, sz, is_st, ph in trail_cfg:
                tx, ty, tz, tp = _project_orbit(phi - dp, cx, cy, rx, rz, d_cam)
                inten = (1.0 - dp / 0.75) * clamp(et * 1.5) * (0.60 + 0.40 * math.sin(t * 12.0 + ph))
                d_it = (tz, tx + jx * tp, ty + jy * tp - 10.0 * dp, max(8, int(sz * tp)), inten, is_st)
                (back_dust if tz <= 0.0 else front_dust).append(d_it)

        back_objs.sort(key=lambda x: x[0])
        front_objs.sort(key=lambda x: x[0])

        bg = src.copy()
        add_glow_onto_rgb(bg, bg_glow, cx - bg_glow.shape[1] / 2, cy - bg_glow.shape[0] / 2, intensity=0.35 * r_prog)
        _draw_ribbon(bg, t, False, r_prog, cx, cy, rx, rz, d_cam)
        for _, px, py, sz, inten, is_st in back_dust:
            st = cv2.resize(star_gold if is_st else bokeh_gold, (sz, sz), interpolation=cv2.INTER_AREA)
            add_glow_onto_rgb(bg, st, px - sz / 2, py - sz / 2, intensity=inten * 0.65)
        for z3, sx, dy, wp, hp, pitch, fr in back_objs:
            dt = smoothstep(0.0, -rz, z3)
            arr = spr_r if fr else (spr_l_blur if dt > 0.35 else spr_l)
            im = Image.fromarray(arr, "RGBA").resize((max(6, int(wp)), max(6, int(hp))), Image.LANCZOS)
            im = im.rotate(pitch if fr else -pitch, resample=Image.BICUBIC, expand=True)
            out_a = np.array(im)
            out_a[:, :, :3] = np.clip(out_a[:, :, :3].astype(np.float32) * (1.0 - 0.14 * dt), 0, 255).astype(np.uint8)
            composite_rgba_onto_rgb(bg, out_a, sx - out_a.shape[1] / 2, dy - out_a.shape[0] / 2, alpha_scale=0.95)

        comp = np.clip(src.astype(np.float32) * af + bg.astype(np.float32) * (1.0 - af), 0, 255).astype(np.uint8)
        _draw_ribbon(comp, t, True, r_prog, cx, cy, rx, rz, d_cam)
        for _, px, py, sz, inten, is_st in front_dust:
            st = cv2.resize(star_gold if is_st else (star_white if inten > 0.7 else bokeh_gold), (sz, sz), interpolation=cv2.INTER_AREA)
            composite_rgba_onto_rgb(comp, st, px - sz / 2, py - sz / 2, alpha_scale=inten * 0.90)
            add_glow_onto_rgb(comp, st, px - sz / 2, py - sz / 2, intensity=inten * 0.62)
        for z3, sx, dy, wp, hp, pitch, fr in front_objs:
            im = Image.fromarray(spr_r if fr else spr_l, "RGBA").resize((max(6, int(wp)), max(6, int(hp))), Image.LANCZOS)
            im = im.rotate(pitch if fr else -pitch, resample=Image.BICUBIC, expand=True)
            out_a = np.array(im)
            composite_rgba_onto_rgb(comp, out_a, sx - out_a.shape[1] / 2, dy - out_a.shape[0] / 2, alpha_scale=1.0)

        for px0, py0, vx, vy, sz, is_g, behind, ph in snow:
            if behind:
                continue
            py = (py0 + vy * 1.2 * t) % sub_safe_y
            px = (px0 + vx * 1.2 * t + 14.0 * math.sin(t * 2.5 + ph)) % w
            st = cv2.resize(bokeh_gold if is_g else bokeh_white, (sz, sz), interpolation=cv2.INTER_AREA)
            composite_rgba_onto_rgb(comp, st, px - sz / 2, py - sz / 2, alpha_scale=0.78)

        enc.stdin.write(comp.tobytes())
        if i in qa_idx:
            qa_tiles.append((f"orbit f={i} ({t:.2f}s)", comp.copy()))

    enc.stdin.close()
    if enc.wait() != 0:
        raise RuntimeError(f"ffmpeg failed for {out_mp4}")
    if qa_path:
        save_qa_strip(qa_tiles, qa_path)
