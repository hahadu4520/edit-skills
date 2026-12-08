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

  global.EditMotionL1 = {
    clamp, lerp, seg, expoOut, easeOutCubic, easeOutBack, spring,
    BITMAP_FONT, drawPixelText, drawChunkyPixelFrame, drawPixelReticle,
    EDITORIAL_SKINS, drawRoundRect, drawGridDesk, drawWarmCard,
    drawHighlightSweep, drawHandCircle, parabolicHop
  };
})(window);
