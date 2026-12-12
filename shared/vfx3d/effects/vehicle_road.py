"""vehicle_road: Front-facing empty 3D vehicle gliding along a road + auto-fitted 3D hat."""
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


def _warm_grade(rgb):
    out = rgb.astype(np.float32)
    out[:, :, 0] *= 1.03
    out[:, :, 2] *= 0.92
    return np.clip(out, 0, 255).astype(np.uint8)


def _prepare_front_vehicle(sleigh_rgba, front_dash_y_ratio=0.48):
    sh, sw = sleigh_rgba.shape[:2]
    pad_top = int(round(sh * 0.25))
    ch, cw = sh + pad_top, sw
    full = np.zeros((ch, cw, 4), dtype=np.uint8)
    full[pad_top:, :] = sleigh_rgba

    dash_y = int(round(sh * front_dash_y_ratio)) + pad_top
    arm_y = int(round(sh * 0.34)) + pad_top
    fm = np.zeros((ch, cw), dtype=np.uint8)
    fm[dash_y:, :] = 255
    fm[arm_y:dash_y, :int(cw * 0.21)] = 255
    fm[arm_y:dash_y, int(cw * 0.79):] = 255
    fm_f = cv2.GaussianBlur(fm.astype(np.float32) / 255.0, (5, 5), 1.0)
    front_ov = full.copy()
    front_ov[:, :, 3] = (full[:, :, 3].astype(np.float32) * fm_f).astype(np.uint8)

    seat_poly = np.array([
        [int(cw * 0.14), 0], [int(cw * 0.86), 0], [int(cw * 0.86), arm_y + 15],
        [int(cw * 0.81), dash_y + 25], [int(cw * 0.19), dash_y + 25], [int(cw * 0.14), arm_y + 15]
    ], dtype=np.int32)
    sm = np.zeros((ch, cw), dtype=np.uint8)
    cv2.fillPoly(sm, [seat_poly], 255)
    sm_f = cv2.GaussianBlur(sm.astype(np.float32) / 255.0, (15, 15), 4.5)
    return full, front_ov, sm_f, pad_top, dash_y


def _assemble_driver(full, front_ov, sm_f, hat_rgba, dash_y, spk_rgb, spk_alpha, h_cx, h_top, h_w, hat_rot):
    ch, cw = full.shape[:2]
    sh_orig, sw_orig = spk_rgb.shape[:2]
    canvas = Image.fromarray(full.copy(), "RGBA")

    spk_w = int(round(cw * 0.66))
    spk_h = int(round(sh_orig * spk_w / float(sw_orig)))
    sc_s = spk_w / float(sw_orig)
    sx = (cw - spk_w) // 2
    sy = int(round(dash_y - spk_h * 0.73))

    rgba_s = np.dstack([_warm_grade(spk_rgb), spk_alpha])
    spk_res = np.array(Image.fromarray(rgba_s, "RGBA").resize((spk_w, spk_h), Image.LANCZOS))
    layer = np.zeros((ch, cw, 4), dtype=np.uint8)
    y0, y1 = max(0, sy), min(ch, sy + spk_h)
    x0, x1 = max(0, sx), min(cw, sx + spk_w)
    if y1 > y0 and x1 > x0:
        layer[y0:y1, x0:x1] = spk_res[y0 - sy:y1 - sy, x0 - sx:x1 - sx]
    layer[:, :, 3] = np.clip(layer[:, :, 3].astype(np.float32) * sm_f, 0, 255).astype(np.uint8)

    yy = np.arange(ch)[:, None]
    ao = np.clip((yy - (dash_y - 42.0)) / 55.0, 0.0, 1.0) * 0.28
    layer[:, :, :3] = np.clip(layer[:, :, :3].astype(np.float32) * (1.0 - ao[..., None]), 0, 255).astype(np.uint8)
    canvas = Image.alpha_composite(canvas, Image.fromarray(layer, "RGBA"))

    if hat_rgba is not None:
        hx_c = sx + h_cx * sc_s
        hy_t = sy + h_top * sc_s
        hw_s = h_w * sc_s
        tw = max(16, int(round(hw_s * 1.38)))
        th = max(16, int(round(hat_rgba.shape[0] * tw / hat_rgba.shape[1])))
        h_im = Image.fromarray(hat_rgba, "RGBA").resize((tw, th), Image.LANCZOS).rotate(hat_rot, resample=Image.BICUBIC, expand=True)
        hx = int(round(hx_c - h_im.width * 0.43))
        hy = int(round(hy_t - h_im.height * 0.60))
        canvas.alpha_composite(h_im, (hx, hy))

    canvas = Image.alpha_composite(canvas, Image.fromarray(front_ov, "RGBA"))
    return np.array(canvas)


def render_vehicle_road(frames, alphas, fps, theme_cfg, theme_dir, out_mp4, qa_path=None, options=None):
    options = options or {}
    n, h, w, _ = frames.shape
    eff = theme_cfg["effects"]["vehicle_road"]

    sleigh_rgba = np.array(Image.open(f"{theme_dir}/{eff['vehicle_front_rgba']}").convert("RGBA"))
    hat_rgba = np.array(Image.open(f"{theme_dir}/{eff['hat_rgba']}").convert("RGBA")) if eff.get("hat_rgba") else None
    bg_orig = Image.open(f"{theme_dir}/{eff['road_bg']}").convert("RGB")
    bg_big = np.array(bg_orig.resize((int(w * 1.18), int(h * 1.18)), Image.LANCZOS))
    bh_b, bw_b = bg_big.shape[:2]

    full, front_ov, sm_f, pad_top, dash_y = _prepare_front_vehicle(sleigh_rgba, eff.get("dash_y_ratio", 0.48))
    uh, uw = full.shape[:2]
    runner_dy = uh * 0.48
    h_cx_s, h_top_s, h_w_s = detect_head_boxes(alphas)

    # Normalized road spline waypoints (fraction of W, H)
    wp = eff.get("road_waypoints", [
        [0.00, 0.54, 0.62, 0.17, -1.8],
        [0.22, 0.54, 0.66, 0.30,  2.5],
        [0.48, 0.46, 0.74, 0.54, -3.5],
        [0.72, 0.46, 0.85, 0.82,  1.5],
        [0.88, 0.51, 0.97, 1.02, -1.0],
        [1.00, 0.55, 1.13, 1.24, -1.5],
    ])
    u_pts = np.array([p[0] for p in wp])
    sp_rx = CubicSpline(u_pts, np.array([p[1] * w for p in wp]))
    sp_ry = CubicSpline(u_pts, np.array([p[2] * h for p in wp]))
    sp_sc = CubicSpline(u_pts, np.array([p[3] * (w / 1080.0) for p in wp]))
    sp_bk = CubicSpline(u_pts, np.array([p[4] for p in wp]))

    hat_base_rot = float(eff.get("hat_base_rot", 8.5))
    flake_soft = make_bokeh_sprite(38, (245, 250, 255), blur=2.8)
    gold_bokeh = make_bokeh_sprite(32, (255, 224, 130), blur=1.8)
    star_gold = make_star_sprite(52, (255, 232, 145))
    spray_puff = make_bokeh_sprite(64, (244, 249, 255), blur=7.5)
    lamp_glow = make_radial_glow(int(w * 0.33), (255, 205, 110), power=2.4)

    rng = np.random.default_rng(311)
    snow = [
        (float(rng.uniform(0, w)), float(rng.uniform(0, h * 0.86)),
         float(rng.uniform(-55, 55)), float(rng.uniform(60, 165)),
         int(rng.integers(10, 26)), bool(rng.random() < 0.25),
         float(rng.uniform(0.45, 0.85)), float(rng.uniform(0, 6.28)))
        for _ in range(95)
    ]
    spray = [
        (-1.0 if k % 2 == 0 else 1.0, float(rng.uniform(55, 195)),
         float(rng.uniform(-160, -45)), float(rng.uniform(220, 380)),
         int(rng.integers(24, 62)), float(rng.uniform(0.32, 0.78)),
         float(rng.uniform(0, 1.0)), bool(rng.random() < 0.26))
        for k in range(90)
    ]

    enc = start_ffmpeg_writer(out_mp4, w, h, fps)
    qa_idx = set(np.linspace(0, n - 1, 6, dtype=int).tolist())
    qa_tiles = []

    for i in range(n):
        t = i / float(fps)
        u = i / float(max(1, n - 1))

        zoom = 1.0 + 0.065 * ease_in_out_cubic(u)
        cw_c = int(round(bw_b / (1.16 * zoom)))
        ch_c = int(round(cw_c * h / float(w)))
        cx_c = (bw_b - cw_c) // 2
        cy_c = int(round((bh_b - ch_c) * (0.50 + 0.04 * u)))
        frame = cv2.resize(bg_big[cy_c:cy_c + ch_c, cx_c:cx_c + cw_c], (w, h), interpolation=cv2.INTER_LINEAR)

        lp = 0.20 + 0.06 * math.sin(t * 4.5)
        add_glow_onto_rgb(frame, lamp_glow, w * 0.20, h * 0.39, intensity=lp)
        add_glow_onto_rgb(frame, lamp_glow, w * 0.59, h * 0.37, intensity=lp)

        run_x, run_y, sc, bank = float(sp_rx(u)), float(sp_ry(u)), float(sp_sc(u)), float(sp_bk(u))
        bump_y = 6.0 * sc * math.sin(t * 7.2)
        rot = bank + 1.1 * math.cos(t * 4.6)

        unit = _assemble_driver(
            full, front_ov, sm_f, hat_rgba, dash_y,
            frames[i], alphas[i], float(h_cx_s[i]), float(h_top_s[i]), float(h_w_s[i]),
            hat_base_rot + 1.6 * math.sin(t * 7.2 + 0.5),
        )
        mist = 0.22 * (1.0 - smoothstep(0.0, 0.32, u))
        if mist > 0.01:
            unit[:, :, :3] = np.clip(unit[:, :, :3].astype(np.float32) * (1.0 - mist) + np.array([178, 196, 226]) * mist, 0, 255).astype(np.uint8)

        im_u = Image.fromarray(unit, "RGBA").resize((max(20, int(uw * sc)), max(20, int(uh * sc))), Image.LANCZOS)
        if abs(rot) > 0.05:
            im_u = im_u.rotate(rot, resample=Image.BICUBIC, expand=True)
        ua = np.array(im_u)
        fi = smoothstep(0.0, 0.07, u)
        composite_rgba_onto_rgb(frame, ua, run_x - ua.shape[1] * 0.5, run_y - runner_dy * sc + bump_y - ua.shape[0] * 0.5, alpha_scale=fi)

        for side, vx0, vy0, gr, sz0, lf, ph, is_st in spray:
            pt = (t + ph) % lf
            up = pt / lf
            sx = run_x + side * (uw * 0.42 * sc) + side * vx0 * sc * pt
            sy = run_y - 16.0 * sc + vy0 * sc * pt + 0.5 * gr * sc * (pt ** 2)
            if sy > h + 40 or sx < -60 or sx > w + 60:
                continue
            fd = smoothstep(0.0, 0.16, up) * (1.0 - smoothstep(0.45, 1.0, up)) * fi
            sz = max(6, int(round(sz0 * sc * (0.65 + 0.55 * up))))
            if is_st:
                add_glow_onto_rgb(frame, cv2.resize(star_gold, (sz, sz), interpolation=cv2.INTER_AREA), sx - sz / 2, sy - sz / 2, intensity=fd)
            else:
                composite_rgba_onto_rgb(frame, cv2.resize(spray_puff, (sz, sz), interpolation=cv2.INTER_AREA), sx - sz / 2, sy - sz / 2, alpha_scale=fd * 0.78)

        for sx0, sy0, vx, vy, sz, is_g, al, ph in snow:
            px = (sx0 + vx * t + 16.0 * math.sin(t * 2.8 + ph)) % w
            py = (sy0 + vy * t) % (h * 0.86)
            spr = cv2.resize(gold_bokeh if is_g else flake_soft, (sz, sz), interpolation=cv2.INTER_AREA)
            composite_rgba_onto_rgb(frame, spr, px - sz / 2, py - sz / 2, alpha_scale=al)

        enc.stdin.write(frame.tobytes())
        if i in qa_idx:
            qa_tiles.append((f"road f={i} ({t:.2f}s)", frame.copy()))

    enc.stdin.close()
    if enc.wait() != 0:
        raise RuntimeError(f"ffmpeg failed for {out_mp4}")
    if qa_path:
        save_qa_strip(qa_tiles, qa_path)
