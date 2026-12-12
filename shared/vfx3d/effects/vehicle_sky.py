"""vehicle_sky: Aerial bird's-eye flight with frozen smiling driver + 3D hat + stardust comet trail."""
import math
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from scipy.interpolate import CubicSpline

from ..core import (
    clamp, smoothstep, ease_in_out_cubic,
    detect_head_boxes, start_ffmpeg_writer,
    composite_rgba_onto_rgb, add_glow_onto_rgb,
    make_star_sprite, make_bokeh_sprite, make_radial_glow, save_qa_strip,
)


def _prepare_side_vehicle(sleigh_rgba):
    sh, sw = sleigh_rgba.shape[:2]
    pad_top = int(round(sh * 0.33))
    ch, cw = sh + pad_top, sw
    full = np.zeros((ch, cw, 4), dtype=np.uint8)
    full[pad_top:, :] = sleigh_rgba

    # Default front/near-side wall mask scaled proportionally to sleigh size
    pts = np.array([
        [0.00, 0.25], [0.22, 0.24], [0.26, 0.38], [0.36, 0.40], [0.40, 0.45],
        [0.42, 0.58], [0.48, 0.65], [0.54, 0.65], [0.59, 0.59], [0.60, 0.44],
        [0.63, 0.37], [0.67, 0.36], [0.80, 0.34], [0.88, 0.32], [0.92, 0.35],
        [0.93, 0.42], [1.00, 0.55], [1.00, 1.00], [0.00, 1.00],
    ])
    poly = np.stack([pts[:, 0] * cw, pts[:, 1] * sh + pad_top], axis=1).astype(np.int32)
    fm = np.zeros((ch, cw), dtype=np.uint8)
    cv2.fillPoly(fm, [poly], 255)
    fm_f = cv2.GaussianBlur(fm.astype(np.float32) / 255.0, (3, 3), 0.7)
    front_ov = full.copy()
    front_ov[:, :, 3] = (full[:, :, 3].astype(np.float32) * fm_f).astype(np.uint8)

    spts = np.array([
        [0.18, 0.00], [0.76, 0.00], [0.76, 0.37], [0.62, 0.48],
        [0.56, 0.58], [0.42, 0.58], [0.36, 0.46], [0.25, 0.40], [0.18, 0.26],
    ])
    spoly = np.stack([spts[:, 0] * cw, spts[:, 1] * sh + np.where(spts[:, 1] > 0, pad_top, 0)], axis=1).astype(np.int32)
    sm = np.zeros((ch, cw), dtype=np.uint8)
    cv2.fillPoly(sm, [spoly], 255)
    sm_f = cv2.GaussianBlur(sm.astype(np.float32) / 255.0, (13, 13), 4.0)
    return full, front_ov, sm_f, pad_top


def _make_cloud(w=440, h=145, seed=21):
    rng = np.random.default_rng(seed)
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    for _ in range(14):
        cx = int(rng.integers(int(w * 0.18), int(w * 0.82)))
        cy = int(rng.integers(int(h * 0.30), int(h * 0.72)))
        rx, ry = int(rng.integers(int(w * 0.12), int(w * 0.28))), int(rng.integers(int(h * 0.18), int(h * 0.36)))
        d.ellipse((cx - rx, cy - ry, cx + rx, cy + ry), fill=(210, 226, 250, int(rng.integers(32, 68))))
    return np.array(im.filter(ImageFilter.GaussianBlur(18)))


def render_vehicle_sky(frames, alphas, fps, theme_cfg, theme_dir, out_mp4, qa_path=None, options=None):
    options = options or {}
    n_src, h, w, _ = frames.shape
    dur = float(options.get("duration", max(5.5, n_src / float(fps))))
    n_out = max(30, int(round(dur * fps)))

    eff = theme_cfg["effects"]["vehicle_sky"]
    sleigh_rgba = np.array(Image.open(f"{theme_dir}/{eff['vehicle_side_rgba']}").convert("RGBA"))
    hat_rgba = np.array(Image.open(f"{theme_dir}/{eff['hat_rgba']}").convert("RGBA")) if eff.get("hat_rgba") else None
    aerial_big = np.array(Image.open(f"{theme_dir}/{eff['sky_bg']}").convert("RGB").resize((int(w * 1.26), int(h * 1.26)), Image.LANCZOS))
    ah_b, aw_b = aerial_big.shape[:2]

    # Pick frozen portrait frame (default ~75% into clip or explicit --freeze-at sec)
    if "freeze_sec" in options and options["freeze_sec"] is not None:
        f_idx = int(clamp(round(float(options["freeze_sec"]) * fps), 0, n_src - 1))
    else:
        f_idx = int(clamp(round(n_src * 0.75), 0, n_src - 1))

    h_cx_all, h_top_all, h_w_all = detect_head_boxes(alphas[f_idx:f_idx + 1])
    full, front_ov, sm_f, pad_top = _prepare_side_vehicle(sleigh_rgba)
    ch, cw = full.shape[:2]

    # Pre-assemble frozen smiling driver + 3D hat + sleigh ONCE!
    canvas = Image.fromarray(full.copy(), "RGBA")
    spk_w = int(round(cw * 0.443))
    spk_h = int(round(h * spk_w / float(w)))
    sc_s = spk_w / float(w)
    sx_s, sy_s = int(round(cw * 0.264)), int(round(pad_top * 0.74))
    rgb_g = frames[f_idx].astype(np.float32)
    rgb_g[:, :, 0] *= 1.02
    rgb_g[:, :, 2] *= 0.96
    rgba_s = np.dstack([np.clip(rgb_g, 0, 255).astype(np.uint8), alphas[f_idx]])
    spk_res = np.array(Image.fromarray(rgba_s, "RGBA").resize((spk_w, spk_h), Image.LANCZOS))
    layer = np.zeros((ch, cw, 4), dtype=np.uint8)
    y0, y1 = max(0, sy_s), min(ch, sy_s + spk_h)
    x0, x1 = max(0, sx_s), min(cw, sx_s + spk_w)
    if y1 > y0 and x1 > x0:
        layer[y0:y1, x0:x1] = spk_res[y0 - sy_s:y1 - sy_s, x0 - sx_s:x1 - sx_s]
    layer[:, :, 3] = np.clip(layer[:, :, 3].astype(np.float32) * sm_f, 0, 255).astype(np.uint8)
    canvas = Image.alpha_composite(canvas, Image.fromarray(layer, "RGBA"))

    if hat_rgba is not None:
        hx_c = sx_s + float(h_cx_all[0]) * sc_s
        hy_t = sy_s + float(h_top_all[0]) * sc_s
        hw_s = float(h_w_all[0]) * sc_s
        tw = max(16, int(round(hw_s * 1.38)))
        th = max(16, int(round(hat_rgba.shape[0] * tw / hat_rgba.shape[1])))
        h_im = Image.fromarray(hat_rgba, "RGBA").resize((tw, th), Image.LANCZOS).rotate(float(eff.get("hat_base_rot", 8.5)), resample=Image.BICUBIC, expand=True)
        canvas.alpha_composite(h_im, (int(round(hx_c - h_im.width * 0.43)), int(round(hy_t - h_im.height * 0.60))))

    canvas = Image.alpha_composite(canvas, Image.fromarray(front_ov, "RGBA"))
    frozen_unit = np.array(canvas)
    uh, uw = frozen_unit.shape[:2]

    # Normalized sweeping sky flight spline
    wp = eff.get("sky_waypoints", [
        [0.00, 0.14, 0.19, 0.16],
        [0.20, 0.36, 0.29, 0.34],
        [0.44, 0.44, 0.41, 0.62],
        [0.68, 0.52, 0.46, 0.78],
        [0.85, 0.74, 0.37, 0.70],
        [1.00, 1.12, 0.24, 0.52],
    ])
    u_pts = np.array([p[0] for p in wp])
    sp_x = CubicSpline(u_pts, np.array([p[1] * w for p in wp]))
    sp_y = CubicSpline(u_pts, np.array([p[2] * h for p in wp]))
    sp_s = CubicSpline(u_pts, np.array([p[3] * (w / 1080.0) for p in wp]))

    star_gold = make_star_sprite(56, (255, 224, 120))
    star_white = make_star_sprite(48, (255, 250, 235))
    bokeh_gold = make_bokeh_sprite(32, (255, 218, 115), blur=1.6)
    flake_soft = make_bokeh_sprite(34, (240, 248, 255), blur=2.2)
    moon_glow = make_radial_glow(int(w * 0.44), (255, 236, 175), power=2.3)

    clouds_bg = [(_make_cloud(460, 150, 21), w * 0.11, h * 0.35, 18.0), (_make_cloud(520, 165, 22), w * 0.61, h * 0.31, -14.0)]
    clouds_fg = [(_make_cloud(480, 145, 31), w * 0.22, h * 0.49, 28.0), (_make_cloud(440, 135, 32), w * 0.72, h * 0.43, -24.0)]

    rng = np.random.default_rng(2027)
    trail_pts = [
        (float(rng.uniform(0.02, 0.98)), float(rng.uniform(-52, 52)),
         float(rng.uniform(-42, 42)), float(rng.uniform(18, 72)),
         int(rng.integers(18, 44)), bool(k % 2 == 0), float(rng.uniform(0, 6.28)))
        for k in range(84)
    ]
    sky_snow = [
        (float(rng.uniform(0, w)), float(rng.uniform(0, h * 0.88)),
         float(rng.uniform(-35, 25)), float(rng.uniform(35, 95)),
         int(rng.integers(6, 18)), float(rng.uniform(0.35, 0.78)), float(rng.uniform(0, 6.28)))
        for _ in range(90)
    ]

    enc = start_ffmpeg_writer(out_mp4, w, h, fps)
    qa_idx = set(np.linspace(0, n_out - 1, 6, dtype=int).tolist())
    qa_tiles = []

    for i in range(n_out):
        t = i / float(fps)
        u = i / float(max(1, n_out - 1))

        zoom = 1.0 + 0.075 * ease_in_out_cubic(u)
        cw_c = int(round(aw_b / (1.20 * zoom)))
        ch_c = int(round(cw_c * h / float(w)))
        px_c = int(round(max(1, aw_b - cw_c) * (0.28 + 0.44 * ease_in_out_cubic(u))))
        py_c = int(round(max(1, ah_b - ch_c) * (0.42 + 0.16 * math.sin(u * math.pi))))
        frame = cv2.resize(aerial_big[py_c:py_c + ch_c, px_c:px_c + cw_c], (w, h), interpolation=cv2.INTER_LINEAR)

        add_glow_onto_rgb(frame, moon_glow, w * 0.06, h * 0.03, intensity=0.24 + 0.07 * math.sin(t * 2.4))
        for ca, cx0, cy0, vx in clouds_bg:
            composite_rgba_onto_rgb(frame, ca, ((cx0 + vx * t) % (w + 500)) - 250 - ca.shape[1] / 2, cy0 - ca.shape[0] / 2, alpha_scale=0.60)

        # Golden stardust flight trail
        if u > 0.01:
            u0 = max(0.0, u - 0.34)
            rb, gl = Image.new("RGBA", (w, h), (0, 0, 0, 0)), Image.new("RGBA", (w, h), (0, 0, 0, 0))
            dr, dg = ImageDraw.Draw(rb), ImageDraw.Draw(gl)
            prev = None
            for uk in np.linspace(u0, u, 50):
                fr_k = (uk - u0) / max(1e-5, u - u0)
                sk = float(sp_s(uk))
                px, py = float(sp_x(uk)) - 135.0 * sk, float(sp_y(uk)) + 155.0 * sk
                if prev is not None:
                    fd = (fr_k ** 1.7) * smoothstep(0.0, 0.06, u)
                    dr.line([prev, (px, py)], fill=(255, 236, 165, int(210 * fd)), width=max(2, int(11 * sk * (0.25 + 0.75 * fr_k))))
                    dg.line([prev, (px, py)], fill=(255, 198, 78, int(130 * fd)), width=max(6, int(32 * sk * (0.25 + 0.75 * fr_k))))
                prev = (px, py)
            add_glow_onto_rgb(frame, np.array(gl.filter(ImageFilter.GaussianBlur(10.0))), 0, 0, intensity=0.92)
            add_glow_onto_rgb(frame, np.array(rb.filter(ImageFilter.GaussianBlur(1.5))), 0, 0, intensity=0.88)
            for lag, jx, jy, vyd, sz0, is_st, ph in trail_pts:
                uk = u - lag * 0.34
                if uk <= 0.005:
                    continue
                sk = float(sp_s(uk))
                px, py = float(sp_x(uk)) - 135.0 * sk + jx * sk, float(sp_y(uk)) + 155.0 * sk + jy * sk + vyd * lag
                fd = smoothstep(0.0, 0.12, lag) * (1.0 - smoothstep(0.55, 1.0, lag)) * (0.62 + 0.38 * math.sin(t * 11.0 + ph))
                sz = max(7, int(sz0 * sk * (1.15 - 0.45 * lag)))
                spr = cv2.resize((star_gold if ph > 3.1 else star_white) if is_st else bokeh_gold, (sz, sz), interpolation=cv2.INTER_AREA)
                add_glow_onto_rgb(frame, spr, px - sz / 2, py - sz / 2, intensity=fd * 1.05)

        cx, cy, sc = float(sp_x(u)), float(sp_y(u)) + 10.0 * math.sin(t * 2.8), float(sp_s(u))
        dx = float(sp_x(min(1.0, u + 0.005)) - sp_x(max(0.0, u - 0.005)))
        dy = float(sp_y(min(1.0, u + 0.005)) - sp_y(max(0.0, u - 0.005)))
        pitch = clamp(-math.degrees(math.atan2(dy, max(40.0, dx))) * 0.42, -12.0, 14.0) + 1.8 * math.sin(t * 3.1)

        im_u = Image.fromarray(frozen_unit, "RGBA").resize((max(20, int(uw * sc)), max(20, int(uh * sc))), Image.LANCZOS)
        if abs(pitch) > 0.05:
            im_u = im_u.rotate(pitch, resample=Image.BICUBIC, expand=True)
        ua = np.array(im_u)
        composite_rgba_onto_rgb(frame, ua, cx - ua.shape[1] * 0.5, cy - ua.shape[0] * 0.5, alpha_scale=smoothstep(0.0, 0.08, u))

        for ca, cx0, cy0, vx in clouds_fg:
            composite_rgba_onto_rgb(frame, ca, ((cx0 + vx * t) % (w + 520)) - 260 - ca.shape[1] / 2, cy0 - ca.shape[0] / 2, alpha_scale=0.38)
        for sx0, sy0, vx, vy, sz, al, ph in sky_snow:
            px, py = (sx0 + vx * t + 14.0 * math.sin(t * 2.2 + ph)) % w, (sy0 + vy * t) % (h * 0.88)
            spr = cv2.resize(flake_soft, (sz, sz), interpolation=cv2.INTER_AREA)
            composite_rgba_onto_rgb(frame, spr, px - sz / 2, py - sz / 2, alpha_scale=al * (0.65 + 0.35 * math.sin(t * 4.5 + ph)))

        enc.stdin.write(frame.tobytes())
        if i in qa_idx:
            qa_tiles.append((f"sky f={i} ({t:.2f}s)", frame.copy()))

    enc.stdin.close()
    if enc.wait() != 0:
        raise RuntimeError(f"ffmpeg failed for {out_mp4}")
    if qa_path:
        save_qa_strip(qa_tiles, qa_path)
