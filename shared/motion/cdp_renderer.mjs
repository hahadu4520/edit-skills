#!/usr/bin/env node
/**
 * shared/motion/cdp_renderer.mjs
 * Zero-dependency deterministic Edge/Chrome CDP renderer for L2 blocks.
 * Supports:
 *   --mode keyframe  (renders single frame at --at <sec> to .jpg/.png in ~1s)
 *   --mode video     (pipes 30fps frames to ffmpeg -> lossless/high-quality .mp4)
 */
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { spawn } from 'node:child_process';

function findBrowser() {
  const cands = [
    process.env.EDIT_SKILLS_BROWSER,
    'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe',
    'C:\\Program Files\\Microsoft\\Edge\\Application\\msedge.exe',
    'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',
    '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
    '/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge',
    '/usr/bin/google-chrome',
    '/usr/bin/chromium',
  ].filter(Boolean);
  for (const c of cands) {
    if (fs.existsSync(c)) return c;
  }
  throw new Error('No Edge/Chrome browser found. Set EDIT_SKILLS_BROWSER.');
}

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function waitForDebugger(port, timeoutMs = 15000) {
  const start = Date.now();
  while (Date.now() - start < timeoutMs) {
    try {
      const res = await fetch(`http://127.0.0.1:${port}/json/list`);
      if (res.ok) {
        const list = await res.json();
        const page = list.find((t) => t.type === 'page' && t.webSocketDebuggerUrl);
        if (page) return page.webSocketDebuggerUrl;
      }
    } catch {}
    await sleep(120);
  }
  throw new Error(`Timed out waiting for browser CDP on port ${port}`);
}

class CDP {
  constructor(wsUrl) {
    this.wsUrl = wsUrl;
    this.id = 0;
    this.pending = new Map();
    this.listeners = new Map();
  }
  async connect() {
    this.ws = new WebSocket(this.wsUrl);
    await new Promise((res, rej) => {
      this.ws.addEventListener('open', res, { once: true });
      this.ws.addEventListener('error', rej, { once: true });
    });
    this.ws.addEventListener('message', (ev) => {
      const msg = JSON.parse(ev.data.toString());
      if (msg.id && this.pending.has(msg.id)) {
        const { res, rej } = this.pending.get(msg.id);
        this.pending.delete(msg.id);
        if (msg.error) rej(new Error(msg.error.message));
        else res(msg.result);
      } else if (msg.method && this.listeners.has(msg.method)) {
        for (const fn of this.listeners.get(msg.method)) fn(msg.params);
      }
    });
  }
  send(method, params = {}) {
    const id = ++this.id;
    return new Promise((res, rej) => {
      this.pending.set(id, { res, rej });
      this.ws.send(JSON.stringify({ id, method, params }));
    });
  }
  once(method) {
    return new Promise((res) => {
      const arr = this.listeners.get(method) || [];
      const wrap = (p) => {
        this.listeners.set(method, (this.listeners.get(method) || []).filter((f) => f !== wrap));
        res(p);
      };
      arr.push(wrap);
      this.listeners.set(method, arr);
    });
  }
  close() {
    try { this.ws.close(); } catch {}
  }
}

function parseArgs(argv) {
  const out = { mode: 'video', width: 1080, height: 1440, fps: 30, duration: 5.0, at: 2.5, skin: 'editorial_grid_dark', props: '{}' };
  for (let i = 2; i < argv.length; i++) {
    const k = argv[i];
    if (k.startsWith('--')) {
      const key = k.slice(2);
      out[key] = argv[++i];
    }
  }
  out.width = parseInt(out.width, 10);
  out.height = parseInt(out.height, 10);
  out.fps = parseInt(out.fps, 10);
  out.duration = parseFloat(out.duration);
  out.at = parseFloat(out.at);
  return out;
}

const args = parseArgs(process.argv);
if (!args.html || !args.out) {
  console.error('Usage: node cdp_renderer.mjs --html <block.html> --out <out.jpg|mp4> [--mode keyframe|video] [--width 1080] [--height 1440] [--fps 30] [--duration 5.0] [--at 2.5] [--skin editorial_grid_dark] [--props-file props.json]');
  process.exit(1);
}

const propsObj = args['props-file'] && fs.existsSync(args['props-file'])
  ? JSON.parse(fs.readFileSync(args['props-file'], 'utf-8'))
  : JSON.parse(args.props || '{}');

const browserBin = findBrowser();
const port = 9222 + Math.floor(Math.random() * 500);
const userDataDir = fs.mkdtempSync(path.join(os.tmpdir(), 'edsk-cdp-'));
const proc = spawn(browserBin, [
  '--headless=new', '--disable-gpu', '--no-first-run', '--no-default-browser-check',
  '--hide-scrollbars', `--remote-debugging-port=${port}`, `--user-data-dir=${userDataDir}`,
  `--window-size=${args.width},${args.height}`, 'about:blank',
], { stdio: 'ignore' });

let cdp = null;
try {
  const wsUrl = await waitForDebugger(port);
  cdp = new CDP(wsUrl);
  await cdp.connect();
  await cdp.send('Page.enable');
  await cdp.send('Runtime.enable');
  await cdp.send('Emulation.setDeviceMetricsOverride', {
    width: args.width, height: args.height, deviceScaleFactor: 1, mobile: false,
  });

  const loadDone = cdp.once('Page.loadEventFired');
  const fileUrl = 'file:///' + path.resolve(args.html).replace(/\\/g, '/');
  await cdp.send('Page.navigate', { url: fileUrl });
  await loadDone;
  await cdp.send('Runtime.evaluate', { expression: 'document.fonts.ready.then(() => true)', awaitPromise: true });

  const initExpr = `(() => {
    document.body.classList.add('in-iframe');
    if (window.__setSkin) window.__setSkin(${JSON.stringify(args.skin)});
    if (window.__setProps) window.__setProps(${JSON.stringify(propsObj)});
    return true;
  })()`;
  await cdp.send('Runtime.evaluate', { expression: initExpr });
  fs.mkdirSync(path.dirname(path.resolve(args.out)), { recursive: true });

  if (args.mode === 'keyframe') {
    const t = Math.min(args.duration, Math.max(0, args.at));
    await cdp.send('Runtime.evaluate', {
      expression: `(window.__seek || window.seek || (()=>{}))(${t}, ${args.duration});`,
    });
    const isPng = args.out.toLowerCase().endsWith('.png');
    if (isPng) {
      await cdp.send('Emulation.setDefaultBackgroundColorOverride', { color: { r: 0, g: 0, b: 0, a: 0 } });
    }
    const { data } = await cdp.send('Page.captureScreenshot', {
      format: isPng ? 'png' : 'jpeg', quality: isPng ? undefined : 93, fromSurface: true,
    });
    fs.writeFileSync(args.out, Buffer.from(data, 'base64'));
    console.log(`Keyframe saved (${args.width}x${args.height} @ t=${t}s) -> ${args.out}`);
  } else {
    const totalFrames = Math.max(1, Math.round(args.duration * args.fps));
    const ffArgs = [
      '-y', '-v', 'error', '-f', 'image2pipe', '-vcodec', 'mjpeg',
      '-framerate', String(args.fps), '-i', 'pipe:0',
      '-c:v', 'libx264', '-preset', 'medium', '-crf', '17',
      '-pix_fmt', 'yuv420p', '-movflags', '+faststart', args.out,
    ];
    const ff = spawn('ffmpeg', ffArgs, { stdio: ['pipe', 'ignore', 'pipe'] });
    let err = '';
    ff.stderr.on('data', (d) => { err += d.toString(); });
    for (let f = 0; f < totalFrames; f++) {
      const t = +(f / args.fps).toFixed(4);
      await cdp.send('Runtime.evaluate', {
        expression: `(window.__seek || window.seek || (()=>{}))(${t}, ${args.duration});`,
      });
      const { data } = await cdp.send('Page.captureScreenshot', { format: 'jpeg', quality: 93, fromSurface: true });
      const buf = Buffer.from(data, 'base64');
      if (!ff.stdin.write(buf)) await new Promise((r) => ff.stdin.once('drain', r));
    }
    ff.stdin.end();
    const code = await new Promise((r) => ff.on('close', r));
    if (code !== 0) throw new Error(`ffmpeg failed (${code}): ${err}`);
    console.log(`Video saved (${totalFrames} frames, ${args.duration}s @ ${args.fps}fps) -> ${args.out}`);
  }
} finally {
  if (cdp) cdp.close();
  try { proc.kill('SIGKILL'); } catch {}
  await sleep(200);
  try { fs.rmSync(userDataDir, { recursive: true, force: true }); } catch {}
}
