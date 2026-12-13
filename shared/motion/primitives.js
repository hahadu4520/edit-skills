/**
 * shared/motion/primitives.js
 * L1 底层动效与视觉原语库（供 templates/blocks/* 共享调用）
 * 包含：缓动与弹簧曲线、16-bit 立体倒角像素框、5x7 点阵像素字模、四角瞄准框、通用圆角框
 */
(function (global) {
  const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
  const lerp = (a, b, t) => a + (b - a) * t;
  const seg = (t, a, b) => clamp((t - a) / Math.max(0.001, b - a), 0, 1);
  const expoOut = (t) => (t <= 0 ? 0 : t >= 1 ? 1 : 1 - Math.pow(2, -10 * t));
  const easeOutCubic = (x) => 1 - Math.pow(1 - x, 3);
  const easeOutBack = (x) => {
    const c1 = 1.70158, c3 = c1 + 1;
    return 1 + c3 * Math.pow(x - 1, 3) + c1 * Math.pow(x - 1, 2);
  };
  const spring = (t, damp = 0.65, freq = 18) => {
    if (t <= 0) return 0;
    if (t >= 1.6) return 1;
    return 1 - Math.exp(-damp * freq * t) * Math.cos(freq * Math.sqrt(Math.max(0.01, 1 - damp * damp)) * t);
  };

  const BITMAP_FONT = {
    '0': ['01110','10001','10011','10101','11001','10001','01110'],
    '1': ['00100','01100','00100','00100','00100','00100','01110'],
    '2': ['01110','10001','00001','00110','01000','10000','11111'],
    '3': ['11110','00001','00001','01110','00001','00001','11110'],
    '4': ['00010','00110','01010','10010','11111','00010','00010'],
    '5': ['11111','10000','11110','00001','00001','10001','01110'],
    '6': ['01110','10000','11110','10001','10001','10001','01110'],
    '7': ['11111','00001','00010','00100','01000','01000','01000'],
    '8': ['01110','10001','10001','01110','10001','10001','01110'],
    '9': ['01110','10001','10001','01111','00001','00010','01100'],
    '$': ['00100','01111','10100','01110','00101','11110','00100'],
    '%': ['11001','11010','00100','01000','10110','00110','00000'],
    '+': ['00000','00100','00100','11111','00100','00100','00000'],
    '-': ['00000','00000','00000','11111','00000','00000','00000']
  };

  function drawPixelText(ctx, str, x, y, px, color, shadowColor = '#050811', align = 'left') {
    const s = String(str);
    const charW = 6 * px;
    const totalW = s.length * charW - px;
    let startX = align === 'right' ? x - totalW : (align === 'center' ? x - totalW / 2 : x);
    startX = Math.round(startX / px) * px;
    y = Math.round(y / px) * px;
    for (let i = 0; i < s.length; i++) {
      const glyph = BITMAP_FONT[s[i]];
      if (!glyph) continue;
      const gx = startX + i * charW;
      ctx.fillStyle = shadowColor;
      for (let r = 0; r < 7; r++)
        for (let c = 0; c < 5; c++)
          if (glyph[r][c] === '1') ctx.fillRect(gx + (c + 1) * px, y + (r + 1) * px, px, px);
      ctx.fillStyle = color;
      for (let r = 0; r < 7; r++)
        for (let c = 0; c < 5; c++)
          if (glyph[r][c] === '1') ctx.fillRect(gx + c * px, y + r * px, px, px);
    }
    return totalW;
  }

  function drawChunkyPixelFrame(ctx, x, y, w, h, opts) {
    const px = opts.px || 6;
    x = Math.round(x / px) * px; y = Math.round(y / px) * px;
    w = Math.round(w / px) * px; h = Math.round(h / px) * px;
    const outline = opts.outline || '#060913';
    const main = opts.border;
    const hi = opts.borderHi || opts.border;
    const dark = opts.borderDark || opts.border;

    if (opts.shadow !== false) {
      ctx.fillStyle = 'rgba(4, 7, 15, 0.55)';
      ctx.fillRect(x + px * 2, y + px * 2, w - px, h - px);
    }
    ctx.fillStyle = outline;
    ctx.fillRect(x + px * 2, y, w - px * 4, h);
    ctx.fillRect(x, y + px * 2, w, h - px * 4);
    ctx.fillRect(x + px, y + px, w - px * 2, h - px * 2);

    ctx.fillStyle = main;
    ctx.fillRect(x + px * 2, y + px, w - px * 4, h - px * 2);
    ctx.fillRect(x + px, y + px * 2, w - px * 2, h - px * 4);

    ctx.fillStyle = hi;
    ctx.fillRect(x + px * 2, y + px, w - px * 4, px);
    ctx.fillRect(x + px, y + px * 2, px, h - px * 4);

    ctx.fillStyle = dark;
    ctx.fillRect(x + px * 2, y + h - px * 2, w - px * 4, px);
    ctx.fillRect(x + w - px * 2, y + px * 2, px, h - px * 4);

    ctx.fillStyle = outline;
    ctx.fillRect(x + px * 2, y + px * 2, w - px * 4, h - px * 4);

    const ix = x + px * 3, iy = y + px * 3, iw = w - px * 6, ih = h - px * 6;
    ctx.fillStyle = opts.fill;
    ctx.fillRect(ix, iy, iw, ih);

    if (opts.scanlines && iw > 0 && ih > 0) {
      ctx.fillStyle = opts.stripe || 'rgba(255,255,255,0.03)';
      for (let sy = iy; sy < iy + ih; sy += px * 2) ctx.fillRect(ix, sy, iw, px);
    }
    if (opts.rivets) {
      ctx.fillStyle = hi;
      ctx.fillRect(ix + px, iy + px, px, px);
      ctx.fillRect(ix + iw - px * 2, iy + px, px, px);
      ctx.fillRect(ix + px, iy + ih - px * 2, px, px);
      ctx.fillRect(ix + iw - px * 2, iy + ih - px * 2, px, px);
    }
  }

  function drawPixelReticle(ctx, cx, cy, halfW, halfH, color, scale = 1, pixel = true) {
    const hw = Math.round(halfW * scale), hh = Math.round(halfH * scale);
    const len = 18, th = pixel ? 4 : 3;
    ctx.fillStyle = color;
    ctx.fillRect(cx - hw, cy - hh, len, th); ctx.fillRect(cx - hw, cy - hh, th, len);
    ctx.fillRect(cx + hw - len, cy - hh, len, th); ctx.fillRect(cx + hw - th, cy - hh, th, len);
    ctx.fillRect(cx - hw, cy + hh - th, len, th); ctx.fillRect(cx - hw, cy + hh - len, th, len);
    ctx.fillRect(cx + hw - len, cy + hh - th, len, th); ctx.fillRect(cx + hw - th, cy + hh - len, th, len);
  }

  const EDITORIAL_SKINS = {
    editorial_grid_dark: {
      bgTop: '#1E222B', bgMid: '#171A22', bgBot: '#12151C',
      glow: 'rgba(255, 244, 222, 0.09)',
      gridMajor: 'rgba(255, 255, 255, 0.085)',
      gridMinor: 'rgba(255, 255, 255, 0.038)',
      cardBg: '#F4EFE6', cardActiveBg: '#FFFDF8',
      cardBorder: 'rgba(30, 34, 43, 0.14)',
      ink: '#1E222B', muted: '#7C7366',
      accentRed: '#C83E37', accentGold: '#D99B52', accentGoldHi: '#FFD998',
      highlightGreen: 'rgba(74, 222, 128, 0.42)',
      fontDisplay: '"SourceHanSansSC-Heavy", "PingFang SC", "Microsoft YaHei", sans-serif',
      fontNum: '"Inter-SemiBold", "Inter", sans-serif'
    },
    newcut_editorial: {
      bgTop: '#FAF8F5', bgMid: '#F3EFE7', bgBot: '#EBE5DA',
      glow: 'rgba(217, 155, 82, 0.08)',
      gridMajor: 'rgba(30, 34, 43, 0.06)',
      gridMinor: 'rgba(30, 34, 43, 0.025)',
      cardBg: '#FFFFFF', cardActiveBg: '#FFFDF8',
      cardBorder: 'rgba(30, 34, 43, 0.12)',
      ink: '#1E222B', muted: '#64748B',
      accentRed: '#C83E37', accentGold: '#D99B52', accentGoldHi: '#F59E0B',
      highlightGreen: 'rgba(74, 222, 128, 0.36)',
      fontDisplay: '"SourceHanSansSC-Heavy", "PingFang SC", "Microsoft YaHei", sans-serif',
      fontNum: '"Inter-SemiBold", "Inter", sans-serif'
    },
    editorial_beige_warm: {
      bgTop: '#FFFDF8', bgMid: '#F7F0E2', bgBot: '#E7DEC9',
      glow: 'rgba(240, 178, 79, 0.24)',
      gridMajor: 'rgba(164, 142, 108, 0.14)',
      gridMinor: 'rgba(164, 142, 108, 0.06)',
      cardBg: 'rgba(255, 254, 251, 0.95)', cardActiveBg: '#FFFFFF',
      cardBorder: 'none',
      extrudeShadow: '14px 18px 0 rgba(214, 198, 172, 0.72), 28px 46px 78px rgba(72, 54, 30, 0.20)',
      ink: '#2B2218', muted: '#7A6345',
      accentRed: '#C94236', accentGold: '#E09638', accentGoldHi: '#F0B24F',
      softTint: '#FDF0DC',
      fontDisplay: '"SourceHanSansSC-Heavy", "PingFang SC", "Microsoft YaHei", sans-serif',
      fontSubtitle: '"Smiley Sans", "SmileySans-Oblique", sans-serif',
      fontNum: '"Inter-SemiBold", "Inter", sans-serif'
    }
  };

  function drawRoundRect(ctx, x, y, w, h, r) {
    const rr = Math.min(r, w / 2, h / 2);
    ctx.beginPath();
    ctx.moveTo(x + rr, y);
    ctx.arcTo(x + w, y, x + w, y + h, rr);
    ctx.arcTo(x + w, y + h, x, y + h, rr);
    ctx.arcTo(x, y + h, x, y, rr);
    ctx.arcTo(x, y, x + w, y, rr);
    ctx.closePath();
  }

  function drawGridDesk(ctx, W, H, skin = EDITORIAL_SKINS.editorial_grid_dark) {
    const g = ctx.createLinearGradient(0, 0, 0, H);
    g.addColorStop(0, skin.bgTop);
    g.addColorStop(0.55, skin.bgMid);
    g.addColorStop(1, skin.bgBot);
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, W, H);

    const rad = ctx.createRadialGradient(W * 0.5, H * 0.38, 10, W * 0.5, H * 0.38, Math.max(W, H) * 0.52);
    rad.addColorStop(0, skin.glow);
    rad.addColorStop(1, 'rgba(0,0,0,0)');
    ctx.fillStyle = rad;
    ctx.fillRect(0, 0, W, H);

    ctx.lineWidth = 1;
    ctx.strokeStyle = skin.gridMinor;
    for (let x = 0; x <= W; x += 36) { ctx.beginPath(); ctx.moveTo(x + 0.5, 0); ctx.lineTo(x + 0.5, H); ctx.stroke(); }
    for (let y = 0; y <= H; y += 36) { ctx.beginPath(); ctx.moveTo(0, y + 0.5); ctx.lineTo(W, y + 0.5); ctx.stroke(); }
    ctx.strokeStyle = skin.gridMajor;
    for (let x = 0; x <= W; x += 144) { ctx.beginPath(); ctx.moveTo(x + 0.5, 0); ctx.lineTo(x + 0.5, H); ctx.stroke(); }
    for (let y = 0; y <= H; y += 144) { ctx.beginPath(); ctx.moveTo(0, y + 0.5); ctx.lineTo(W, y + 0.5); ctx.stroke(); }
  }

  function drawWarmCard(ctx, x, y, w, h, opts = {}) {
    const skin = opts.skin || EDITORIAL_SKINS.editorial_grid_dark;
    const r = opts.radius || 22;
    const active = !!opts.active;
    ctx.save();
    ctx.shadowColor = active ? 'rgba(200, 62, 55, 0.32)' : 'rgba(0, 0, 0, 0.34)';
    ctx.shadowBlur = active ? 30 : 24;
    ctx.shadowOffsetY = active ? 12 : 10;
    drawRoundRect(ctx, x, y, w, h, r);
    ctx.fillStyle = opts.fill || (active ? skin.cardActiveBg : skin.cardBg);
    ctx.fill();
    ctx.restore();

    drawRoundRect(ctx, x, y, w, h, r);
    ctx.lineWidth = active ? 2.5 : 1.5;
    ctx.strokeStyle = active ? skin.accentRed : skin.cardBorder;
    ctx.stroke();
  }

  function drawHighlightSweep(ctx, x, y, w, h, progress, color = 'rgba(74, 222, 128, 0.42)') {
    const p = clamp(progress, 0, 1);
    if (p <= 0) return;
    ctx.save();
    drawRoundRect(ctx, x, y, w * easeOutCubic(p), h, 6);
    ctx.fillStyle = color;
    ctx.fill();
    ctx.restore();
  }

  function drawHandCircle(ctx, cx, cy, rx, ry, progress, color = '#C83E37', lw = 5) {
    const p = clamp(progress, 0, 1);
    if (p <= 0) return;
    ctx.save();
    ctx.strokeStyle = color;
    ctx.lineWidth = lw;
    ctx.lineCap = 'round';
    ctx.beginPath();
    const endA = -Math.PI * 0.85 + Math.PI * 2.08 * easeOutCubic(p);
    ctx.ellipse(cx, cy, rx, ry, -0.05, -Math.PI * 0.85, endA);
    ctx.stroke();
    ctx.restore();
  }

  function parabolicHop(p0, p1, progress, arcHeight = 95) {
    const u = clamp(progress, 0, 1);
    const x = lerp(p0.x, p1.x, u);
    const y = lerp(p0.y, p1.y, u) - 4 * arcHeight * u * (1 - u);
    return { x, y };
  }

  const SAAS_GLASS_SKINS = {
    saas_dark_glass: {
      bg: '#050507',
      ribbonInitA: [36, 92, 235], ribbonInitB: [90, 150, 255],
      ribbonA: [228, 52, 26], ribbonB: [255, 118, 52],
      accent: '#f07154', ok: '#34d399', ripple: [242, 96, 60]
    },
    saas_blue_glass: {
      bg: '#040812',
      ribbonInitA: [110, 62, 235], ribbonInitB: [150, 110, 255],
      ribbonA: [28, 128, 252], ribbonB: [56, 218, 240],
      accent: '#38bdf8', ok: '#34d399', ripple: [56, 189, 248]
    }
  };

  function drawFlowingRibbon(ctx, p0, cp1, cp2, p1, width, col, alpha, blurPx = 36) {
    ctx.save();
    ctx.beginPath();
    ctx.moveTo(p0[0], p0[1]);
    ctx.bezierCurveTo(cp1[0], cp1[1], cp2[0], cp2[1], p1[0], p1[1]);
    const g = ctx.createLinearGradient(p0[0], p0[1], p1[0], p1[1]);
    g.addColorStop(0.0, `rgba(${col[0]},${col[1]},${col[2]},0)`);
    g.addColorStop(0.3, `rgba(${col[0]},${col[1]},${col[2]},${alpha})`);
    g.addColorStop(0.7, `rgba(${col[0]},${col[1]},${col[2]},${(alpha * 1.15).toFixed(3)})`);
    g.addColorStop(1.0, `rgba(${col[0]},${col[1]},${col[2]},0)`);
    ctx.strokeStyle = g;
    ctx.lineWidth = width;
    ctx.lineCap = 'round';
    ctx.filter = `blur(${blurPx}px)`;
    ctx.stroke();
    ctx.restore();
  }

  function drawRibbonGlowBg(ctx, W, H, t, skin = SAAS_GLASS_SKINS.saas_dark_glass) {
    ctx.fillStyle = skin.bg;
    ctx.fillRect(0, 0, W, H);
    const s = t * 220;
    const w1 = Math.sin(t * 2.6) * 110;
    const w2 = Math.cos(t * 2.1) * 95;
    ctx.save();
    ctx.globalCompositeOperation = 'screen';
    drawFlowingRibbon(ctx, [-160 + s * 0.4, H - w1], [W * 0.24 + s * 0.3, H * 0.42 + w2], [W * 0.64, H * 0.24 - w1], [W + 140, -100], 150, skin.ribbonA, 0.42, 42);
    drawFlowingRibbon(ctx, [-140 + s * 0.42, H - 20 - w1], [W * 0.26 + s * 0.28, H * 0.44 + w2], [W * 0.66, H * 0.26 - w1], [W + 120, -80], 20, skin.ribbonB, 0.54, 10);
    drawFlowingRibbon(ctx, [-140, H * 0.2 + w2], [W * 0.28 - s * 0.25, H * 0.8 - w1], [W * 0.72 - s * 0.25, H * 0.86 + w2], [W + 140, H * 0.36], 130, skin.ribbonA, 0.34, 38);
    ctx.restore();
  }

  function drawCursorAndRipple(ctx, x, y, opts = {}) {
    const scale = opts.scale ?? 1;
    const alpha = opts.alpha ?? 1;
    const rippleP = opts.rippleProgress ?? 0;
    const rippleCol = opts.rippleColor || [242, 96, 60];
    if (rippleP > 0 && rippleP < 1) {
      const rp = easeOutCubic(rippleP);
      const ra = 1 - rippleP;
      ctx.save();
      ctx.beginPath();
      ctx.arc(x, y, lerp(22, 76, rp), 0, Math.PI * 2);
      ctx.strokeStyle = `rgba(${rippleCol[0]},${rippleCol[1]},${rippleCol[2]},${(ra * 0.88).toFixed(3)})`;
      ctx.lineWidth = lerp(4, 1.2, rp);
      ctx.stroke();
      ctx.restore();
    }
    if (alpha <= 0.01) return;
    ctx.save();
    ctx.globalAlpha = alpha;
    ctx.translate(x, y);
    ctx.scale(scale, scale);
    ctx.shadowColor = 'rgba(0,0,0,0.6)';
    ctx.shadowBlur = 12;
    ctx.shadowOffsetY = 5;
    ctx.beginPath();
    ctx.moveTo(0, 0); ctx.lineTo(0, 31); ctx.lineTo(8, 24); ctx.lineTo(14, 35);
    ctx.lineTo(19, 32.5); ctx.lineTo(13, 21.8); ctx.lineTo(23, 21.8); ctx.closePath();
    ctx.fillStyle = '#0d0f14'; ctx.fill();
    ctx.lineWidth = 2.3; ctx.strokeStyle = '#ffffff'; ctx.lineJoin = 'round'; ctx.stroke();
    ctx.restore();
  }

  function typewriterSlice(text, progress, t = 0) {
    const s = String(text || '');
    const count = Math.floor(clamp(progress, 0, 1) * s.length + 0.0001);
    const caretAlpha = progress < 1 ? 1 : (Math.sin(t * 14) > -0.2 ? 1 : 0.2);
    return { text: s.slice(0, count), caretAlpha, done: count >= s.length };
  }

  function drawRadialBurst(ctx, cx, cy, progress, color = [255, 148, 86], rays = 28) {
    const bp = easeOutCubic(clamp(progress, 0, 1));
    const ba = 1 - clamp(progress, 0, 1);
    if (ba <= 0.01) return;
    ctx.save();
    ctx.beginPath();
    ctx.arc(cx, cy, lerp(40, 560, bp), 0, Math.PI * 2);
    ctx.strokeStyle = `rgba(${color[0]},${color[1]},${color[2]},${(0.85 * ba).toFixed(3)})`;
    ctx.lineWidth = lerp(26, 6, bp);
    ctx.filter = 'blur(8px)';
    ctx.stroke();
    ctx.filter = 'none';
    for (let i = 0; i < rays; i++) {
      const ang = (i / rays) * Math.PI * 2 + (i % 3) * 0.07;
      const r0 = lerp(60, 220, bp) + (i % 4) * 35;
      const r1 = r0 + lerp(55, 240, bp);
      ctx.beginPath();
      ctx.moveTo(cx + Math.cos(ang) * r0, cy + Math.sin(ang) * r0);
      ctx.lineTo(cx + Math.cos(ang) * r1, cy + Math.sin(ang) * r1);
      ctx.strokeStyle = `rgba(255,225,195,${(0.55 * ba).toFixed(3)})`;
      ctx.lineWidth = 2;
      ctx.stroke();
    }
    ctx.restore();
  }

  /**
   * L1: Drive a preloaded 8x5 (or cols x rows) sprite sheet inside window.__seek(t)
   * for zero-stutter embedded live video thumbnails at native aspect ratio.
   */
  function liveSpriteCard(el, t, opts = {}) {
    if (!el) return;
    const cols = opts.cols || 8;
    const rows = opts.rows || 5;
    const total = opts.frames || cols * rows;
    const fps = opts.fps || 14;
    const idx = Math.floor(Math.max(0, t) * fps) % total;
    const c = idx % cols;
    const r = Math.floor(idx / cols);
    el.style.backgroundSize = `${cols * 100}% ${rows * 100}%`;
    el.style.backgroundPosition = `${(c / Math.max(1, cols - 1)) * 100}% ${(r / Math.max(1, rows - 1)) * 100}%`;
  }

  /**
   * L1: Unified 3D elliptical orbital carousel around a central monolith.
   * Automatically computes depth scale, blur, yaw, opacity, and front/back z-index.
   */
  function orbit3DCarousel(elements, t, opts = {}) {
    const n = elements.length;
    if (!n) return;
    const rx = opts.rx || 385;
    const ry = opts.ry || 205;
    const startOrbitAt = opts.startOrbitAt ?? 0.95;
    const speed = opts.speed ?? 0.62;
    const centerZ = opts.centerZ ?? 12;
    const orbitT = Math.max(0, t - startOrbitAt);
    const spin = orbitT * speed * easeOutCubic(clamp(orbitT / 0.75, 0, 1));

    for (let i = 0; i < n; i++) {
      const el = elements[i];
      if (!el) continue;
      const popAt = (opts.popStart ?? 0.25) + i * (opts.popStep ?? 0.16);
      const dt = t - popAt;
      const pop = easeOutBack(clamp(dt / 0.48, 0, 1));
      const baseAng = (opts.baseAngle ?? Math.PI / 2) + i * ((Math.PI * 2) / n);
      const theta = baseAng + spin;

      const cx = Math.cos(theta) * rx;
      const cy = Math.sin(theta) * ry;
      const z = Math.sin(theta); // -1 (back) .. +1 (front)
      const depthScale = 0.72 + 0.40 * ((z + 1) / 2);
      const yaw = -Math.cos(theta) * 18;
      const blurPx = z < -0.20 ? (-z - 0.20) * 2.2 : 0;

      el.style.opacity = clamp(dt / 0.20, 0, 1) * (0.76 + 0.24 * ((z + 1) / 2));
      el.style.zIndex = z < 0
        ? Math.max(1, centerZ - 6 + Math.round((z + 1) * 4))
        : centerZ + 2 + Math.round(z * 8);
      el.style.filter = blurPx > 0.1 ? `blur(${blurPx.toFixed(1)}px)` : 'none';
      el.style.transform = `translate(${cx.toFixed(1)}px, ${(cy + (1 - pop) * 44).toFixed(1)}px) perspective(1000px) rotateY(${yaw.toFixed(1)}deg) scale(${(depthScale * (0.82 + 0.18 * pop)).toFixed(3)})`;
    }
  }

  /**
   * L1: Multi-part mechanical snap-in assembly onto a rock-steady base body (zero swaying!).
   * Each part: { el, flashEl, startAt, dur, fromX, fromY, toX, toY, recoilX, recoilY }
   */
  function mechanicalSnapAssembly(stageEl, parts, t) {
    let rx = 0, ry = 0;
    for (const p of parts) {
      const dur = p.dur || 0.70;
      const hitAt = p.startAt + dur;
      const u = easeOutCubic(clamp((t - p.startAt) / dur, 0, 1));
      if (p.el) {
        const x = lerp(p.fromX || 0, p.toX || 0, u);
        const y = lerp(p.fromY || 0, p.toY || 0, u);
        p.el.style.opacity = clamp((t - (p.startAt - 0.10)) / 0.22, 0, 1);
        p.el.style.transform = `translate(${x.toFixed(1)}px, ${y.toFixed(1)}px)`;
      }
      const rec = Math.sin(clamp((t - hitAt) / 0.16, 0, 1) * Math.PI);
      rx += rec * (p.recoilX || 0);
      ry += rec * (p.recoilY || 0);
      if (p.flashEl) {
        const dt = t - hitAt;
        const v = (dt < 0 || dt > 0.45) ? 0 : (dt < 0.08 ? dt / 0.08 : 1 - (dt - 0.08) / 0.37);
        p.flashEl.style.opacity = v;
        p.flashEl.style.transform = `scale(${(0.6 + 0.7 * (1 - v)).toFixed(3)})`;
      }
    }
    if (stageEl) stageEl.style.transform = `translate(${rx.toFixed(1)}px, ${ry.toFixed(1)}px)`;
  }

  /**
   * L1: Safe screen-recording focus zoom math (hard-capped at <= 1.30x so full prompts never clip).
   */
  function followFocusZoom(t, opts = {}) {
    const smoothstep = (a, b, x) => {
      const u = clamp((x - a) / Math.max(1e-6, b - a), 0, 1);
      return u * u * (3 - 2 * u);
    };
    const baseZ = opts.baseZoom ?? 1.04;
    const peakZ = Math.min(1.30, opts.peakZoom ?? 1.24);
    const zIn = smoothstep(opts.zoomInStart ?? 1.2, opts.zoomInEnd ?? 2.4, t);
    const zOut = opts.zoomOutStart != null ? smoothstep(opts.zoomOutStart, opts.zoomOutEnd ?? (opts.zoomOutStart + 1.4), t) : 0;
    const z = baseZ + (peakZ - baseZ) * zIn * (1 - 0.5 * zOut);
    return { z, fx: opts.fx ?? 0.46, fy: opts.fy ?? 0.88 };
  }

  global.EditMotionL1 = {
    clamp, lerp, seg, expoOut, easeOutCubic, easeOutBack, spring,
    BITMAP_FONT, drawPixelText, drawChunkyPixelFrame, drawPixelReticle,
    EDITORIAL_SKINS, SAAS_GLASS_SKINS, drawRoundRect, drawGridDesk, drawWarmCard,
    drawHighlightSweep, drawHandCircle, parabolicHop,
    drawFlowingRibbon, drawRibbonGlowBg, drawCursorAndRipple, typewriterSlice, drawRadialBurst,
    liveSpriteCard, orbit3DCarousel, mechanicalSnapAssembly, followFocusZoom
  };
})(window);
